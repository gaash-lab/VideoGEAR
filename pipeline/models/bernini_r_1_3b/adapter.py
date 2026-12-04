#!/usr/bin/env python3
"""Bernini-R-1.3B adapter for the shared runner.

The official entry point takes one case file that names the task type, the guidance
mode, the prompt, the optional source video, and the reference images. The shared
runner does everything else.
"""

import importlib.util
from pathlib import Path

NAME = "bernini_r_1_3b"
MODEL_DIR = Path(__file__).resolve().parent
ENTRY_SCRIPT = "infer_single_gpu.py"
CODE_SUBDIR = "code/Bernini"
MODEL_SUBDIR = "model/ByteDance--Bernini-R-1.3B-Diffusers"


def _build_plan():
    spec = importlib.util.spec_from_file_location("bernini_build_plan", MODEL_DIR / "build_plan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(job, ctx):
    """Write the official case file. Bernini takes the canonical inputs unchanged."""
    import json

    module = _build_plan()
    case = module.write_case(job, ctx["project_root"], ctx["output"])
    case_path = ctx["run_dir"] / "case.json"
    case_path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
    assets = ([job["source_video"]] if job.get("source_video") else []) + (job.get("reference_images") or [])
    return {
        "case_file": str(case_path),
        "derived_inputs": [],  # no transform: the canonical files are used as they are
        "input_assets": [{"local": a["local"], "sha256": a["sha256"]} for a in assets],
        "mask_used": None,  # Bernini has no mask input, so it gets no mask credit
    }


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    settings = job["settings"]
    argv = [
        str(root / "env/bin/python"), ENTRY_SCRIPT,
        "--config", str(root / MODEL_SUBDIR),
        "--case", prepared["case_file"],
        "--seed", str(job["seed"]),
        "--width", str(settings["width"]),
        "--height", str(settings["height"]),
        "--num_frames", str(settings["num_frames"]),
        "--fps", str(settings["fps"]),
        "--num_inference_steps", str(settings["num_inference_steps"]),
        "--flow_shift", str(settings["flow_shift"]),
    ]
    return {"argv": argv, "cwd": str(root / CODE_SUBDIR),
            "env": {"PYTHONUNBUFFERED": "1"}}  # the runner owns CUDA_VISIBLE_DEVICES


def expected_output(job):
    settings = job["settings"]
    return {"width": settings["width"], "height": settings["height"],
            "num_frames": settings["num_frames"], "fps": settings["fps"]}
