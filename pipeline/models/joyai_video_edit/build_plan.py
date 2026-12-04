#!/usr/bin/env python3
"""Build and validate the JoyAI-Video-Edit smoke plan (D124 scope, D161 smoke source).

The model runs through the official Diffusers release (checkpoint 0811, bf16) with our own
runner script, because `JoyVideoEditPipeline` has no command-line entry point. The pipeline
is only in a development branch of Diffusers, pinned here by commit.
"""

import argparse
import json
from pathlib import Path

MODEL = "jdopensource/JoyAI-Video-Edit-Diffusers"
REVISION = "2f43eeb974d103aee13133c0999bb9c57dcfef79"
TEXT_ENCODER = {"id": "XiaomiMiMo/MiMo-VL-7B-RL-2508", "revision": "4bfb270765825d2fa059011deb4c96fdd579be6f"}
# Repository feice-huang/diffusers, branch add_joyvideoedit (named by the model card).
CODE_COMMIT = "c81e7fde3e9396eed9973078381b5a9c1ec6af70"

# program -> the inputs the pipeline gets: a source video, and for RVE one reference image.
# TAE uses the editing interface (D183): the same inputs as TVE, both paths of the pair.
SELECTED = {"TVE-LWW-04": "v2v", "RVE-Idempotence-03": "rv2v", "TAE-NonCommutativity-03": "v2v"}
EXPECTED_CALLS = 4
SETTINGS = {
    # 840x480 is the default of the official server; both sides must be multiples of 24.
    "width": 840, "height": 480,
    # The output has the source's frame count (it must be 8n+1) and frame rate (D158, D159).
    "num_frames": 81, "fps": 16,
    # 2 steps is the checkpoint's standard setting; the pipeline has no guidance scale.
    "num_inference_steps": 2, "max_sequence_length": 1024, "precision": "bf16",
    # About 51 GB of weights do not fit a 47 GB slice together, so the components go to the
    # GPU one at a time, as in the official example. A named condition (D123, D126).
    "cpu_offload": "model",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    jobs = []
    for row in read_jsonl(source):
        task = SELECTED.get(row["parent_id"])
        if task is None or row["seed"] != 0:
            continue
        jobs.append({
            "schema_version": 1, "job_id": row["job_id"], "family": row["category"],
            "program_id": row["parent_id"], "path": row["path"], "seed": row["seed"],
            "task_type": task, "prompt": row["prompt"],
            "source_video": row["source_video"],
            "reference_images": row["reference_images"] if task == "rv2v" else [],
            "reference_order": row["reference_order"] if task == "rv2v" else [],
            "mask": None, "prompt_enhancement": False,
            "model": {"id": MODEL, "revision": REVISION, "text_encoder": TEXT_ENCODER},
            "code_commit": CODE_COMMIT, "settings": SETTINGS, "status": "planned_not_run",
        })
    return jobs


def validate(jobs, source=None):
    require(len(jobs) == EXPECTED_CALLS, f"expected {EXPECTED_CALLS} smoke jobs (D124)")
    require({j["family"] for j in jobs} == {"TVE", "RVE", "TAE"}, "wrong families")
    require({j["seed"] for j in jobs} == {0}, "smoke seed must be 0 (D124)")
    canonical = {job["job_id"]: job for job in build(source)} if source else None
    for job in jobs:
        task = job["task_type"]
        require(SELECTED.get(job["program_id"]) == task, f"task mismatch: {job['job_id']}")
        require(job["model"] == {"id": MODEL, "revision": REVISION, "text_encoder": TEXT_ENCODER}, "model mismatch")
        require(job["code_commit"] == CODE_COMMIT and job["settings"] == SETTINGS, "runtime mismatch")
        require(job["mask"] is None and not job["prompt_enhancement"], "forbidden input")
        require(job["source_video"] is not None, f"an edit needs a source video: {job['job_id']}")
        require(len(job["reference_images"]) == (1 if task == "rv2v" else 0),
                "RVE takes one reference image (D156); TVE takes none")
        require([r["asset_slug"] for r in job["reference_images"]] == job["reference_order"],
                f"reference order mismatch: {job['job_id']}")
        settings = job["settings"]
        require((settings["num_frames"] - 1) % 8 == 0, "the frame count must be 8n+1")
        require(settings["width"] % 24 == 0 and settings["height"] % 24 == 0, "sizes must be multiples of 24")
        if canonical:
            require(job == canonical.get(job["job_id"]), "record differs from canonical source")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build")
    build_p.add_argument("--source", required=True)
    build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate")
    check_p.add_argument("--plan", required=True)
    check_p.add_argument("--source")
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source)
        validate(jobs)
        Path(args.output).write_text("".join(json.dumps(job, sort_keys=True) + "\n" for job in jobs),
                                     encoding="utf-8", newline="\n")
    else:
        validate(read_jsonl(args.plan), args.source)


if __name__ == "__main__":
    main()
