#!/usr/bin/env python3
"""Phantom-Wan-1.3B adapter: subject-to-video from one or more ordered references."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import absolute_inputs, input_records, geometry_from_settings, write_json  # noqa: E402

NAME = "phantom_wan_1_3b"
CODE_SUBDIR = "code/Phantom"
BASE_CKPT = "model/Wan-AI--Wan2.1-T2V-1.3B"
PHANTOM_CKPT = "model/bytedance-research--Phantom/Phantom-Wan-1.3B.pth"


def prepare(job, ctx):
    paths = absolute_inputs(job, ctx["project_root"])
    if not paths["references"]:
        raise ValueError(f"{job['job_id']}: Phantom needs at least one reference image")
    if any("," in p for p in paths["references"]):
        raise ValueError("a reference path contains a comma, which the official flag cannot pass")
    return {"inputs": paths, "input_records": input_records(job), "derived_inputs": [],
            "reference_order": job["reference_order"], "mask_used": None}


def native_command(job, ctx, prepared):
    root = ctx["artifact_root"]
    settings = job["settings"]
    argv = [str(root / "env/bin/python"), "generate.py",
            "--task", job["task"],
            "--size", settings["size"],
            "--ckpt_dir", str(root / BASE_CKPT),
            "--phantom_ckpt", str(root / PHANTOM_CKPT),
            "--ref_image", ",".join(prepared["inputs"]["references"]),
            "--prompt", job["prompt"],
            "--base_seed", str(job["seed"]),
            "--frame_num", str(settings["num_frames"]),
            "--sample_fps", str(settings["fps"]),
            "--sample_steps", str(settings["sample_steps"]),
            "--sample_shift", str(settings["sample_shift"]),
            "--sample_solver", settings["sample_solver"],
            "--sample_guide_scale_img", str(settings["guide_scale_image"]),
            "--sample_guide_scale_text", str(settings["guide_scale_text"]),
            "--offload_model", "false",  # D123/D126
            "--save_file", str(ctx["output"])]
    return {"argv": argv, "cwd": str(root / CODE_SUBDIR),
            "env": {"PYTHONUNBUFFERED": "1"}}  # the runner owns CUDA_VISIBLE_DEVICES


def command(job, ctx, prepared):
    call = native_command(job, ctx, prepared)
    info = os.environ.get('VFBENCH_PHANTOM_RESIDENT_INFO')
    if info:
        request = write_json(ctx['run_dir'] / 'resident_job.json', job)
        call['argv'] = [call['argv'][0], str(ctx['project_root'] /
            'pipeline/models/phantom_wan_1_3b/persistent.py'), 'request',
            '--info', info, '--input', request, '--output', str(ctx['output'])]
    return call


def expected_output(job):
    return geometry_from_settings(job["settings"])
