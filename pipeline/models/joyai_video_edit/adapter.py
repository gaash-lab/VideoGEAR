#!/usr/bin/env python3
"""JoyAI-Video-Edit adapter: text-guided and reference-guided editing of one source video.

Recorded exception to the no-offload rule (D123, D126): the bf16 transformer (32.6 GB), the
MiMo-VL encoder (16.6 GB), and the VAE do not fit a 47 GB slice together, so the runner uses
`enable_model_cpu_offload`, as the official example does. Whole components move to the GPU
one at a time; no layer is offloaded during a step. The condition name records this.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import absolute_inputs, geometry_from_settings, input_records, write_json  # noqa: E402

NAME = "joyai_video_edit"
MODEL_DIR = Path(__file__).resolve().parent
MODEL_SUBDIR = "model/jdopensource--JoyAI-Video-Edit-Diffusers"
TEXT_ENCODER_SUBDIR = "model/XiaomiMiMo--MiMo-VL-7B-RL-2508"
CONDITION = "model_cpu_offload_required_by_size"


def prepare(job, ctx):
    paths = absolute_inputs(job, ctx["project_root"])
    if not paths["source_video"]:
        raise ValueError(f"{job['job_id']}: an edit needs a source video")
    if len(paths["references"]) != (1 if job["task_type"] == "rv2v" else 0):
        raise ValueError(f"{job['job_id']}: task {job['task_type']} and the reference images do not match")
    job_file = write_json(ctx["run_dir"] / "job.json", job)
    return {"job_file": job_file, "inputs": paths, "input_records": input_records(job),
            "derived_inputs": [], "mask_used": None, "condition": CONDITION}


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    argv = [str(root / "env/bin/python"), str(MODEL_DIR / "runner.py"),
            "--job", prepared["job_file"],
            "--model", str(root / MODEL_SUBDIR),
            "--text-encoder", str(root / TEXT_ENCODER_SUBDIR),
            "--source", prepared["inputs"]["source_video"],
            "--output", str(ctx["output"])]
    if prepared["inputs"]["references"]:
        argv += ["--reference", prepared["inputs"]["references"][0]]
    return {"argv": argv, "cwd": str(ctx["run_dir"]),
            "env": {"PYTHONUNBUFFERED": "1"}}  # the runner owns CUDA_VISIBLE_DEVICES


def expected_output(job):
    return geometry_from_settings(job["settings"])
