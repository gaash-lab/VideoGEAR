#!/usr/bin/env python3
"""Wan2.1-VACE-1.3B adapter.

The official `generate.py` takes one VACE task. The family comes from the inputs:
`--src_ref_images` for references, `--src_video` for the source, and `--src_mask` for the
reviewed mask. `--offload_model` is always passed from the plan (D173).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import (absolute_inputs, derive_video, derived_dir,  # noqa: E402
                          geometry_from_settings, input_records)

NAME = "wan2_1_vace_1_3b"
CODE_SUBDIR = "code/Wan2.1"
MODEL_SUBDIR = "model/Wan-AI--Wan2.1-VACE-1.3B"
TASK = "vace-1.3B"


def prepare(job, ctx):
    """Bring the source video and its mask to the geometry this model runs at.

    The canonical inputs are 1280x720. VACE 1.3B runs at 832x480, so a source video and a
    mask are derived once, cached, and recorded with both hashes. The mask keeps hard edges,
    because grey pixels would change which area the model may edit.
    """
    paths = absolute_inputs(job, ctx["project_root"])
    settings = job["settings"]
    width, height, frames = settings["width"], settings["height"], settings["num_frames"]
    cache = derived_dir(ctx)
    derived = []

    if paths["source_video"]:
        target = cache / f"{job['program_id']}_source_{width}x{height}.mp4"
        # VACE reads the source at 16 fps from frame 0; resample first, or 81 frames of a
        # 24 fps clip cover only 3.4 s instead of 5.06 s (checked 2026-10-02)
        record = derive_video(paths["source_video"], target, width, height,
                              fps=settings["fps"], frames=frames)
        derived.append({"role": "source_video", **record})
        paths["source_video"] = record["path"]
    if paths["mask"]:
        target = cache / f"{job['program_id']}_mask_{width}x{height}.mp4"
        record = derive_video(paths["mask"], target, width, height, frames=frames,
                              binary_mask=True)
        derived.append({"role": "mask", **record})
        paths["mask"] = record["path"]

    return {"inputs": paths, "input_records": input_records(job), "derived_inputs": derived,
            "mask_used": paths["mask"]}


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    settings = job["settings"]
    paths = prepared["inputs"]
    argv = [str(root / "env/bin/python"), "generate.py",
            "--task", TASK,
            "--size", f"{settings['width']}*{settings['height']}",
            "--frame_num", str(settings["num_frames"]),
            "--ckpt_dir", str(root / MODEL_SUBDIR),
            "--prompt", job["prompt"],
            "--base_seed", str(job["seed"]),
            "--sample_solver", settings["sample_solver"],
            "--sample_steps", str(settings["sample_steps"]),
            "--sample_shift", str(settings["sample_shift"]),
            "--sample_guide_scale", str(settings["guide_scale"]),
            "--save_file", str(ctx["output"])]
    if paths["references"]:
        argv += ["--src_ref_images", ",".join(paths["references"])]
    if paths["source_video"]:
        argv += ["--src_video", paths["source_video"]]
    if paths["mask"]:
        argv += ["--src_mask", paths["mask"]]
    # Always explicit: without the flag, generate.py turns offload ON for a single GPU
    # (`False if world_size > 1 else True`), and the call would not match the plan (D173).
    argv += ["--offload_model", str(settings["offload_model"])]
    return {"argv": argv, "cwd": str(root / CODE_SUBDIR),
            "env": {"PYTHONUNBUFFERED": "1"}}  # the runner owns CUDA_VISIBLE_DEVICES


def expected_output(job):
    return geometry_from_settings(job["settings"])
