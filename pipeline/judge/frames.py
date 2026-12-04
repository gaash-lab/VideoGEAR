#!/usr/bin/env python3
"""Visual input protocol of the judge (D246 section 2.1 item 4, frozen before G1).

Output video: times t = 0, 0.25 s, 0.5 s, ... while the frame exists, plus the last frame;
frame index = round half up of t x native fps; duplicates removed. Long side 896 (`GRID_SIDE`; `judge_v2.py --grid-side` changes it), aspect kept,
short side rounded to a multiple of 32 (16:9 gives 896 x 512), so the processor does not
resize again. Editing source: sampled at the same times (81 frames at 16 fps; a time past its
end uses its last frame). Stills: first and last output frame at long side 896. References:
long side 896, in the record's order. Every image is returned as an RGB PIL image with a
manifest entry (index, time, size, SHA-256 of the RGB bytes); the engine gets the images as a
list, so it does no second sampling.

Decoding is done with OpenCV on the judge host; the manifest records its version.
"""

import hashlib
import math

import cv2
import numpy as np
from PIL import Image, ImageOps

STEP = 0.25
GRID_SIDE = 896
STILL_SIDE = 896
SOURCE_FPS = 16.0
SOURCE_FRAMES = 81


def half_up(x):
    return int(math.floor(x + 0.5))


def size_for(width, height, side):
    """(w, h) with long side `side` and the short side rounded to a multiple of 32."""
    long_, short = max(width, height), min(width, height)
    short_new = max(32, half_up(side * short / long_ / 32) * 32)
    return (side, short_new) if width >= height else (short_new, side)


def resize(rgb, side):
    w, h = size_for(rgb.shape[1], rgb.shape[0], side)
    return cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA)


def tensor_sha(rgb):
    head = f"{rgb.shape[0]}x{rgb.shape[1]}x{rgb.shape[2]}|".encode()
    return hashlib.sha256(head + np.ascontiguousarray(rgb).tobytes()).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def decode(path):
    """All frames as RGB arrays, and the native fps."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"cannot open video {path}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    cap.release()
    if not frames or not fps or fps <= 0:
        raise ValueError(f"no frames or no fps in {path}")
    return frames, float(fps)


def grid(n, fps):
    """[(time_s, index)] for an n-frame video: the 4 fps grid plus the last frame."""
    out, seen, k = [], set(), 0
    while True:
        t = k * STEP
        index = half_up(t * fps)
        if index > n - 1:
            break
        if index not in seen:
            seen.add(index)
            out.append((t, index))
        k += 1
    if n - 1 not in seen:
        out.append(((n - 1) / fps, n - 1))
    return out


def source_indices(times):
    """Source frame index for each output time; duplicates removed, order kept."""
    out, seen = [], set()
    for t in times:
        index = min(SOURCE_FRAMES - 1, half_up(t * SOURCE_FPS))
        if index not in seen:
            seen.add(index)
            out.append((index / SOURCE_FPS, index))
    return out


def entry(kind, rgb, index=None, time=None, label=None):
    item = {"kind": kind, "width": rgb.shape[1], "height": rgb.shape[0], "rgb_sha256": tensor_sha(rgb)}
    if index is not None:
        item["index"] = index
        item["time_s"] = round(time, 4)
    if label is not None:
        item["label"] = label
    return item


def sample_output(path):
    frames, fps = decode(path)
    points = grid(len(frames), fps)
    images, manifest = [], []
    for t, index in points:
        rgb = resize(frames[index], GRID_SIDE)
        images.append(rgb)
        manifest.append(entry("output_frame", rgb, index, t))
    for kind, index in (("output_first_still", 0), ("output_last_still", len(frames) - 1)):
        rgb = resize(frames[index], STILL_SIDE)
        images.append(rgb)
        manifest.append(entry(kind, rgb, index, index / fps))
    info = {"file_sha256": file_sha(path), "native_frames": len(frames), "native_fps": fps,
            "native_width": frames[0].shape[1], "native_height": frames[0].shape[0]}
    return images, manifest, info, [t for t, _ in points]


def sample_source(path, times):
    frames, fps = decode(path)
    if len(frames) != SOURCE_FRAMES or abs(fps - SOURCE_FPS) > 1e-3:
        raise ValueError(f"source {path}: {len(frames)} frames at {fps} fps, expected 81 at 16")
    images, manifest = [], []
    for t, index in source_indices(times):
        rgb = resize(frames[index], GRID_SIDE)
        images.append(rgb)
        manifest.append(entry("source_frame", rgb, index, t))
    return images, manifest, {"file_sha256": file_sha(path)}


def load_reference(path, label):
    with Image.open(path) as image:
        rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    rgb = resize(rgb, STILL_SIDE)
    return rgb, {**entry("reference", rgb, label=label), "file_sha256": file_sha(path)}


def to_pil(rgb):
    return Image.fromarray(rgb, mode="RGB")


def protocol():
    return {"version": "frames_v1", "step_s": STEP, "grid_long_side": GRID_SIDE,
            "still_long_side": STILL_SIDE, "rounding": "half up; short side to a multiple of 32",
            "interpolation": "cv2.INTER_AREA", "decoder": f"opencv {cv2.__version__}",
            "source": "same times, 81 frames at 16 fps, last frame past its end"}


if __name__ == "__main__":
    # self-check of the grid arithmetic
    assert [i for _, i in grid(81, 16.0)] == list(range(0, 81, 4))
    assert [i for _, i in grid(121, 24.0)] == list(range(0, 121, 6))
    assert grid(49, 8.0)[-1] == (6.0, 48) and len(grid(49, 8.0)) == 25
    assert grid(10, 16.0) == [(0.0, 0), (0.25, 4), (0.5, 8), (9 / 16, 9)]
    assert [i for _, i in source_indices([0, 0.25, 5.0, 6.0, 7.0])] == [0, 4, 80]
    assert size_for(1280, 720, 896) == (896, 512) and size_for(720, 1280, 896) == (512, 896)
    assert size_for(832, 480, 896) == (896, 512) and size_for(1024, 1024, 896) == (896, 896)
    print("frames self-check passed")
