#!/usr/bin/env python3
"""Known-pass videos for the supplement (reviewer request, 2026-11-16: the judge is checked mostly on failures).

Real benchmark items, judged with their frozen records, whose operations are all screen-space edits that can be drawn
exactly on the source: pinned photos (the whole reference image, never cropped), solid shapes, a whole-frame flip.
Each video does exactly what its prompt asks, in the asked order, so Stage 2 should pass it (Success). The first edit
starts at frame 20 (1.25 s), the second at frame 50 (3.125 s); Identity items show their photo from the first frame.
Encoding as controls_v2.write (ffmpeg libx264, one thread, bitexact, 16 fps): a rebuild gives the same bytes.
13 items, 18 paths, five records batches, all six laws, RVE and TVE (Commutativity on TVE). Outside the 36
development items.

    python pipeline/judge/known_pass.py     # videos and contact sheets in artifacts/judge_v2/known_pass/,
                                            # table pipeline/configs/judge_v2/known_pass.json,
                                            # plans pipeline/configs/judge_v2/calls/KP_<records batch>.json
The curators confirm every video by eye (contact sheets) before any judge number is used.
"""
import hashlib
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

import records_v2 as rv

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/judge_v2/known_pass"
TABLE = ROOT / "pipeline/configs/judge_v2/known_pass.json"
CONFIGS = ROOT / "pipeline/configs"
HOST = "/home/user/videogear"
FPS, FRAMES, FIRST, SECOND = 16, 81, 20, 50
INDEX = rv.load_index(ROOT / "data/intake/index.jsonl")
RED, YELLOW, BLACK, WHITE, ORANGE, GREEN = (0, 0, 230), (0, 220, 255), (0, 0, 0), (255, 255, 255), (0, 140, 255), (0, 170, 0)  # BGR


def read(path):
    cap, frames = cv2.VideoCapture(str(path)), []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    if len(frames) != FRAMES:
        raise SystemExit(f"{path}: {len(frames)} frames, expected {FRAMES}")
    return frames


