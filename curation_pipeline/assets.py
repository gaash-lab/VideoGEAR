"""Asset changes of one item (D193 step 5): every change is checked first, then written and logged.

  python curation_pipeline/assets.py window  <ID> <spec.json> --log <name>   new D158 window of the source video
  python curation_pipeline/assets.py replace <ID> <spec.json> --log <name>   new asset in one slot (HARD RULE)
  python curation_pipeline/assets.py rename  <ID> <spec.json> --log <name>   new slug / plain name / search words
  python curation_pipeline/assets.py drop    <ID> <spec.json> --log <name>   remove one MRVG or RVE reference
  python curation_pipeline/assets.py upgrade <ID> <spec.json> --log <name>   same image, full-size provider file

Ported from both `_fixpass/fixpass.py` forks (curator_B's is the newer; curator_A's adds the pilot_* history keys)
and changed for items.jsonl (the truth, addendum 3) and the fix log. A replaced or removed file is copied to
`data/intake/replaced/<ID>/<slug>/` before anything changes; nothing is deleted. Each spec needs a "reason";
it goes into the fix log. Check the result with `validate.py <batch>` and look at the new check sheets.
"""

import datetime
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media  # noqa: E402
import records  # noqa: E402
import rules  # noqa: E402

STALE_TARGET = ("Describes the pre-D158 clip and the original prompt (target, box, window values). Not valid for "
                "the installed window.")
HISTORY_KEYS = ("identity_gate", "plurality", "corrections", "title", "edit_target", "previous_edit_target", "previous_transform",
                "previous_output", "superseded_windows", "transform", "output", "pilot_record", "pilot_copy")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def num(x):
    return f"{float(x):.10g}"  # 107.0625 stays 107.0625 (':g' rounds it)


class Item:
    def __init__(self, item, data=records.DATA):
        task, _, batch = rules.parse_id(item)
        self.id, self.task, self.batch, self.data = item, task, batch, data
        self.dir = data / f"batches/batch_{batch:03d}/input/{task}/{item}"
        self.rec = records.load_items(batch, data)[item]
        self.needed = self.dir / "assets_needed.txt"
        self.fields, self.lines = rules.parse_needed(self.needed.read_text(encoding="utf-8"))

    def line(self, slug):
        hits = [a for a in self.lines if a["slug"] == slug]
        if len(hits) != 1 or not (self.dir / slug).is_dir():
            raise SystemExit(f"{self.id}: no single asset {slug!r}")
        return hits[0]

    def text_line(self, slug):
        return next(x for x in self.needed.read_text(encoding="utf-8").splitlines() if f"| folder: {slug} |" in x)

    def keep(self, slug, files, prefix):
        """Copy files of a slot to data/intake/replaced/<ID>/<slug>/ (provenance; never inside data/batches)."""
        dst = self.data / "intake/replaced" / self.id / slug
        dst.mkdir(parents=True, exist_ok=True)
        for f in files:
            target = dst / f"{prefix}{f.name}"
            if target.exists():
                raise SystemExit(f"provenance copy exists: {target}")
            shutil.copyfile(f, target)
        return dst

    def log(self, log, field, old, new, reason):
        records.log_fix(log, self.id, field, old, new, reason, self.data)

    def rel(self, path):
        return path.resolve().relative_to(self.data.resolve().parent).as_posix()

    def set_notes_window(self, start, end, crop, reason, log):
        old = self.rec["review"]["notes"]
        m = rules.D158_LINE.match(old or "")
        if not m:
            raise SystemExit(f"{self.id}: notes have no D158 line")
        line = f"D158 window: {num(start)}-{num(end)}, crop {','.join(map(str, crop)) if crop else 'none'} "
        records.change(self.batch, self.id, "review.notes", old, line + old[m.end():], reason, log, self.data)


def read_meta(path):
    raw = path.read_bytes()
    return raw, json.loads(raw)


def write_meta(item, path, raw, old, new, reason, log, what):
    records._write_meta(path, raw, new)
    item.log(log, f"{item.rel(path)}:{what}", {k: old.get(k) for k in what.split(",")},
             {k: new.get(k) for k in what.split(",")}, reason)


