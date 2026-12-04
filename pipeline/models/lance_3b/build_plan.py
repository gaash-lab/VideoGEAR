#!/usr/bin/env python3
"""Build and validate the Lance-3B VideoGEAR smoke plan."""

import argparse
import hashlib
import json
from pathlib import Path

MODEL = "bytedance-research/Lance"
REVISION = "7395315758865e6f56ab87ad06a88c7ac172f056"
CODE_COMMIT = "4baeee086648996f6ab12e673cbe461b0b149997"
SELECTED = {
    "T2V-Inverse-04": "t2v",
    "TVE-LWW-04": "video_edit",
    "TAE-NonCommutativity-03": "video_edit",
}
SETTINGS = {
    "resolution": "video_480p", "width": 848, "height": 480,
    # 61 frames: 5 s at 12 fps, the length of an edit of a D158 window (D183).
    "num_frames": 61, "fps": 12, "num_inference_steps": 30,
    "timestep_shift": 3.5, "cfg_text_scale": 4.0, "use_kv_cache": True,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    jobs = []
    for row in read_jsonl(source):
        if row["parent_id"] not in SELECTED or row["seed"] != 0:
            continue
        jobs.append({
            "schema_version": 1, "job_id": row["job_id"], "family": row["category"],
            "program_id": row["parent_id"], "path": row["path"], "seed": row["seed"],
            "task_type": SELECTED[row["parent_id"]], "prompt": row["prompt"],
            "source_video": row["source_video"], "reference_images": [],
            "reference_order": [], "mask": None, "prompt_enhancement": False,
            "model": {"id": MODEL, "revision": REVISION}, "code_commit": CODE_COMMIT,
            "settings": SETTINGS, "status": "planned_not_run",
        })
    return jobs


def validate(jobs, input_root=None):
    require(len(jobs) == 4, "expected four smoke jobs (D124)")
    require(len({job["job_id"] for job in jobs}) == len(jobs), "duplicate job_id")
    require({job["family"] for job in jobs} == {"T2V", "TVE", "TAE"}, "wrong families")
    for family in ("T2V", "TVE", "TAE"):
        require({j["seed"] for j in jobs if j["family"] == family} == {0}, f"wrong {family} seeds")
    for job in jobs:
        require(job["model"] == {"id": MODEL, "revision": REVISION}, "model mismatch")
        require(job["code_commit"] == CODE_COMMIT and job["settings"] == SETTINGS, "runtime mismatch")
        require(not job["reference_images"] and not job["reference_order"] and job["mask"] is None, "unsupported input")
        require(not job["prompt_enhancement"], "prompt enhancement must be disabled")
        require((job["task_type"] == "t2v") == (job["family"] == "T2V"), "wrong task mapping")
        require((job["source_video"] is None) == (job["family"] == "T2V"), "wrong source semantics")
    if input_root:
        root = Path(input_root).resolve()
        for job in jobs:
            if not job["source_video"]:
                continue
            local = Path(job["source_video"]["local"])
            require(not local.is_absolute(), f"absolute input path: {local}")
            path = (root / local).resolve()
            require(path.is_relative_to(root) and path.is_file(), f"invalid input: {path}")
            require(hashlib.sha256(path.read_bytes()).hexdigest() == job["source_video"]["sha256"], f"hash mismatch: {path}")


def case(job, input_root):
    # The key must be a number: the official reader calls int() on it and saves the output
    # as <number, six digits>.mp4. The official examples use "000000.mp4" and "0001". With
    # the job name as the key every call failed (Modal, 2026-10-07).
    if job["task_type"] == "t2v":
        return {"000000.mp4": job["prompt"]}
    return {"000000": {
        "interleave_array": [job["prompt"], str(Path(input_root) / job["source_video"]["local"])],
        "element_dtype_array": ["text", "video"], "istarget_in_interleave": [0, 0],
    }}


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build"); build_p.add_argument("--source", required=True); build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate"); check_p.add_argument("--plan", required=True); check_p.add_argument("--input-root")
    case_p = sub.add_parser("case"); case_p.add_argument("--plan", required=True); case_p.add_argument("--job-id", required=True); case_p.add_argument("--input-root", required=True); case_p.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source); validate(jobs)
        Path(args.output).write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs), encoding="utf-8")
    elif args.command == "validate":
        validate(read_jsonl(args.plan), args.input_root)
    else:
        jobs = [j for j in read_jsonl(args.plan) if j["job_id"] == args.job_id]
        require(len(jobs) == 1, f"expected one job: {args.job_id}")
        Path(args.output).write_text(json.dumps(case(jobs[0], args.input_root), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