def photo(item, width):
    """The whole reference image (EXIF-corrected, as the judge loads it), resized to `width`, aspect kept; BGR."""
    ref = INDEX[item]["reference_images"][0]
    with Image.open(ROOT / ref["file"]) as im:
        rgb = np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
    h = round(width * rgb.shape[0] / rgb.shape[1])
    return cv2.cvtColor(cv2.resize(rgb, (width, h), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR)


def paste(f, img, x, y):
    f[y:y + img.shape[0], x:x + img.shape[1]] = img


def box(f, x, y, w, h, colour):
    f[y:y + h, x:x + w] = colour


def disc(f, cx, cy, d, colour):
    cv2.circle(f, (cx, cy), d // 2, colour, -1, cv2.LINE_AA)


def source(item):
    return read(ROOT / INDEX[item]["source_video"]["file"])


def frames_with(src, steps):
    """steps: [(from_frame, draw(frame) -> frame)]; each later step applies on top of the earlier ones."""
    out = []
    for i, f in enumerate(src):
        f = f.copy()
        for start, draw in steps:
            if i >= start:
                f = draw(f)
        out.append(f)
    return out


def build():
    """{item: {path_key: frames}, ...} and a provenance line per item."""
    out, prov = {}, {}
    W, H = 1280, 720

    # Identity: the photo from the first frame, unchanged to the end
    for item, note in (("RVE-Identity-05", "hare photo, a quarter of the frame wide, upper-left corner, frames 0-80"),
                       ("RVE-Identity-19", "cliff photo, a quarter of the frame wide, upper-left corner, frames 0-80")):
        p = photo(item, W // 4)
        out[item] = {"single": frames_with(source(item), [(0, lambda f, p=p: (paste(f, p, 0, 0), f)[1])])}
        prov[item] = note

    # Idempotence: the inset appears once and stays (the repeat changes nothing)
    for item in ("RVE-Idempotence-14", "RVE-Idempotence-20"):
        p = photo(item, W // 4)
        out[item] = {"single": frames_with(source(item), [(FIRST, lambda f, p=p: (paste(f, p, 0, 0), f)[1])])}
        prov[item] = f"photo a quarter of the frame wide pinned top-left from frame {FIRST}; nothing changes at the repeat"

    # Inverse: the inset appears, then is removed, so the end equals the start
    for item, corner in (("RVE-Inverse-13", "bl"), ("RVE-Inverse-17", "tr")):
        p = photo(item, W // 4)
        x, y = (0, H - p.shape[0]) if corner == "bl" else (W - p.shape[1], 0)
        src = source(item)
        frames = [f.copy() for f in src]
        for i in range(FIRST, SECOND):
            paste(frames[i], p, x, y)
        out[item] = {"single": frames}
        prov[item] = f"photo a quarter of the frame wide at the {'bottom-left' if corner == 'bl' else 'top-right'} corner, frames {FIRST}-{SECOND - 1}; source only from frame {SECOND}"

    # Last-write-wins: the first write, then the second replaces it (no trace of the first)
    item = "RVE-LWW-22"
    p = photo(item, W // 4)
    src = source(item)
    frames = [f.copy() for f in src]
    for i in range(FIRST, FRAMES):
        if i < SECOND:
            box(frames[i], 0, 0, p.shape[1], p.shape[0], YELLOW)
        else:
            paste(frames[i], p, 0, 0)
    out[item] = {"single": frames}
    prov[item] = f"solid yellow rectangle {p.shape[1]}x{p.shape[0]} px at the top-left corner frames {FIRST}-{SECOND - 1}; from frame {SECOND} the whole reference photo at the same corner and size"

    item = "TVE-LWW-14"
    src = source(item)
    frames = [f.copy() for f in src]
    d = W // 4
    for i in range(FIRST, FRAMES):
        if i < SECOND:
            disc(frames[i], W // 2, H // 2, d, WHITE)
        else:
            box(frames[i], W // 2 - d // 2, H // 2 - d // 2, d, d, ORANGE)
    out[item] = {"single": frames}
    prov[item] = f"solid white disc {d} px wide at the centre frames {FIRST}-{SECOND - 1}; from frame {SECOND} a solid orange square of the same width in its place"

    # Non-commutativity: the later edit lies on top, so the two paths end differently
    item = "RVE-NonCommutativity-13"
    p = photo(item, W // 4)
    s = round(1.15 * W / 4)
    put_photo = lambda f, p=p: (paste(f, p, 0, 0), f)[1]  # noqa: E731
    put_square = lambda f, s=s: (box(f, 0, 0, s, s, RED), f)[1]  # noqa: E731
    src = source(item)
    out[item] = {"path_a": frames_with(src, [(FIRST, put_photo), (SECOND, put_square)]),
                 "path_b": frames_with(src, [(FIRST, put_square), (SECOND, put_photo)])}
    prov[item] = f"photo {p.shape[1]}x{p.shape[0]} px and solid red square {s} px, both at the top-left corner; A: photo from {FIRST}, square on top from {SECOND}; B: square from {FIRST}, photo on top from {SECOND}"

    item = "RVE-NonCommutativity-17"
    p = photo(item, W // 2)
    s = 680  # a little larger than the 640-px-wide panel; fits the 720-px height
    put_photo = lambda f, p=p: (paste(f, p, (W - p.shape[1]) // 2, (H - p.shape[0]) // 2), f)[1]  # noqa: E731
    put_square = lambda f, s=s: (box(f, (W - s) // 2, (H - s) // 2, s, s, BLACK), f)[1]  # noqa: E731
    src = source(item)
    out[item] = {"path_a": frames_with(src, [(FIRST, put_photo), (SECOND, put_square)]),
                 "path_b": frames_with(src, [(FIRST, put_square), (SECOND, put_photo)])}
    prov[item] = f"photo {p.shape[1]}x{p.shape[0]} px and solid black square {s} px, both centred; A: photo from {FIRST}, square on top from {SECOND}; B: square from {FIRST}, photo on top from {SECOND}"

    item = "TVE-NonCommutativity-19"
    d = W // 5
    put_disc = lambda f, d=d: (disc(f, d // 2, d // 2, d, RED), f)[1]  # noqa: E731
    turn = lambda f: cv2.rotate(f, cv2.ROTATE_180)  # noqa: E731
    src = source(item)
    out[item] = {"path_a": frames_with(src, [(FIRST, put_disc), (SECOND, turn)]),
                 "path_b": frames_with(src, [(FIRST, turn), (SECOND, put_disc)])}
    prov[item] = f"solid red disc {d} px wide in the top-left corner and a 180-degree turn of the whole frame; A: disc from {FIRST}, turn from {SECOND} (the disc ends bottom-right); B: turn from {FIRST}, disc from {SECOND} (top-left of the turned frame)"

    # Commutativity: two whole-frame or separate-place edits; both orders end alike
    item = "TVE-Commutativity-27"
    s = W // 5
    left = lambda f, s=s: (box(f, 0, 0, s, H, YELLOW), f)[1]  # noqa: E731
    right = lambda f, s=s: (box(f, W - s, 0, s, H, GREEN), f)[1]  # noqa: E731
    src = source(item)
    out[item] = {"path_a": frames_with(src, [(FIRST, left), (SECOND, right)]),
                 "path_b": frames_with(src, [(FIRST, right), (SECOND, left)])}
    prov[item] = f"solid yellow stripe over the left fifth ({s} px) and solid green stripe over the right fifth, top to bottom; A: yellow from {FIRST}, green from {SECOND}; B: the other order"

    item = "TVE-Commutativity-25"
    flip = lambda f: cv2.flip(f, 1)  # noqa: E731
    grey = lambda f: cv2.cvtColor(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)  # noqa: E731
    src = source(item)
    out[item] = {"path_a": frames_with(src, [(FIRST, flip), (SECOND, grey)]),
                 "path_b": frames_with(src, [(FIRST, grey), (SECOND, flip)])}
    prov[item] = f"left-right mirror flip of the whole frame and removal of all colour (grey); A: flip from {FIRST}, grey from {SECOND}; B: the other order"
    return out, prov


def write(frames, name):
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / name
    h, w = frames[0].shape[:2]
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-threads", "1", "-preset", "medium",
         "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-map_metadata", "-1",
         "-fflags", "+bitexact", "-flags:v", "+bitexact", str(out)],
        input=b"".join(np.ascontiguousarray(f).tobytes() for f in frames), capture_output=True)
    if proc.returncode:
        raise SystemExit(proc.stderr.decode())
    return {"file": f"artifacts/judge_v2/known_pass/{name}", "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "frames": len(frames)}


def sheet(item, paths):
    """Frames 0, 19, 20, 49, 50 and 80 of each path in one row, 320 px wide each."""
    rows = []
    for key, frames in paths.items():
        tiles = []
        for i in (0, FIRST - 1, FIRST, SECOND - 1, SECOND, FRAMES - 1):
            t = cv2.resize(frames[i], (320, 180), interpolation=cv2.INTER_AREA)
            cv2.putText(t, f"{key} f{i}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(t, f"{key} f{i}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
            tiles.append(t)
        rows.append(np.hstack(tiles))
    (OUT / "sheets").mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT / "sheets" / f"{item}.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])


def main():
    built, prov = build()
    frozen = json.loads((CONFIGS / "rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))
    batches = {}
    for f in sorted((CONFIGS / "rule_records_v2").glob("R*.json")):
        if f.stem in frozen["batches"] and f.stem != "R01_development":
            for item in rv.load(f):
                batches[item] = f.stem
    table, plans = [], {}
    for item, paths in built.items():
        batch = batches[item]
        record = rv.load(CONFIGS / "rule_records_v2" / f"{batch}.json")[item]
        row = INDEX[item]
        if record["prompt_sha256"] != row["prompt_sha256"]:
            raise SystemExit(f"{item}: record is stale for the prompt")
        if set(paths) != set(rv.path_keys(record["law"])):
            raise SystemExit(f"{item}: paths {sorted(paths)} are not {rv.path_keys(record['law'])}")
        vids = {key: write(frames, f"known_pass__{item}__{key}.mp4") for key, frames in paths.items()}
        sheet(item, paths)
        src, refs = row["source_video"], row.get("reference_images") or []
        table.append({"item": item, "task": record["task"], "law": record["law"], "record_batch": batch, "paths": vids,
                      "expected": "pass", "provenance": f"source {src['file']} (sha256 {src['sha256']}); {prov[item]}"})
        for key in rv.path_keys(record["law"]):
            plans.setdefault(batch, []).append({
                "call_id": f"known_pass__{item}__{key}", "model": "known_pass", "control_type": "known_pass", "expected": "pass",
                "item": item, "path_key": key, "task": record["task"],
                "video": f"{HOST}/{vids[key]['file']}", "video_sha256": vids[key]["sha256"],
                "source": {"path": f"{HOST}/{src['file']}", "sha256": src["sha256"]},
                "references": [{"slug": r["slug"], "path": f"{HOST}/{r['file']}", "sha256": r["sha256"],
                                "label": f"reference image {i + 1}"} for i, r in enumerate(refs)] if record["task"] in rv.REFERENCE_TASKS else []})
    TABLE.write_text(json.dumps({"pass_definition": "Stage 2 success (D248)", "first_frame": FIRST, "second_frame": SECOND,
                                 "items": table}, indent=1) + "\n", encoding="utf-8")
    for batch, calls in plans.items():
        plan = {"plan": f"KP_{batch}", "records_batch": batch, "records_sha256": frozen["batches"][batch]["sha256"]["records"], "calls": calls}
        (CONFIGS / "judge_v2/calls" / f"KP_{batch}.json").write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")
    print(f"{len(table)} items, {sum(len(t['paths']) for t in table)} paths, plans: {sorted(plans)}")


if __name__ == "__main__":
    main()