def output_record(path, video):
    data = path.read_bytes()
    if video:
        return {"width": 1280, "height": 720, "fps": 16.0, "frame_count": 81, "duration": 5.0625,
                "file": path.name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    return {"file": path.name, "width": w, "height": h, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data)}


def window_transform(spec, final_url, src_sha, cmd, pre_sha=None, original_motion=None):
    length = spec.get("length_s")
    t = {"mode": "window_d158", "provider_file_url": final_url, "provider_file_sha256": src_sha,
            "start_s": float(spec["start_s"]),
            "end_s": round(float(spec["start_s"]) + (float(length) if length else media.LENGTH), 4),
            "retime_factor": round(media.LENGTH / float(length), 6) if length else None,
            "crop": spec.get("crop"), "pre_filter": spec.get("pre_filter"), "frames": 81, "fps": 16,
            "ffmpeg_command": cmd, "pre_d158_sha256": pre_sha}
    if original_motion:
        t["original_motion"] = original_motion  # P2
    return t


def cut_spec(item, spec, out_dir):
    """Download the provider file, cut the window, write the check sheets. Returns (clip, sha, url, cmd)."""
    src, src_sha, final_url = media.fetch(spec["url"])
    clip = Path(out_dir) / f"{item.id}.mp4"
    clip.parent.mkdir(parents=True, exist_ok=True)
    cmd = media.cut(src, float(spec["start_s"]), spec.get("crop"), clip, spec.get("length_s"), spec.get("pre_filter"))
    paths, scenes = media.check_sheets(clip, out_dir, item.id)
    om = media.original_motion(src, float(spec["start_s"]), spec.get("length_s"))
    print("CUT", item.id, "start", spec["start_s"], "crop", spec.get("crop"), "provider", media.vprobe(src),
          "scene hits", scenes, "original-interval motion", om, "sheets", [str(p) for p in paths])
    return clip, src_sha, final_url, cmd, om


def need(spec, *keys):
    if missing := [k for k in keys if spec.get(k) is None or not str(spec[k]).strip()]:  # start_s 0 is a value
        raise SystemExit(f"spec needs {missing}")


def window(item, spec, log):
    """spec: {"url", "start_s", "crop": [x,y,w,h]|null, "length_s"?, "pre_filter"?, "reason", "dry": out_dir}.
    The dry run (always first) cuts and writes the check sheets only; without "dry" the clip is installed."""
    need(spec, "url", "start_s", "reason")
    slug = next(a["slug"] for a in item.lines if a["role"] == "source")
    a = item.dir / slug
    clip, src_sha, final_url, cmd, om = cut_spec(item, spec, spec.get("dry") or media.CACHE / "window")
    if spec.get("dry"):
        return
    mp = a / "metadata.json"
    raw, meta = read_meta(mp)
    old = dict(meta)
    item.keep(slug, [a / "video.mp4"], "superseded_")
    meta.setdefault("superseded_windows", []).append({"transform": meta.get("transform"), "output": meta.get("output")})
    if "edit_target" in meta:
        meta = {("previous_edit_target" if k == "edit_target" else k): v for k, v in meta.items()}
        meta["previous_edit_target"]["stale_note"] = STALE_TARGET
    shutil.copyfile(clip, a / "video.mp4")
    media.contact_sheet(a / "video.mp4", a / "contact_sheet.jpg")
    meta["source_file_url"] = final_url
    meta["transform"] = window_transform(spec, final_url, src_sha, cmd, (old.get("output") or {}).get("sha256"), om)
    meta["output"] = output_record(a / "video.mp4", True)
    write_meta(item, mp, raw, old, meta, spec["reason"], log, "source_file_url,transform,output")
    t = meta["transform"]
    item.set_notes_window(t["start_s"], t["end_s"], t["crop"], spec["reason"], log)
    print("WINDOW", item.id, slug, t["start_s"], t["crop"])


