#!/usr/bin/env python3
"""Small helpers that every model adapter can use.

Rules that hold for every adapter:
- The canonical input files are never changed in place. A derived file goes under
  `pipeline/models/<model>/derived/` with a record of the exact transform.
- Offload flags stay off. A model that cannot run without them is reported, not hidden.
- The adapter only prepares input and builds the command. Timing, validation, hashing,
  and promotion belong to `run_call.py`.
"""

import hashlib
import json
import subprocess
from pathlib import Path


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def absolute_inputs(job, project_root):
    """Return the absolute paths of the canonical inputs this job uses."""
    root = Path(project_root)
    out = {"references": [], "source_video": None, "mask": None}
    for ref in job.get("reference_images") or []:
        out["references"].append(str((root / ref["local"]).resolve()))
    if job.get("source_video"):
        out["source_video"] = str((root / job["source_video"]["local"]).resolve())
    mask = job.get("mask")
    if isinstance(mask, dict) and mask.get("path"):
        out["mask"] = str((root / mask["path"]).resolve())
    return out


def input_records(job):
    """Return the hash record of every canonical input, for the attempt evidence."""
    records = [{"role": "reference", "local": r["local"], "sha256": r["sha256"]}
               for r in (job.get("reference_images") or [])]
    if job.get("source_video"):
        records.append({"role": "source_video", "local": job["source_video"]["local"],
                        "sha256": job["source_video"]["sha256"]})
    mask = job.get("mask")
    if isinstance(mask, dict) and mask.get("path"):
        records.append({"role": "mask", "local": mask["path"], "sha256": mask.get("sha256")})
    return records


def write_json(path, payload):
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(path)


def probe_frames(path):
    """Count the real frames of a video. Used where a model's output length follows input."""
    argv = ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
            "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)]
    return int(subprocess.run(argv, capture_output=True, text=True, check=True).stdout.strip())


def probe_geometry(path):
    """Width, height, frame count, and frame rate of a video."""
    data = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json",
         str(path)], capture_output=True, text=True, check=True).stdout)
    stream = data["streams"][0]
    num, den = (int(x) for x in stream["avg_frame_rate"].split("/"))
    frames = stream.get("nb_frames")
    if frames is None:
        frames = probe_frames(path)
    return {"width": int(stream["width"]), "height": int(stream["height"]),
            "num_frames": int(frames), "fps": round(num / den, 4) if den else 0.0}


def derive_video(source, destination, width, height, fps=None, frames=None, binary_mask=False):
    """Make the version of a canonical input that one model needs, and record the change.

    The canonical file is never touched. A mask is resized with nearest-neighbour sampling
    and then re-thresholded, so it stays strictly black and white: any smoothing would turn
    control pixels into grey and change what the model edits.
    """
    source, destination = Path(source), Path(destination)
    before = probe_geometry(source)
    if (before["width"], before["height"]) == (width, height) and not fps and not frames:
        return {"derived": False, "path": str(source), "geometry": before,
                "reason": "the canonical file already has the geometry this model needs"}

    destination.parent.mkdir(parents=True, exist_ok=True)
    scale = f"scale={width}:{height}:flags={'neighbor' if binary_mask else 'bicubic'}"
    filters = [scale] + (["format=gray", "eq=contrast=1000:brightness=0", "format=yuv420p"]
                         if binary_mask else [])
    argv = ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf", ",".join(filters)]
    if fps:
        argv += ["-r", str(fps)]
    if frames:
        argv += ["-frames:v", str(frames)]
    argv += ["-an", "-c:v", "libx264", "-preset", "veryslow", "-crf", "12" if binary_mask else "16",
             "-pix_fmt", "yuv420p", str(destination)]
    subprocess.run(argv, check=True, capture_output=True)
    after = probe_geometry(destination)
    record = {"derived": True, "path": str(destination), "source": str(source),
              "source_sha256": sha256_file(source), "sha256": sha256_file(destination),
              "geometry_before": before, "geometry_after": after,
              "binary_mask": binary_mask, "ffmpeg_args": argv[1:]}
    (destination.parent / (destination.stem + ".derive.json")).write_text(
        json.dumps(record, indent=1) + "\n", encoding="utf-8")
    if after["num_frames"] != (frames or before["num_frames"]):
        raise ValueError(f"derived file has {after['num_frames']} frames, expected "
                         f"{frames or before['num_frames']}: {destination}")
    return record


def derived_dir(ctx):
    """Per-model cache for derived inputs, beside that model's code."""
    path = Path(__file__).resolve().parents[1] / "models" / ctx["model"] / "derived"
    path.mkdir(parents=True, exist_ok=True)
    return path


def geometry_from_settings(settings, width_key="width", height_key="height",
                           frames_key="num_frames", fps_key="fps"):
    """Read the expected output geometry out of a plan's frozen settings."""
    if width_key not in settings and ("size" in settings or "resolution" in settings):
        raw = str(settings.get("size") or settings["resolution"])
        width, height = (int(x) for x in raw.replace("x", "*").split("*"))
    else:
        width, height = int(settings[width_key]), int(settings[height_key])
    return {"width": width, "height": height,
            "num_frames": int(settings[frames_key]), "fps": settings[fps_key]}
