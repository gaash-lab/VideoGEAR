#!/usr/bin/env python3
"""Build and validate the Phantom-Wan-1.3B VideoGEAR smoke plan."""

import argparse
import hashlib
import json
from pathlib import Path

MODEL = "bytedance-research/Phantom"
REVISION = "926cb19b8273d3841edcf905ca4ddb57f8e43207"
CODE_COMMIT = "1dcb57501ea44a6562922bcf5469e09cf73f329d"
SELECTED = {"SRVG-Identity-03", "MRVG-Commutativity-03"}
SETTINGS = {"size": "832*480", "num_frames": 81, "fps": 16, "sample_steps": 50,
            "sample_shift": 5.0, "sample_solver": "unipc", "guide_scale_image": 5.0,
            "guide_scale_text": 7.5, "offload_model": False}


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
            "task": "s2v-1.3B", "prompt": row["prompt"], "source_video": None,
            "reference_images": row["reference_images"], "reference_order": row["reference_order"],
            "mask": None, "prompt_enhancement": False,
            "model": {"id": MODEL, "revision": REVISION, "file": "Phantom-Wan-1.3B.pth"},
            "code_commit": CODE_COMMIT,
            "settings": SETTINGS,
            "status": "planned_not_run",
        })
    return jobs


def validate(jobs, input_root=None, require_reviewed=False):
    require(len(jobs) == 3, "expected three smoke jobs (D124: SRVG plus the MRVG pair)")
    require(len({j["job_id"] for j in jobs}) == len(jobs), "duplicate job_id")
    require({j["family"] for j in jobs} == {"SRVG", "MRVG"}, "families must be exactly SRVG and MRVG")
    require({j["seed"] for j in jobs} == {0}, "smoke seed must be 0 (D124)")
    require(all(j["model"] == {"id": MODEL, "revision": REVISION, "file": "Phantom-Wan-1.3B.pth"} for j in jobs), "model mismatch")
    require(all(j["code_commit"] == CODE_COMMIT and j["task"] == "s2v-1.3B" for j in jobs), "runtime identity mismatch")
    require(all(j["settings"] == SETTINGS for j in jobs), "settings mismatch")
    require(all(j["source_video"] is None and j["mask"] is None and not j["prompt_enhancement"] for j in jobs), "forbidden input")
    for job in jobs:
        expected_count = 1 if job["family"] == "SRVG" else 3
        require(len(job["reference_images"]) == expected_count, f"wrong reference count: {job['job_id']}")
        require([x["asset_slug"] for x in job["reference_images"]] == job["reference_order"], f"reference order mismatch: {job['job_id']}")
        require(all("," not in x["local"] for x in job["reference_images"]), f"comma in reference path: {job['job_id']}")
    pair = [j for j in jobs if j["family"] == "MRVG"]
    require({j["path"] for j in pair} == {"A", "B"}, "missing MRVG pair")
    for key in ("source_video", "reference_images", "reference_order", "settings", "seed"):
        require(pair[0][key] == pair[1][key], f"MRVG pair mismatch: {key}")
    require(pair[0]["prompt"] != pair[1]["prompt"], "MRVG path prompts must differ")
    require(not any(j.get("repeat_of") for j in jobs), "D124: no repeat call in the smoke")
    if input_root:
        root = Path(input_root).resolve()
        for job in jobs:
            for asset in job["reference_images"]:
                local = Path(asset["local"])
                require(not local.is_absolute(), f"absolute input path: {local}")
                path = (root / local).resolve()
                require(path.is_relative_to(root), f"input path escapes root: {local}")
                require(path.is_file(), f"missing input: {path}")
                require(hashlib.sha256(path.read_bytes()).hexdigest() == asset["sha256"], f"input hash mismatch: {path}")
                meta_path = (root / asset["metadata"]).resolve()
                require(meta_path.is_relative_to(root) and meta_path.is_file(), f"invalid metadata path: {meta_path}")
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                require(meta["sample_id"] == job["program_id"], f"metadata sample mismatch: {meta_path}")
                require(meta["asset_slug"] == asset["asset_slug"], f"metadata asset mismatch: {meta_path}")
                require(meta["output"]["sha256"] == asset["sha256"], f"metadata hash mismatch: {meta_path}")
                if require_reviewed:
                    require(meta["face_review"]["manual_contact_sheet_review"].startswith("accepted_"), f"reference not accepted: {meta_path}")


def write_plan(jobs, path):
    Path(path).write_text("".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build"); build_p.add_argument("--source", required=True); build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate"); check_p.add_argument("--plan", required=True); check_p.add_argument("--input-root"); check_p.add_argument("--require-reviewed", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        jobs = build(args.source); validate(jobs); write_plan(jobs, args.output)
    else:
        validate(read_jsonl(args.plan), args.input_root, args.require_reviewed)


if __name__ == "__main__":
    main()