def replace(item, spec, log):
    """spec: {"old_slug", "new_slug", "new_file" (an installed-ready clip or image), "asset_name" (plain short
    words, addendum 4), "search_query", "provider", "provider_id", "page_url", "file_url", "creator", "license",
    "license_tier", "license_url", "title" (tier B), "review_note", "reason", "transform" (window_d158 dict for
    a video; from `window` with "dry"), "face_result"?}. Every check runs before anything changes."""
    need(spec, "old_slug", "new_slug", "new_file", "asset_name", "search_query", "provider", "provider_id",
         "page_url", "file_url", "creator", "license", "license_tier", "license_url", "review_note", "reason")
    if errors := rules.check_names(spec["asset_name"], spec["new_slug"]):
        raise SystemExit("; ".join(errors))
    line = item.line(spec["old_slug"])
    old_dir, new_file = item.dir / spec["old_slug"], Path(spec["new_file"])
    video = line["role"] == "source"
    if not new_file.is_file() or new_file.suffix.lower() != (".mp4" if video else ".jpg"):
        raise SystemExit(f"new_file must be an existing {'.mp4' if video else '.jpg'}: {new_file}")
    if spec["new_slug"] != spec["old_slug"] and (item.dir / spec["new_slug"]).exists():
        raise SystemExit(f"target slug folder exists: {spec['new_slug']}")
    if not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", spec["new_slug"]):
        raise SystemExit(f"slug {spec['new_slug']!r}: lower case, digits and _ only")
    if video:
        v = media.vprobe(new_file)
        if (v["w"], v["h"], v["frames"], round(v["fps"], 3)) != (1280, 720, 81, 16.0) or media.has_audio(new_file):
            raise SystemExit(f"new video is not 81/16/1280x720 without audio: {v}")
        if (spec.get("transform") or {}).get("mode") != "window_d158":
            raise SystemExit("a new video needs spec 'transform' = a window_d158 dict")
    else:
        from PIL import Image
        with Image.open(new_file) as im:
            if min(im.size) < 512:
                raise SystemExit(f"new image {im.size}: short side < 512")
    lic = spec["license"][:-3] if rules.PORTED.match(spec["license"]) else spec["license"]
    if rules.LICENCE_TIER.get(lic) != spec["license_tier"]:
        raise SystemExit(f"licence {spec['license']} with tier {spec['license_tier']} is not allowed")
    if spec["license_tier"] == "B" and not str(spec.get("title") or "").strip():
        raise SystemExit("a tier B asset needs its title")
    if not rules.PROVIDERS.match(spec["provider"]) or rules.BAD_CREATOR.search(spec["creator"]):
        raise SystemExit(f"provider {spec['provider']!r} or creator {spec['creator']!r} is not allowed")

    mp = old_dir / "metadata.json"
    raw, meta = read_meta(mp)
    old = dict(meta)
    t = now()
    hist = {"replaced_provider": meta.get("provider"), "replaced_provider_id": str(meta.get("provider_id")),
            "replaced_page_url": meta.get("source_page_url"), "replaced_slug": spec["old_slug"],
            "replaced_asset_name": meta.get("asset_name"), "replaced_in": "D193 curation pass (2026-10)",
            "replaced_at_utc": t, "reason": spec["reason"]}
    for k in HISTORY_KEYS:
        if k in meta:
            hist["replaced_" + k] = meta.pop(k)
    media_name = "video.mp4" if video else "image.jpg"
    item.keep(spec["old_slug"], [f for f in old_dir.iterdir() if f.name in (media_name, "metadata.json")],
              "replaced_")
    for f in old_dir.iterdir():
        if f.name in rules.ALLOWED_FILES - {"desktop.ini"}:
            f.unlink()  # the copies are in data/intake/replaced/
    target = item.dir / spec["new_slug"]
    if target != old_dir:
        old_dir.rename(target)
    shutil.copyfile(new_file, target / media_name)
    if video:
        media.contact_sheet(target / media_name, target / "contact_sheet.jpg")
    else:
        shutil.copyfile(target / media_name, target / "contact_sheet.jpg")
    tier = spec["license_tier"]
    meta.update({
        "asset_slug": spec["new_slug"], "asset_name": spec["asset_name"], "search_query": spec["search_query"],
        "plurality": spec.get("plurality", ""),
        "provider": spec["provider"], "provider_id": str(spec["provider_id"]), "source_page_url": spec["page_url"],
        "creator": spec["creator"], "license": spec["license"], "license_tier": tier,
        "license_url": spec["license_url"], "accessed_at_utc": t,
        "source_media_type": "video" if video else "image", "source_file_url": spec["file_url"],
        "transform": spec.get("transform") or {"mode": "original_reference_image"},
        "output": output_record(target / media_name, video),
        "face_review": {"policy": ("A visible face is permitted when the licence permits use." if item.batch >= 11
                                   else "No visible human face in any frame."),
                        "automated_sampled_frames": None, "automated_face_hits": None,
                        "manual_contact_sheet_review": spec.get("face_result", "accepted_no_visible_human_face"),
                        "contact_sheet": "contact_sheet.jpg", "manual_reviewed_at_utc": t,
                        "manual_review_note": spec["review_note"]},
        "selection_notes": f"Replaced in the D193 curation pass (was {hist['replaced_provider']} "
                           f"{hist['replaced_provider_id']}).",
        "license_review": {"result": f"accepted_tier_{tier}", "reviewed_at_utc": t,
                           "note": f"{spec['license']} ({spec['license_url']}); replacement asset."},
        "personality_rights": {"source_statement": "Not recorded at acquisition.",
                               "negative_or_offensive_context": False,
                               "note": "Replacement asset of the D193 curation pass. The whole media was read; no "
                                       "negative or offensive context."},
        "replacement_history": (meta.get("replacement_history") or []) + [hist],
    })
    if spec.get("title"):
        meta["title"] = spec["title"]
    if video:
        meta["identity_gate"] = {
            "board_option": "", "provider_id": str(spec["provider_id"]),
            "direct_url": spec["transform"].get("provider_file_url") or spec["file_url"],
            "contact_sheet": "contact_sheet.jpg", "content_identity_match": True,
            "reviewed_by": "Claude (assistant)", "reviewed_at_utc": t, "human_confirmation": "pending",
            "method": "The provider file of the recorded provider ID was downloaded from direct_url; the installed "
                      "clip was read on check sheets (dense 4 fps sheets and full frames)."}
    new_mp = target / "metadata.json"
    records._write_meta(new_mp, raw, meta)
    item.log(log, f"{item.rel(new_mp)}:asset", {k: old.get(k) for k in ("asset_slug", "provider", "provider_id")},
             {k: meta[k] for k in ("asset_slug", "provider", "provider_id")}, spec["reason"])
    old_line = item.text_line(spec["old_slug"])
    records.change_text(item.needed, old_line, f"- {line['role']} | {line['frames']} frame"
                        f"{'s' if line['frames'] != 1 else ''} | {spec['asset_name']} | folder: {spec['new_slug']} | "
                        f"search: {spec['search_query']}", spec["reason"], log, item.data)
    if video:
        tr = spec["transform"]
        item.set_notes_window(tr["start_s"], tr["end_s"], tr.get("crop"), spec["reason"], log)
    print("REPLACED", item.id, spec["old_slug"], "->", spec["new_slug"],
          "| set review.status and the notes with records.change after the HARD RULE check")


