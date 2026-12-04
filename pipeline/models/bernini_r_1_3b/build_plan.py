#!/usr/bin/env python3
"""Build and validate the Bernini-R-1.3B VideoGEAR smoke plan."""

import argparse
import hashlib
import json
from pathlib import Path

MODEL = "ByteDance/Bernini-R-1.3B-Diffusers"
REVISION = "ff4c5d4d2d31365c2ffeb30e9753065ee18f58ce"
CODE_COMMIT = "e6c2cf11843470b08491745947abcba9c3c6b079"
SELECTED = {
    "T2V-Inverse-04": ("t2v", "t2v_apg"),
    "SRVG-Identity-03": ("r2v", "r2v_apg"),
    "MRVG-Commutativity-03": ("r2v", "r2v_apg"),
    "TVE-LWW-04": ("v2v", "v2v_apg"),
    "RVE-Idempotence-03": ("rv2v", "rv2v"),
    "TAE-NonCommutativity-03": ("mv2v", "v2v_apg"),
}
# D124: seed 0 only, one program for each supported family, both paths for paired
# programs, no repeat call. D125: TVE and RVE use non-identity programs. No mask (D157).
SMOKE_SEEDS = (0,)
EXPECTED_CALLS = 8


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    jobs = []
    for row in read_jsonl(source):
        if row["parent_id"] not in SELECTED or row["seed"] not in SMOKE_SEEDS:
            continue
        task_type, guidance = SELECTED[row["parent_id"]]
        job = {
            "schema_version": 1,
            "job_id": row["job_id"],
            "family": row["category"],
            "program_id": row["parent_id"],
            "path": row["path"],
            "seed": row["seed"],
            "task_type": task_type,
            "guidance_mode": guidance,
            "prompt": row["prompt"],
            "source_video": row["source_video"],
            "reference_images": row["reference_images"],
            "reference_order": row["reference_order"],
            "mask": None,
            "prompt_enhancement": False,
            "model": {"id": MODEL, "revision": REVISION},
            "code_commit": CODE_COMMIT,
            "settings": {"width": 848, "height": 480, "num_frames": 81, "fps": 16,
                         "num_inference_steps": 40, "flow_shift": 5.0, "scheduler": "UniPC"},
            "status": "planned_not_run",
        }
        jobs.append(job)
    return jobs


def validate(jobs, input_root=None):
    assert len(jobs) == EXPECTED_CALLS
    assert {j["family"] for j in jobs} == set("T2V SRVG MRVG TVE RVE TAE".split())
    assert {j["seed"] for j in jobs} == set(SMOKE_SEEDS)
    assert all(j["mask"] is None and not j["prompt_enhancement"] for j in jobs)
    for family in ("MRVG", "TAE"):
        pair = [j for j in jobs if j["family"] == family]
        assert {j["path"] for j in pair} == {"A", "B"}, family
        for key in ("source_video", "reference_images", "reference_order", "settings", "seed"):
            assert pair[0][key] == pair[1][key], (family, key)
    assert sum(j["family"] in ("T2V", "SRVG", "TVE", "RVE") for j in jobs) == 4
    if input_root:
        root = Path(input_root)
        for job in jobs:
            assets = ([job["source_video"]] if job["source_video"] else []) + job["reference_images"]
            for asset in assets:
                path = root / asset["local"]
                assert path.is_file(), path
                assert hashlib.sha256(path.read_bytes()).hexdigest() == asset["sha256"], path


def write_plan(jobs, path):
    Path(path).write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs), encoding="utf-8")


def write_case(job, input_root, output):
    root = Path(input_root)
    case = {"task_type": job["task_type"], "guidance_mode": job["guidance_mode"],
            "prompt": job["prompt"], "output": str(Path(output))}
    if job["source_video"]:
        case["video"] = str(root / job["source_video"]["local"])
    refs = [str(root / ref["local"]) for ref in job["reference_images"]]
    # Always the list key, as in the official r2v and rv2v cases. The single "image" key makes
    # the pipeline take the output size from that image and ignore --width and --height.
    if refs:
        case["images"] = refs
    return case


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build")
    build_p.add_argument("--source", required=True)
    build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate")
    check_p.add_argument("--plan", required=True)
    check_p.add_argument("--input-root")
    case_p = sub.add_parser("case")
    case_p.add_argument("--plan", required=True)
    case_p.add_argument("--job-id", required=True)
    case_p.add_argument("--input-root", required=True)
    case_p.add_argument("--output", required=True)
    case_p.add_argument("--case-output", required=True)
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source); validate(jobs); write_plan(jobs, args.output)
    elif args.command == "validate":
        validate(read_jsonl(args.plan), args.input_root)
    else:
        jobs = [j for j in read_jsonl(args.plan) if j["job_id"] == args.job_id]
        assert len(jobs) == 1, args.job_id
        Path(args.case_output).write_text(json.dumps(write_case(jobs[0], args.input_root, args.output), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
