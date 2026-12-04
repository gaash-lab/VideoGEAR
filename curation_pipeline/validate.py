"""Validate batches in `data/batches/` and build the benchmark index (D193; replaces
`pipeline/intake/check_batch.py`).

  python curation_pipeline/validate.py 1-20                 reports in data/intake/reports/
  python curation_pipeline/validate.py 1-20 --index         also rebuild data/intake/index.jsonl
  python curation_pipeline/validate.py 1-20 --records DIR   also check the judge rule records

Per item: the record in items.jsonl (rules.check_prompt, check_expected, check_review), the
derived assets_needed.txt (rules.check_needed), the folders and files, every metadata.json
(rules.check_meta), the media (hash, full decode, 81 frames / 16 fps / 1280x720 / no audio,
scene scan, JPEG, short side) and the D158 notes line against the recorded window.
Across ALL batches that have items.jsonl (not only the ones named): provider id, media hash,
asset name and slug used by two items, and prompt overlap.
--index refuses to change or drop an indexed item; --allow-changes writes anyway after the
review of each change (addendum 3: Claude reviews and sets a new DATASET_VERSION).
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media as mediatools  # noqa: E402
import records  # noqa: E402
import rules  # noqa: E402

ROOT, DATA = records.ROOT, records.DATA
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import rule_records  # noqa: E402

DATASET_VERSION = "v2026-10-28"  # a new value at each rebuild that changes indexed items (D286: 23 prompts fixed)
SCENE_LIMIT, SCENE_FROM = 0.2, 0.07  # SRC5: no scene score > 0.2 after the first frame
CACHE = Path(tempfile.gettempdir()) / "videogear_media_cache.json"  # media facts by sha256, outside the project
PAGES = None  # provider page facts, loaded with --online
LETTERBOX_LIMIT, MOTION_FLOOR, RETENTION_FLOOR = 0.15, 0.1, 0.55  # MED13, MED8 (set on batches 1-20), MED14
SCREEN_REVIEWS = DATA / "intake/reviews/media_screens.jsonl"
SCREENS = None  # eye verdicts, loaded on first use
Image.MAX_IMAGE_PIXELS = None
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def rel(path):
    return Path(os.path.relpath(path, ROOT)).as_posix()


def parse_range(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


class Media:
    """ffprobe / ffmpeg / PIL facts of a file, cached by its sha256."""

    def __init__(self):
        try:
            self.cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cache = {}

    def save(self):
        CACHE.write_text(json.dumps(self.cache), encoding="utf-8")

    def video(self, path, digest):
        if digest not in self.cache or "duration" not in self.cache[digest]:
            out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                                  "stream=codec_type,width,height,r_frame_rate,nb_read_frames,duration:format=duration",
                                  "-of", "json", str(path)], capture_output=True, text=True, check=True)
            probe = json.loads(out.stdout)
            streams = probe["streams"]
            v = [s for s in streams if s["codec_type"] == "video"][0]
            n, d = map(int, v["r_frame_rate"].split("/"))
            scan = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf",
                                   f"select='gt(scene,{SCENE_LIMIT})',showinfo", "-an", "-f", "null", "-"],
                                  capture_output=True, text=True).stderr
            self.cache[digest] = {"w": v["width"], "h": v["height"], "fps": round(n / d, 3),
                                  "frames": int(v["nb_read_frames"]),
                                   "duration": float(v.get("duration") or probe["format"]["duration"]),
                                  "audio": any(s["codec_type"] == "audio" for s in streams),
                                  "scene": [float(x) for x in re.findall(r"pts_time:([\d.]+)", scan)]}
        return self.cache[digest]

    def image(self, path, digest):
        if digest not in self.cache:
            data = path.read_bytes()
            fact = {"jpeg": data[:3] == b"\xff\xd8\xff", "end": data.rstrip(b"\x00").endswith(b"\xff\xd9")}
            try:
                with Image.open(path) as im:
                    im.load()  # full decode: a truncated file fails here
                    fact.update(w=im.size[0], h=im.size[1], format=im.format, mode=im.mode)
            except OSError as e:
                fact["error"] = str(e)
            self.cache[digest] = fact
        return self.cache[digest]

    def screen(self, path, digest, video):
        """MED8, MED13, MED14 numbers (media.py), cached with the other facts of the file."""
        fact = self.cache.setdefault(digest, {})
        if "screen" not in fact:
            fact["screen"] = mediatools.screen_video(path) if video else mediatools.screen_image(path)
        return fact["screen"]


def load_screen_reviews():
    """Eye verdicts on screen hits, keyed (sha256, screen); the newest line wins."""
    out = {}
    if SCREEN_REVIEWS.exists():
        for line in SCREEN_REVIEWS.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            out[(r["sha256"], r["screen"])] = r
    return out


def screen_problems(s, digest, slug, video, reviews):
    """A value past its limit is a problem until a person records verdict 'ok' for this exact file."""
    hits = []
    if max(s.get("letterbox", [0, 0])) > LETTERBOX_LIMIT:
        hits.append(("letterbox", s["letterbox"]))  # MED1, MED13
    if video and s["motion"] < MOTION_FLOOR:
        hits.append(("motion", s["motion"]))  # MED8
    if video and s["retention"] is not None and s["retention"] < RETENTION_FLOOR:
        hits.append(("retention", s["retention"]))  # MED14
    out = []
    for name, value in hits:
        r = reviews.get((digest, name))
        if not r:
            out.append(f"{slug}: {name} screen {value} needs an eye review (data/intake/reviews/media_screens.jsonl)")
        elif r["verdict"] != "ok":
            out.append(f"{slug}: {name} screen {value}: {r['verdict']} - {r['note']}")
    return out


def original_motion_problems(meta, slug, reviews):
    """P2: a low motion of the chosen interval of the provider original needs an eye verdict on the provider file."""
    t = meta.get("transform") or {}
    om = t.get("original_motion")
    if not om or om["motion"] >= MOTION_FLOOR:
        return []
    r = reviews.get((t.get("provider_file_sha256"), "original_motion"))
    if not r:
        return [f"{slug}: original-interval motion {om['motion']} needs an eye review of the provider file "
                "(data/intake/reviews/media_screens.jsonl, screen original_motion)"]
    return [] if r["verdict"] == "ok" else [f"{slug}: original-interval motion {om['motion']}: {r['verdict']} - {r['note']}"]


def check_asset(item, task, law, prompt, folder, line, media, problem):
    slug, role = line["slug"], line["role"]
    where = folder / slug
    files = {p.name for p in where.iterdir()}
    if extra := sorted(files - rules.ALLOWED_FILES):
        problem(f"{slug}: extra files {extra}")  # FS3
    want = "video.mp4" if role == "source" else "image.jpg"
    if want not in files or ({"video.mp4", "image.jpg"} & files) != {want}:
        problem(f"{slug}: media files {sorted({'video.mp4', 'image.jpg'} & files)}, expected [{want}]")  # FS2
        return None
    try:
        meta = json.loads((where / "metadata.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        problem(f"{slug}: metadata.json unreadable ({e})")
        return None
    for message in rules.check_meta(meta, item, task, law, line):
        problem(message)
    if PAGES is not None:  # --online
        for message in rules.check_online(meta, PAGES.get(f"{meta.get('provider')}:{meta.get('provider_id')}")):
            problem(message)
    path = where / want
    digest = sha(path)
    out = meta.get("output") or {}
    if out.get("file") != want or out.get("sha256") != digest or out.get("bytes") != path.stat().st_size:
        problem(f"{slug}: metadata output does not match the file (name, sha256 or bytes)")  # INT1, CON2
    info = {"role": role, "slug": slug, "asset_name": line["asset_name"], "file": rel(path), "sha256": digest,
            "provider": meta.get("provider"), "provider_id": str(meta.get("provider_id") or ""),
            "source_page_url": meta.get("source_page_url"), "source_file_url": meta.get("source_file_url"),
            "license": str(meta.get("license") or ""), "license_tier": meta.get("license_tier"),
            "license_url": meta.get("license_url"), "creator": meta.get("creator")}
    if role == "source":
        v = media.video(path, digest)
        if (v["w"], v["h"], v["fps"], v["frames"]) != (1280, 720, 16.0, 81) or v["audio"]:
            problem(f"{slug}: source is {v['w']}x{v['h']}, {v['fps']} fps, {v['frames']} frames, "
                    f"audio {v['audio']}")  # SRC1
        if hits := [t for t in v["scene"] if t > SCENE_FROM]:
            problem(f"{slug}: scene change at {hits}")  # SRC5
        if "contact_sheet.jpg" not in files:
            problem(f"{slug}: no contact_sheet.jpg")
        t = meta.get("transform") or {}
        retime = t.get("retime_factor")
        if retime and task == "TAE" and "speed" in prompt.lower():
            problem(f"{slug}: retimed source on a TAE item about speed")  # SRC4
        for message in rules.check_output(out, v, True):
            problem(f"{slug}: {message}")
        info.update(width=v["w"], height=v["h"], fps=v["fps"], frames=v["frames"],
                    window=[t.get("start_s"), t.get("end_s")], crop=t.get("crop"), retime_factor=retime)
    else:
        f = media.image(path, digest)
        if "error" in f or not f["jpeg"] or not f["end"] or f.get("format") != "JPEG":
            problem(f"{slug}: image.jpg is not a complete JPEG ({f})")  # IDN6, CON
        elif min(f["w"], f["h"]) < 512:
            problem(f"{slug}: reference short side {min(f['w'], f['h'])} px")  # REF1
        if "error" not in f:
            for message in rules.check_output(out, f, False):
                problem(f"{slug}: {message}")
        info.update(width=f.get("w"), height=f.get("h"))
    global SCREENS
    if SCREENS is None:
        SCREENS = load_screen_reviews()
    for message in screen_problems(media.screen(path, digest, role == "source"), digest, slug,
                                   role == "source", SCREENS) + original_motion_problems(meta, slug, SCREENS):
        problem(message)
    info["meta"] = meta
    return info


def check_batch(batch, media, records_dir=None):
    folder = DATA / f"batches/batch_{batch:03d}"
    problems, entries, confirmed = [], {}, {}
    for name in rules.prompt_snapshots(folder):
        problems.append({"item": None, "problem": f"prompt snapshot in batch root: {name}"})
    items = records.load_items(batch, DATA)
    if items is None:
        return {"batch": batch, "problems": [{"item": None, "problem": "no items.jsonl"}], "items": {}}
    delivery = json.loads((folder / "delivery.json").read_text(encoding="utf-8"))
    found = {p.name: p for p in (folder / "input").glob("*/*") if p.is_dir()}
    for item in sorted(set(items) - set(found)):
        problems.append({"item": item, "problem": "item record without a folder"})
    for item in sorted(set(found) - set(items)):
        problems.append({"item": item, "problem": "item folder without a record"})
    want = {rules.item_id(t, law, batch) for t in rules.TASKS for law in rules.LAWS}
    if missing := sorted(want - set(items)):
        problems.append({"item": None, "problem": f"grid cells without an item: {missing}"})  # GRD10
    for item, rec in sorted(items.items()):
        def problem(message, item=item):
            problems.append({"item": item, "problem": message})
        if item not in want:
            problem("id is not a grid id of this batch (TASK-Law-NN, strict spelling)")
            continue
        task, law, _ = rules.parse_id(item)
        if (rec["task"], rec["law"], rec["batch"]) != (task, law, batch):
            problem(f"record says {rec['task']}/{rec['law']}/batch {rec['batch']}")
        if item not in found:
            continue
        path = found[item]
        if path.parent.name != task:
            problem(f"folder is under input/{path.parent.name}")
        if delivery["items"].get(item, {}).get("owner") != rec["owner"]:
            problem(f"owner {rec['owner']} differs from delivery.json")
        if extra := sorted(p.name for p in path.iterdir() if p.is_file()
                           and p.name not in ("assets_needed.txt", "desktop.ini")):
            problem(f"extra files in the item folder {extra}")  # FS3
        prompt = rec["prompt"]
        for message in rules.check_expected(law, rec["expected_success"]) + rules.check_review(task, rec["review"]):
            problem(message)
        needed = path / "assets_needed.txt"
        if not needed.is_file():
            problem("no assets_needed.txt")
            continue
        found_problems, lines = rules.check_needed(item, task, law, prompt, needed.read_text(encoding="utf-8"))
        for message in found_problems:
            problem(message)
        dirs = {p.name for p in path.iterdir() if p.is_dir()}
        for slug in sorted(dirs - {a["slug"] for a in lines}):
            problem(f"asset folder without an asset line: {slug}")  # FS1
        for slug in sorted({a["slug"] for a in lines} - dirs):
            problem(f"asset line without a folder: {slug}")
        for message in rules.check_prompt(task, law, prompt, [(a["role"], a["asset_name"], a["slug"])
                                                              for a in lines]):
            problem(message)
        assets = [a for a in (check_asset(item, task, law, prompt, path, line, media, problem)
                              for line in lines if line["slug"] in dirs) if a]
        confirmed[item] = rules.confirmed_by(rec["review"], rule_records.prompt_sha256(prompt),
                                             {a["slug"]: a["sha256"] for a in assets}, item)
        source = next((a for a in assets if a["role"] == "source"), None)
        if source:  # SRC15: the notes line describes the recorded window
            got = rules.notes_window(rec["review"].get("notes"))
            start, end, crop = rules.window_of(source["meta"])
            if got and (abs(got[0] - start) > 1e-6 or abs(got[1] - end) > 1e-6 or got[2] != crop):
                problem(f"notes window {got} differs from the metadata window {(start, end, crop)}")
        if records_dir is not None:
            record = records_dir.get(item)
            for message in (["no rule record"] if record is None else
                            [f"rule record: {m}" for m in rule_records.validate(record, prompt)]):
                problem(message)
        try:
            texts = rules.delivered(law, prompt)
        except ValueError:
            texts = []
        entries[item] = {
            "dataset_version": DATASET_VERSION, "id": item, "batch": batch, "task": task, "law": law,
            "owner": rec["owner"], "prompt": prompt, "prompt_sha256": rule_records.prompt_sha256(prompt),
            "paths": ({"path_a": texts[0], "path_b": texts[1]} if law in rules.PAIRED and len(texts) == 2
                      else None),
            "expected_success": rec["expected_success"], "folder": rel(path),
            "source_video": source and {k: v for k, v in source.items() if k != "meta"},
            "reference_images": [{k: v for k, v in a.items() if k != "meta"}
                                 for a in assets if a["role"] == "reference"],
            "fix_status": rec["review"]["status"], "e_check": rec["review"]["e_check"]}
    return {"batch": batch, "problems": problems, "items": entries, "confirmed": confirmed}


def cross_checks(results):
    """INT8, RUS1, RUS2, RUS5, OVL1 over every item of every result."""
    problems, seen = [], defaultdict(set)
    for result in results:
        for item, e in result["items"].items():
            for a in filter(None, [e["source_video"], *e["reference_images"]]):
                user = (item, a["slug"])
                seen[("media sha256", a["sha256"])].add(user)
                if a["provider_id"]:
                    seen[("provider id", f"{a['provider']}:{a['provider_id']}")].add(user)
                for key in {rules.name_key(a["asset_name"]), rules.name_key(a["slug"])}:
                    seen[("asset name or slug", key)].add(user)
    for (kind, key), users in sorted(seen.items()):
        if len(users) > 1:
            for item, slug in sorted(users):
                others = sorted(f"{i}/{s}" for i, s in users - {(item, slug)})
                problems.append({"item": item, "problem": f"{kind} {key!r} of {slug} is also used by {others}"})
    prompts = {i: e["prompt"] for r in results for i, e in r["items"].items()}
    for a, b, reason in rules.overlaps(prompts):
        problems.append({"item": a, "problem": f"prompt overlap with {b}: {reason}"})
    return problems


def confirmation_text(result):
    c = result.get("confirmed") or {}
    both = sum(set(rules.REVIEWERS) <= set(v) for v in c.values())
    return f"{both} of {len(c)} items by both; " + ", ".join(
        f"{r} {sum(r in v for v in c.values())}" for r in rules.REVIEWERS)


def render(result):
    lines = [f"# Validation report: batch {result['batch']}", "",
             f"Items: {len(result['items'])}. Problems: {len(result['problems'])}.",
             f"Human confirmation of the current text and media (P3: {' and '.join(rules.REVIEWERS)}): "
             f"{confirmation_text(result)}.", ""]
    lines += [f"- `{p['item'] or 'batch'}`: {p['problem']}" for p in result["problems"]]
    return "\n".join(lines) + "\n"


def index_changes(old, new):
    def key(e):
        return json.dumps({k: v for k, v in e.items() if k != "dataset_version"}, sort_keys=True)
    now = {e["id"]: key(e) for e in new}
    changed = sorted(e["id"] for e in old if e["id"] in now and now[e["id"]] != key(e))
    return changed, sorted(e["id"] for e in old if e["id"] not in now)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("batches", help="for example 1-20 or 3,5")
    ap.add_argument("--index", action="store_true", help="rebuild data/intake/index.jsonl")
    ap.add_argument("--records", help="folder of judge rule records to check")
    ap.add_argument("--allow-changes", action="store_true", help="write the index although indexed items change")
    ap.add_argument("--online", action="store_true", help="compare with the provider page facts of online.py")
    args = ap.parse_args()
    global PAGES
    if args.online:
        PAGES = {}  # the provider page facts read during curation (the page reader is not public)
        for line in (DATA / "intake/online/pages.jsonl").read_text(encoding="utf-8").splitlines():
            PAGES[json.loads(line)["key"]] = json.loads(line)
    wanted = parse_range(args.batches)
    every = sorted(int(p.parent.name[6:]) for p in DATA.glob("batches/batch_*/items.jsonl"))
    media = Media()
    rec_dir = rule_records.load_all(args.records) if args.records else None
    try:
        results = [check_batch(b, media, rec_dir if b in wanted else None) for b in sorted(set(wanted) | set(every))]
    finally:
        media.save()
    by_batch = {r["batch"]: r for r in results}
    for p in cross_checks(results):
        by_batch[rules.parse_id(p["item"])[2]]["problems"].append(p)
    results = [by_batch[b] for b in wanted]
    reports = DATA / "intake/reports"
    reports.mkdir(parents=True, exist_ok=True)
    for r in results:
        name = f"batch_{r['batch']:03d}"
        (reports / f"{name}.json").write_text(json.dumps({"batch": r["batch"], "items": len(r["items"]),
                                                          "problems": r["problems"]}, indent=1) + "\n",
                                              encoding="utf-8")
        (reports / f"{name}.md").write_text(render(r), encoding="utf-8")
        print(f"batch {r['batch']}: {len(r['items'])} items, {len(r['problems'])} problems; "
              f"confirmed {confirmation_text(r)}")
    if args.index:
        parked = {p["item"] for r in results for p in r["problems"]}
        accepted = [e for r in results for i, e in sorted(r["items"].items()) if i not in parked]
        index = DATA / "intake/index.jsonl"
        old = [json.loads(line) for line in open(index, encoding="utf-8")] if index.exists() else []
        changed, dropped = index_changes(old, accepted)
        if any(p["item"] is None for r in results for p in r["problems"]):
            print("index NOT written: resolve batch-level findings first")
            return 1
        if (changed or dropped) and not args.allow_changes:
            print(f"index NOT written: {len(changed)} indexed items change {changed[:10]}, "
                  f"{len(dropped)} would leave it {dropped[:10]}; review, then --allow-changes")
            return 1
        records.write_atomic(index, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in accepted))
        print(f"index: {len(accepted)} items accepted, {len(parked - {None})} with problems")
    return 0 if not any(r["problems"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
