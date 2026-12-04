#!/usr/bin/env python3
"""Gemini Omni 1.2 Flash adapter (closed model, Gemini API; runs on this PC, no GPU).

Inputs go to the service unchanged (canonical files, no transform). The output geometry is not
published by Google, so it is measured once on the 12 pilot calls: with VFBENCH_GEMINI_MEASURE=1
the adapter returns the measured geometry (recorded as `measured_not_checked`). After the pilot,
geometry.json freezes the measured values and every later call is checked against them.
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import input_records, probe_geometry, write_json  # noqa: E402

NAME = "gemini_omni_1_2_flash"
MODEL_DIR = Path(__file__).resolve().parent
GEOMETRY = MODEL_DIR / "geometry.json"


def prepare(job, ctx):
    # absolute paths: the runner works in MODEL_DIR, so a relative --artifact-root would not resolve there
    run_dir, output = Path(ctx["run_dir"]).resolve(), Path(ctx["output"]).resolve()
    job_file = str(Path(write_json(run_dir / "job.json", job)).resolve())
    return {"job_file": job_file, "meta_file": str(run_dir / "gemini_meta.json"),
            "output": str(output), "input_records": input_records(job), "derived_inputs": [],
            "mask_used": None, "condition": "gemini_api_720p_16x9_5s_seed0_no_prompt_change"}


def command(job, ctx, prepared):
    return {"argv": [sys.executable, "-I", str(MODEL_DIR / "runner.py"), "--job", prepared["job_file"],
                     "--output", prepared["output"], "--meta", prepared["meta_file"]],
            "cwd": str(MODEL_DIR), "env": {"PYTHONUNBUFFERED": "1"}}


def expected_output(job, prepared):
    if os.environ.get("VFBENCH_GEMINI_MEASURE") == "1":
        g = probe_geometry(prepared["output"])
        g["measured_not_checked"] = True
        return g
    if not GEOMETRY.is_file():
        raise SystemExit("geometry.json missing: run the pilot with VFBENCH_GEMINI_MEASURE=1 first")
    frozen = json.loads(GEOMETRY.read_text(encoding="utf-8"))
    return frozen[job["task_mode"]] if job["task_mode"] in frozen else frozen["default"]
