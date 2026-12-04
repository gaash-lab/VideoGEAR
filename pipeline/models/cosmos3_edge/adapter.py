#!/usr/bin/env python3
"""Cosmos3-Edge adapter: prompt-only text-to-video through the cosmos-framework CLI.

The official CLI reads a JSON input file and writes into an output folder, so the adapter
writes that input file and the runner picks up the produced file.
"""

import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import geometry_from_settings, input_records, write_json  # noqa: E402

NAME = "cosmos3_edge"
CODE_SUBDIR = "code/cosmos-framework"
MODEL_SUBDIR = "model/nvidia--Cosmos3-Edge"


def prepare(job, ctx):
    """One sample object, with the field names of the pinned CLI (commit 9f008aea).

    Checked against `cosmos_framework/inference/common/args.py` on 2026-09-25: a `.json`
    input is read as ONE object, and samples forbid unknown fields, so the keys below must
    match exactly. Prompt upsampling is a separate script in that commit and never runs
    during inference, so no flag is needed to keep the prompt unchanged.
    """
    settings = job["settings"]
    payload = {
        "name": "videogear",
        "model_mode": settings["model_mode"],
        "prompt": job["prompt"],
        "aspect_ratio": settings["aspect_ratio"],
        "resolution": settings["resolution"],
        "num_frames": settings["num_frames"],
        "fps": settings["fps"],
        "num_steps": settings["num_steps"],
        "guidance": settings["guidance"],
        "shift": settings["shift"],
    }
    input_file = write_json(ctx["run_dir"] / "input.json", payload)
    (ctx["run_dir"] / "generated").mkdir(exist_ok=True)
    return {"input_file": input_file, "generated_dir": str(ctx["run_dir"] / "generated"),
            "input_records": input_records(job), "derived_inputs": [], "mask_used": None}


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    argv = [str(root / CODE_SUBDIR / ".venv/bin/python"), "-m",
            "cosmos_framework.scripts.inference",
            "--parallelism-preset=latency",
            "-i", prepared["input_file"],
            "-o", prepared["generated_dir"],
            "--checkpoint-path", str(root / MODEL_SUBDIR),
            "--guardrails" if job["settings"]["guardrails"] else "--no-guardrails",
            "--seed", str(job["seed"])]
    resident = os.environ.get('VFBENCH_COSMOS_RESIDENT_INFO')
    if resident:
        argv = [str(root / CODE_SUBDIR / '.venv/bin/python'),
                str(ctx['project_root'] / 'pipeline/models/cosmos3_edge/persistent.py'),
                'request', '--info', resident, '--input', prepared['input_file'],
                '--output', prepared['generated_dir'], '--seed', str(job['seed'])]
    return {"argv": argv, "cwd": str(root / CODE_SUBDIR),
            # HF_HOME: the framework reads Wan2.2_VAE.pth from the Hugging Face cache at start;
            # setup.sh puts it into model/hf-home, and the call runs offline.
            "env": {"PYTHONUNBUFFERED": "1",  # the runner owns CUDA_VISIBLE_DEVICES
                    "HF_HOME": str(root / "model/hf-home")},
            "collect_output": {"search_dir": prepared["generated_dir"], "pattern": "vision.mp4"}}


def expected_output(job):
    # The model record fixes 832 x 480, 121 frames, 24 FPS for this 480p 16:9 setting.
    settings = job["settings"]
    return {"width": 832, "height": 480,
            "num_frames": settings["num_frames"], "fps": settings["fps"]}
