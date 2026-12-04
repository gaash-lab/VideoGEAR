#!/usr/bin/env python3
"""Build and validate the Cosmos3-Edge VideoGEAR smoke plan."""

import argparse
import json
from pathlib import Path

MODEL = "nvidia/Cosmos3-Edge"
REVISION = "a9d944e2c6a1bf9f48b92ad16348e70c5f1836ba"
CODE_COMMIT = "9f008aeaaa1ee7dcb623a0319799c4aba72e8058"
SETTINGS = {
    "model_mode": "text2video", "resolution": "480", "aspect_ratio": "16,9", "num_frames": 121,
    "fps": 24, "num_steps": 20, "guidance": 6.0,
    "shift": 12.0, "precision": "bf16",
    # The CLI default is on: text and video safety models and a face blur on the output, from
    # a gated repository. Off for the benchmark, as a recorded condition (D172).
    "guardrails": False,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    return [{
        "schema_version": 1, "job_id": row["job_id"], "family": "T2V",
        "program_id": row["parent_id"], "path": row["path"], "seed": row["seed"],
        "prompt": row["prompt"], "source_video": None, "reference_images": [],
        "reference_order": [], "mask": None, "prompt_enhancement": False,
        "model": {"id": MODEL, "revision": REVISION}, "code_commit": CODE_COMMIT,
        "settings": SETTINGS, "status": "planned_not_run",
    } for row in read_jsonl(source)
      if row["parent_id"] == "T2V-Inverse-04" and row["seed"] == 0]


def validate(jobs, source=None):
    require(len(jobs) == 1, "expected one T2V smoke job (D124)")
    require(len({job["job_id"] for job in jobs}) == len(jobs), "duplicate job_id")
    require({job["seed"] for job in jobs} == {0}, "smoke seed must be 0 (D124)")
    canonical = {job["job_id"]: job for job in build(source)} if source else None
    for job in jobs:
        require(job["schema_version"] == 1 and job["status"] == "planned_not_run", "schema or status mismatch")
        require(job["path"] is None, "single-path T2V smoke must have null path")
        require(job["family"] == "T2V" and job["program_id"] == "T2V-Inverse-04", "unsupported family")
        require(job["model"] == {"id": MODEL, "revision": REVISION}, "model mismatch")
        require(job["code_commit"] == CODE_COMMIT and job["settings"] == SETTINGS, "runtime mismatch")
        require(job["source_video"] is None and not job["reference_images"] and not job["reference_order"] and job["mask"] is None, "unsupported input")
        require(not job["prompt_enhancement"], "prompt enhancement must be disabled")
        if canonical:
            require(job == canonical.get(job["job_id"]), "record differs from canonical source")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build"); build_p.add_argument("--source", required=True); build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate"); check_p.add_argument("--plan", required=True); check_p.add_argument("--source")
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source); validate(jobs)
        Path(args.output).write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs), encoding="utf-8")
    else:
        validate(read_jsonl(args.plan), args.source)


if __name__ == "__main__":
    main()


