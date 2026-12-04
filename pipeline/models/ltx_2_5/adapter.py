#!/usr/bin/env python3
"""LTX-2.5 adapter: prompt-only text-to-video through the pinned diffusers pipeline.

Recorded exception to the no-offload rule (D123, D126): the selected BF16 component set is
about 71 GB, so it cannot be held whole on the 47 GB HPC slice. The official runner uses
`enable_sequential_cpu_offload`. This condition therefore runs with offload and must pass
the throughput gate on measured wall time, or leave the roster. The condition name records
this, so the paper does not present it as a no-offload run.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from adapter_util import geometry_from_settings, input_records, write_json  # noqa: E402

NAME = "ltx_2_5"
MODEL_DIR = Path(__file__).resolve().parent
MODEL_SUBDIR = "model/Lightricks--LTX-2.5-Diffusers"
CONDITION = "sequential_cpu_offload_required_by_size"


def prepare(job, ctx):
    if job.get("source_video") or job.get("reference_images"):
        raise ValueError(f"{job['job_id']}: this base condition is prompt-only T2V")
    job_file = write_json(ctx["run_dir"] / "job.json", job)
    return {"job_file": job_file, "input_records": input_records(job), "derived_inputs": [],
            "mask_used": None, "condition": CONDITION}


def command(job, ctx, prepared):
    root = ctx["artifact_root"]
    resident = os.environ.get('VFBENCH_LTX_RESIDENT_INFO')
    if resident:
        return {"argv": [str(root / "venv/bin/python"), str(MODEL_DIR / "persistent.py"),
                         "request", "--info", resident, "--input", prepared['job_file'],
                         "--output", str(ctx['output'])], "cwd": str(root / "code/diffusers"),
                "env": {"PYTHONUNBUFFERED": "1"}}
    argv = [str(root / "venv/bin/python"), str(MODEL_DIR / "runner.py"),
            "--job", prepared["job_file"],
            "--model", str(root / MODEL_SUBDIR),
            "--output", str(ctx["output"])]
    return {"argv": argv, "cwd": str(root / "code/diffusers"),
            "env": {"PYTHONUNBUFFERED": "1"}}  # the runner owns CUDA_VISIBLE_DEVICES


def expected_output(job):
    return geometry_from_settings(job["settings"])
