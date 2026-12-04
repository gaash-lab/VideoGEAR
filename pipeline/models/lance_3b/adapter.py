#!/usr/bin/env python3
"""Lance adapter: prompt-only generation and source-video editing.

The official entry point is a shell script that reads a case file and writes into an output
folder, so the runner collects the produced file.
"""

import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import absolute_inputs, input_records, geometry_from_settings, write_json  # noqa: E402

NAME = "lance_3b"
MODEL_DIR = Path(__file__).resolve().parent
CODE_SUBDIR = "code/Lance"
MODEL_SUBDIR = "model/bytedance-research--Lance/Lance_3B_Video"
ENTRY = "inference_lance.sh"


def _plan_module(name="build_plan"):
    spec = importlib.util.spec_from_file_location("lance_" + name, MODEL_DIR / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(job, ctx):
    code = ctx["artifact_root"] / CODE_SUBDIR
    # CLI inspection uses an unprovisioned root; a real runtime must match the patch.
    seed_correction = _plan_module("seed_patch").verify(code) if code.is_dir() else None
    paths = absolute_inputs(job, ctx["project_root"])
    if job["family"] in ("TVE", "TAE") and not paths["source_video"]:
        raise ValueError(f"{job['job_id']}: this family needs a source video")
    module = _plan_module()
    case = module.case(job, ctx["project_root"]) if hasattr(module, "case") else {
        "task": job["task_type"], "prompt": job["prompt"],
        "video": paths["source_video"]}
    case_file = write_json(ctx["run_dir"] / "case.json", case)
    (ctx["run_dir"] / "generated").mkdir(exist_ok=True)
    return {"case_file": case_file, "inputs": paths, "input_records": input_records(job),
            "derived_inputs": [], "mask_used": None,
            "generated_dir": str(ctx["run_dir"] / "generated"), "seed_correction": seed_correction}


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    settings = job["settings"]
    argv = ["bash", str(root / CODE_SUBDIR / ENTRY),
            "--TASK_NAME", job["task_type"],
            "--MODEL_PATH", str(root / MODEL_SUBDIR),
            "--CONFIG_PATH", prepared["case_file"],
            "--VALIDATION_NUM_TIMESTEPS", str(settings["num_inference_steps"]),
            "--VALIDATION_TIMESTEP_SHIFT", str(settings["timestep_shift"]),
            "--VALIDATION_DATA_SEED", str(job["seed"]),
            "--CFG_TEXT_SCALE", str(settings["cfg_text_scale"]),
            "--USE_KVCACHE", "true" if settings["use_kv_cache"] else "false",
            "--ENHANCE_PROMPT", "false",  # prompt extension stays off
            "--NUM_FRAMES", str(settings["num_frames"]),
            "--VIDEO_HEIGHT", str(settings["height"]),
            "--VIDEO_WIDTH", str(settings["width"]),
            "--RESOLUTION", settings["resolution"],
            "--TEXT_TEMPLATE", "true",
            "--SAVE_PATH_GEN", prepared["generated_dir"]]
    # The official script starts `accelerate launch` by name, so the model environment must
    # be first on PATH (without it: "accelerate: command not found", Modal, 2026-10-07).
    return {"argv": argv, "cwd": str(root / CODE_SUBDIR),
            "env": {"PYTHONUNBUFFERED": "1",  # the runner owns CUDA_VISIBLE_DEVICES
                    "PATH": str(root / "env/bin") + os.pathsep + os.environ.get("PATH", "")},
            "collect_output": {"search_dir": prepared["generated_dir"], "pattern": "*.mp4"}}


def expected_output(job):
    expected = geometry_from_settings(job["settings"])
    if job["family"] != "T2V":
        # An edit has the length of its source, sampled at 12 fps in steps of 4 frames: the
        # 81-frame window at 16 fps (5.06 s, D158) gives 61 frames. NUM_FRAMES is the T2V
        # length only. Measured on Modal, 2026-10-07: all three edits had 61 frames.
        expected["num_frames"] = 61
    return expected