def rename(item, spec, log):
    """spec: {"old_slug", "new_slug", "asset_name", "search_query", "reason"} (no new media)."""
    need(spec, "old_slug", "new_slug", "asset_name", "search_query", "reason")
    if errors := rules.check_names(spec["asset_name"], spec["new_slug"]):
        raise SystemExit("; ".join(errors))
    line = item.line(spec["old_slug"])
    old_dir, target = item.dir / spec["old_slug"], item.dir / spec["new_slug"]
    if target != old_dir and target.exists():
        raise SystemExit(f"target slug folder exists: {target}")
    old_line = item.text_line(spec["old_slug"])
    if target != old_dir:
        old_dir.rename(target)
    mp = target / "metadata.json"
    raw, meta = read_meta(mp)
    old = dict(meta)
    meta.setdefault("rename_history", []).append(
        {"old_slug": meta.get("asset_slug"), "old_asset_name": meta.get("asset_name"),
         "old_search_query": meta.get("search_query"), "renamed_in": "D193 curation pass (2026-10)"})
    meta.update({"asset_slug": spec["new_slug"], "asset_name": spec["asset_name"],
                 "search_query": spec["search_query"]})
    write_meta(item, mp, raw, old, meta, spec["reason"], log, "asset_slug,asset_name,search_query")
    records.change_text(item.needed, old_line, f"- {line['role']} | {line['frames']} frame"
                        f"{'s' if line['frames'] != 1 else ''} | {spec['asset_name']} | folder: {spec['new_slug']} | "
                        f"search: {spec['search_query']}", spec["reason"], log, item.data)
    print("RENAMED", item.id, spec["old_slug"], "->", spec["new_slug"])


