#!/usr/bin/env python3
"""Build and validate the LTX-2.5 base VideoGEAR smoke plan."""

import argparse
import json
import os
import hashlib
import re
from pathlib import Path

MODEL = "Lightricks/LTX-2.5-Diffusers"
REVISION = "426936f8b22dc28e4def61e515478b0b7e4a53cc"
DIFFUSERS_COMMIT = "09e4f5e4950c4eb156c8b9e5486176c431d53be5"
DIFFUSERS_VERSION = "0.41.0.dev0"
# The quick start of the model card (revision above) for the distilled transformer: 960x544,
# the distilled sigma schedule, guidance 1.0, and STG and modality guidance off. The pipeline
# defaults at the pinned commit are the values of the full model (stg_scale 1.0,
# modality_scale 3.0), so every one of these is passed by name. Until 2026-10-07 the record
# had 768x512 and did not pass the four STG and modality values (D182).
SETTINGS = {
    "precision": "bf16",
    "width": 960,
    "height": 544,
    "num_frames": 121,
    "fps": 24,
    "sigmas": "DISTILLED_SIGMA_VALUES",
    "guidance_scale": 1.0,
    "audio_guidance_scale": 1.0,
    "stg_scale": 0.0,
    "audio_stg_scale": 0.0,
    "modality_scale": 1.0,
    "audio_modality_scale": 1.0,
    "negative_prompt": "DEFAULT_NEGATIVE_PROMPT",
    "cpu_offload": "sequential",
    "vae_tiling": True,
    "audio": True,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def execution_gate():
    """Check owner approval and the frozen file manifest before execution."""
    require(os.environ.get("LTX_2_5_EXECUTION_APPROVED") == "YES", "HOLD: owner approval is required")
    require(os.environ.get("LTX_2_5_GATED_ACCESS_VERIFIED") == "YES", "HOLD: gated access is required")
    verify_weights()


def verify_weights(base=None):
    manifest = json.loads((Path(__file__).resolve().parent / "weights.json").read_text())
    require(manifest["status"] == "verified", "HOLD: unverified file manifest")
    require(manifest["model"] == MODEL and manifest["revision"] == REVISION, "model pin mismatch")
    files = {**manifest["required_large_files"], **manifest["required_metadata"]}
    require(bool(files), "empty file manifest")
    for name, expected in files.items():
        require(not Path(name).is_absolute() and ".." not in Path(name).parts, "unsafe file path")
        require(re.fullmatch(r"[0-9a-f]{64}", expected.get("sha256") or ""), "invalid SHA-256")
        require(type(expected["bytes"]) is int and expected["bytes"] > 0, "invalid file size")
        if base is not None:
            root = Path(base).resolve(); path = (root / name).resolve()
            require(path.is_relative_to(root) and path.is_file(), "missing or unsafe model file")
            require(path.stat().st_size == expected["bytes"], "file size mismatch: " + name)
            with path.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], "file hash mismatch: " + name)
    require(sum(f["bytes"] for f in files.values()) == manifest["selected_total_bytes"], "file total mismatch")


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def build(source):
    return [{
        "schema_version": 1,
        "job_id": row["job_id"],
        "family": "T2V",
        "program_id": row["parent_id"],
        "path": row["path"],
        "seed": row["seed"],
        "prompt": row["prompt"],
        "source_video": None,
        "reference_images": [],
        "reference_order": [],
        "mask": None,
        "prompt_enhancement": False,
        "model": {"id": MODEL, "revision": REVISION},
        "runtime": {"package": "diffusers", "version": DIFFUSERS_VERSION, "commit": DIFFUSERS_COMMIT},
        "settings": SETTINGS,
        "status": "planned_not_run",
    } for row in read_jsonl(source)
      if row["parent_id"] == "T2V-Inverse-04" and row["seed"] == 0]


def validate(jobs, source=None):
    require(len(jobs) == 1, "expected one T2V smoke job (D124)")
    require(len({job["job_id"] for job in jobs}) == len(jobs), "duplicate job_id")
    require({job["seed"] for job in jobs} == {0}, "smoke seed must be 0 (D124)")
    canonical = {job["job_id"]: job for job in build(source)} if source else None
    for job in jobs:
        require(job["schema_version"] == 1 and job["status"] == "planned_not_run", "schema or status mismatch")
        require(job["family"] == "T2V" and job["program_id"] == "T2V-Inverse-04", "unsupported family")
        require(job["path"] is None, "single-path smoke must have null path")
        require(job["model"] == {"id": MODEL, "revision": REVISION}, "model mismatch")
        require(job["runtime"] == {"package": "diffusers", "version": DIFFUSERS_VERSION, "commit": DIFFUSERS_COMMIT}, "runtime mismatch")
        require(job["settings"] == SETTINGS, "settings mismatch")
        require(job["source_video"] is None and not job["reference_images"] and not job["reference_order"] and job["mask"] is None, "unsupported input")
        require(not job["prompt_enhancement"], "prompt enhancement must be disabled")
        if canonical:
            require(job == canonical.get(job["job_id"]), "record differs from canonical source")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("execution-gate")
    weights_p = sub.add_parser("verify-weights"); weights_p.add_argument("--base")
    build_p = sub.add_parser("build"); build_p.add_argument("--source", required=True); build_p.add_argument("--output", required=True)
    check_p = sub.add_parser("validate"); check_p.add_argument("--plan", required=True); check_p.add_argument("--source")
    args = parser.parse_args()
    if args.command == "execution-gate":
        execution_gate()
    elif args.command == "verify-weights":
        verify_weights(args.base)
    elif args.command == "build":
        jobs = build(args.source); validate(jobs)
        Path(args.output).write_text("".join(json.dumps(job, sort_keys=True) + "\n" for job in jobs), encoding="utf-8")
    else:
        validate(read_jsonl(args.plan), args.source)


if __name__ == "__main__":
    main()



