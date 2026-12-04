#!/usr/bin/env python3
"""Build and validate the Wan2.1-VACE-1.3B smoke plan (D124 scope).

VACE takes one interface for every family: a prompt, optional reference images, and an
optional source video. The family is decided by which inputs the program supplies, not by
a different checkpoint. No mask is passed (D157).
"""

import argparse
import hashlib
import json
from pathlib import Path

MODEL = "Wan-AI/Wan2.1-VACE-1.3B"
REVISION = "574e6a744642ce3bee319afc31496b88bde8aac4"
LICENSE = "apache-2.0"
# Official Wan2.1 code, repository Wan-Video/Wan2.1. Pinned on 2026-09-20 from the GitHub
# API: this was the head of the default branch, dated 2026-03-05.
CODE_COMMIT = "9737cba9c1c3c4d04b33fcad41c111989865d315"
MODEL_DIR = Path(__file__).resolve().parent

# D124: one program for each family, seed 0, both paths for the paired programs.
SELECTED = {
    "T2V-Inverse-04": "T2V",
    "SRVG-Identity-03": "SRVG",
    "MRVG-Commutativity-03": "MRVG",
    "TVE-LWW-04": "TVE",
    "RVE-Idempotence-03": "RVE",
    "TAE-NonCommutativity-03": "TAE",
}
SMOKE_SEEDS = (0,)
EXPECTED_CALLS = 8
# 50 steps is the official default of generate.py for vace-1.3B. The 30 of the 14B pilot
# (D84) is not used (D172).
# Shift 16 is what generate.py sets for every `vace` task when the flag is absent (5.0 is its
# value for T2V at 720p). The smoke of 2026-10-07 ran at 5.0 by mistake (D180).
SETTINGS = {"width": 832, "height": 480, "num_frames": 81, "fps": 16,
            "sample_steps": 50, "sample_shift": 16.0, "sample_solver": "unipc",
            # Offload on is what generate.py does for one GPU. The text encoder leaves the card
            # after the prompt is encoded, and the transformer after the last step: once for
            # each call, never inside a step. Without it the model does not fit 24 GB (D174).
            "guide_scale": 5.0, "offload_model": True, "t5_cpu": False}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    jobs = []
    for row in read_jsonl(source):
        family = SELECTED.get(row["parent_id"])
        if family is None or row["seed"] not in SMOKE_SEEDS:
            continue
        jobs.append({
            "schema_version": 1, "job_id": row["job_id"], "family": family,
            "program_id": row["parent_id"], "path": row["path"], "seed": row["seed"],
            "prompt": row["prompt"], "source_video": row["source_video"],
            "reference_images": row["reference_images"], "reference_order": row["reference_order"],
            "mask": None, "prompt_enhancement": False,
            "model": {"id": MODEL, "revision": REVISION, "license": LICENSE},
            "code_commit": CODE_COMMIT, "settings": SETTINGS, "status": "planned_not_run",
        })
    jobs.sort(key=lambda j: (j["family"], str(j["path"])))
    return jobs


def validate(jobs, input_root=None):
    require(len(jobs) == EXPECTED_CALLS, f"expected {EXPECTED_CALLS} smoke jobs (D124)")
    require(len({j["job_id"] for j in jobs}) == len(jobs), "duplicate job_id")
    require({j["family"] for j in jobs} == set(SELECTED.values()), "all six families are required")
    require({j["seed"] for j in jobs} == set(SMOKE_SEEDS), "smoke seed must be 0 (D124)")
    require(all(not j["prompt_enhancement"] for j in jobs), "prompt extension is forbidden")
    require(all(j["settings"]["offload_model"] is True and j["settings"]["t5_cpu"] is False for j in jobs),
            "D174: offload on (the official single-GPU behaviour), text encoder on the GPU")
    for family in ("MRVG", "TAE"):
        pair = [j for j in jobs if j["family"] == family]
        require({j["path"] for j in pair} == {"A", "B"}, f"{family} needs Path A and Path B")
        for key in ("source_video", "reference_images", "reference_order", "settings", "seed", "mask"):
            require(pair[0][key] == pair[1][key], f"{family} pair mismatch: {key}")
        require(pair[0]["prompt"] != pair[1]["prompt"], f"{family} path prompts must differ")
    for job in jobs:
        if job["family"] in ("T2V",):
            require(not job["reference_images"] and job["source_video"] is None, "T2V takes the prompt alone")
        if job["family"] in ("TVE", "RVE", "TAE"):
            require(job["source_video"] is not None, f"{job['family']} needs a source video")
        require(job["mask"] is None, "D157: no mask in any call")
        if job["family"] in ("SRVG", "MRVG", "RVE"):
            require(job["reference_images"], f"{job['family']} needs reference images")
        require([r["asset_slug"] for r in job["reference_images"]] == job["reference_order"],
                f"reference order mismatch: {job['job_id']}")
    if input_root:
        root = Path(input_root).resolve()
        for job in jobs:
            assets = list(job["reference_images"])
            if job["source_video"]:
                assets.append(job["source_video"])
            for asset in assets:
                path = (root / asset["local"]).resolve()
                require(path.is_relative_to(root) and path.is_file(), f"missing input: {path}")
                require(hashlib.sha256(path.read_bytes()).hexdigest() == asset["sha256"], f"hash mismatch: {path}")


def execution_gate():
    require(CODE_COMMIT is not None, "HOLD: pin the official Wan2.1 code commit before setup")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("build"); p.add_argument("--source", required=True); p.add_argument("--output", required=True)
    p = sub.add_parser("validate"); p.add_argument("--plan", required=True); p.add_argument("--input-root")
    sub.add_parser("execution-gate")
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source)
        validate(jobs)
        Path(args.output).write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs), encoding="utf-8")
    elif args.command == "validate":
        validate(read_jsonl(args.plan), args.input_root)
    else:
        execution_gate()


if __name__ == "__main__":
    main()