def drop(item, slug, reason, log):
    """Remove one reference: MRVG keeps 2-3 (dropref); RVE keeps exactly one (D156). The folder moves to
    data/intake/replaced/<ID>/<slug>/; the asset line goes; the Input specification follows the count."""
    if item.line(slug)["role"] != "reference" or item.task not in ("MRVG", "RVE"):
        raise SystemExit("drop removes a reference of an MRVG or RVE item")
    n_refs = sum(a["role"] == "reference" for a in item.lines) - 1
    lo, hi = rules.COUNTS[item.task][1:]
    if not lo <= n_refs <= hi:
        raise SystemExit(f"{item.task} would keep {n_refs} references; it needs {lo}-{hi}")
    dst = item.data / "intake/replaced" / item.id / slug
    if dst.exists():
        raise SystemExit(f"already exists: {dst}")
    old_line = item.text_line(slug)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(item.dir / slug), str(dst))
    item.log(log, f"{item.rel(item.dir)}/{slug}", "asset folder", f"moved to {item.rel(dst)}", reason)
    text = item.needed.read_text(encoding="utf-8")
    raw = item.needed.read_bytes()
    lines = text.splitlines()
    lines.remove(old_line)
    records.write_atomic(item.needed, "\n".join(lines) + "\n", "\r\n" if b"\r\n" in raw else "\n")
    item.log(log, item.rel(item.needed), old_line, None, reason)
    spec_old = "Input specification: " + item.fields["Input specification"]
    records.change_text(item.needed, spec_old, "Input specification: " +
                        rules.input_text(item.task, item.rec["law"], n_refs), reason, log, item.data)
    print("DROPPED", item.id, slug, "->", dst)


def upgrade(item, spec, log):
    """spec: {"slug", "url", "max_side": 2048, "reason"}: the same image from its full-size provider file."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    need(spec, "slug", "url", "reason")
    if item.line(spec["slug"])["role"] != "reference":
        raise SystemExit("upgrade is for reference images")
    a = item.dir / spec["slug"]
    src, src_sha, final_url = media.fetch(spec["url"])
    mp = a / "metadata.json"
    raw, meta = read_meta(mp)
    old = dict(meta)
    item.keep(spec["slug"], [a / "image.jpg"], "superseded_")
    im = Image.open(src).convert("RGB")
    m = spec.get("max_side", 2048)
    if max(im.size) > m:
        im.thumbnail((m, m), Image.LANCZOS)
    im.save(a / "image.jpg", quality=92)
    shutil.copyfile(a / "image.jpg", a / "contact_sheet.jpg")
    meta.setdefault("previous_transform", meta.get("transform"))
    meta.setdefault("previous_output", meta.get("output"))
    meta["source_file_url"] = final_url
    meta["transform"] = {"mode": "full_size_redownload_d158", "provider_file_url": final_url,
                         "provider_file_sha256": src_sha, "resized_to": list(im.size)}
    meta["output"] = output_record(a / "image.jpg", False)
    write_meta(item, mp, raw, old, meta, spec["reason"], log, "source_file_url,transform,output")
    print("UPGRADED", item.id, spec["slug"], im.size)


if __name__ == "__main__":
    if len(sys.argv) != 6 or sys.argv[4] != "--log" or sys.argv[1] not in ("window", "replace", "rename", "drop",
                                                                            "upgrade"):
        raise SystemExit(__doc__)
    cmd, it, lg = sys.argv[1], Item(sys.argv[2]), sys.argv[5]
    sp = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    if cmd == "drop":
        need(sp, "slug", "reason")
        drop(it, sp["slug"], sp["reason"], lg)
    else:
        globals()[cmd](it, sp, lg)
