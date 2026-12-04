#!/usr/bin/env python3
"""SANA-Streaming adapter: instruction editing of one source video (TVE, TAE).

The official entry point takes the prompt and the source video on the command line and
writes one MP4 into an output folder. Every default of `--mode bidirectional_short` is
passed from the plan, also the ones that the script sets at run time (`motion_score`), so
the record is what ran. The negative prompt is not passed: the script's own default applies.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import absolute_inputs, input_records, geometry_from_settings  # noqa: E402

NAME = "sana_streaming"
CODE_SUBDIR = "code/Sana"
ENTRY = "inference_video_scripts/v2v/inference_sana_streaming.py"
CHECKPOINT = "model/Efficient-Large-Model--SANA-Streaming_bidirectional/dit/sana_bidirectional_short.pth"
OUTPUT_NAME = "output.mp4"


def prepare(job, ctx):
    paths = absolute_inputs(job, ctx["project_root"])
    if not paths["source_video"] or paths["references"]:
        raise ValueError(f"{job['job_id']}: this model takes one source video and text only")
    generated = ctx["run_dir"] / "generated"
    generated.mkdir(exist_ok=True)
    return {"inputs": paths, "input_records": input_records(job),
            # No file of ours: the script reads the first 81 frames of the canonical source and
            # resizes and centre-crops them to 1280x704 itself (ResizeCrop in the pinned code).
            "derived_inputs": [], "mask_used": None, "generated_dir": str(generated)}


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    settings = job["settings"]
    code = root / CODE_SUBDIR
    argv = [str(root / "env/bin/python"), ENTRY,
            "--mode", settings["mode"],
            "--config", settings["config"],
            "--model_path", str(root / CHECKPOINT),
            "--prompt", job["prompt"],
            "--video_path", prepared["inputs"]["source_video"],
            "--output_dir", prepared["generated_dir"],
            "--output_name", OUTPUT_NAME,
            "--num_frames", str(settings["num_frames"]),
            "--height", str(settings["height"]),
            "--width", str(settings["width"]),
            "--fps", str(settings["fps"]),
            "--step", str(settings["step"]),
            "--cfg_scale", str(settings["cfg_scale"]),
            "--flow_shift", str(settings["flow_shift"]),
            "--motion_score", str(settings["motion_score"]),
            "--seed", str(job["seed"])]
    return {"argv": argv, "cwd": str(code),
            # The script loads the text encoder and the VAE by repository name from the
            # Hugging Face cache; setup.sh puts the pinned revisions into model/hf-home, and
            # the call runs offline so that no newer revision can replace them.
            "env": {"PYTHONUNBUFFERED": "1",  # the runner owns CUDA_VISIBLE_DEVICES
                    "PYTHONPATH": str(code),
                    "HF_HOME": str(root / "model/hf-home"), "HF_HUB_OFFLINE": "1"},
            "collect_output": {"search_dir": prepared["generated_dir"], "pattern": OUTPUT_NAME}}


def expected_output(job):
    return geometry_from_settings(job["settings"])
