#!/usr/bin/env python3
"""Build and validate the SANA-Streaming (bidirectional short model) smoke plan."""

import argparse
import hashlib
import json
from pathlib import Path

MODEL = "Efficient-Large-Model/SANA-Streaming_bidirectional"
REVISION = "62ca550e9bd8f63ee6cc32ed3c9a5489276179dd"
CODE_COMMIT = "f9178744c096dcf2a2ea773da183e341bcbeb044"
# Instruction editing only: TVE, and TAE through the same interface (D183, D188).
SELECTED = {"TVE-LWW-04", "TAE-NonCommutativity-03"}
# Every value is the official default of `--mode bidirectional_short` in the pinned
# inference_sana_streaming.py and its config; the adapter passes each one, so the record
# is what ran. flow_shift is `inference_flow_shift` of the config. motion_score 10 is set
# by the code at run time for this mode and appends " motion score: 10." to the prompt.
SETTINGS = {
    "mode": "bidirectional_short",
    "config": "configs/sana_streaming/sana_streaming_bidirectional_2b_720p.yaml",
    "width": 1280, "height": 704, "num_frames": 81, "fps": 16,
    "step": 50, "cfg_scale": 6.0, "flow_shift": 8.0, "motion_score": 10,
    "negative_prompt": "official default (DEFAULT_NEGATIVE_PROMPT of the script)",
    "precision": "bf16",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    return [{
        "schema_version": 1, "job_id": row["job_id"], "family": row["category"],
        "program_id": row["parent_id"], "path": row["path"], "seed": row["seed"],
        "prompt": row["prompt"], "source_video": row["source_video"], "reference_images": [],
        "reference_order": [], "mask": None, "prompt_enhancement": False,
        "model": {"id": MODEL, "revision": REVISION}, "code_commit": CODE_COMMIT,
        "settings": SETTINGS, "status": "planned_not_run",
    } for row in read_jsonl(source) if row["parent_id"] in SELECTED and row["seed"] == 0]


def validate(jobs, input_root=None):
    require(len(jobs) == 3, "expected three smoke jobs: TVE single, TAE path A and path B (D124)")
    require(len({job["job_id"] for job in jobs}) == len(jobs), "duplicate job_id")
    require({job["family"] for job in jobs} == {"TVE", "TAE"}, "wrong families")
    require(sorted(j["path"] for j in jobs if j["family"] == "TAE") == ["A", "B"], "TAE needs both paths")
    for job in jobs:
        require(job["seed"] == 0, "smoke seed must be 0 (D124)")
        require(job["model"] == {"id": MODEL, "revision": REVISION}, "model mismatch")
        require(job["code_commit"] == CODE_COMMIT and job["settings"] == SETTINGS, "runtime mismatch")
        require(job["source_video"] and not job["reference_images"] and not job["reference_order"]
                and job["mask"] is None, "the interface takes one source video and text only")
        require(not job["prompt_enhancement"], "prompt enhancement must be disabled")
    if input_root:
        root = Path(input_root).resolve()
        for job in jobs:
            local = Path(job["source_video"]["local"])
            require(not local.is_absolute(), f"absolute input path: {local}")
            path = (root / local).resolve()
            require(path.is_relative_to(root) and path.is_file(), f"invalid input: {path}")
            require(hashlib.sha256(path.read_bytes()).hexdigest() == job["source_video"]["sha256"], f"hash mismatch: {path}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build"); build_p.add_argument("--source", required=True); build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate"); check_p.add_argument("--plan", required=True); check_p.add_argument("--input-root")
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source); validate(jobs)
        Path(args.output).write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs), encoding="utf-8")
    else:
        validate(read_jsonl(args.plan), args.input_root)


if __name__ == "__main__":
    main()
