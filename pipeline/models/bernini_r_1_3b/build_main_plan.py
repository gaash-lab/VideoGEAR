#!/usr/bin/env python3
"""Freeze the D196 cohort and Bernini plan; refuse to replace an existing freeze."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from build_plan import build, read_jsonl, write_plan

PROJECT = Path(__file__).resolve().parents[3]
RUN = "tier_a_20261010"


def compile_main(index, batches=range(1, 11), run=RUN, dataset_version="v2026-10-10", exposed=6):
    cohort = [row for row in read_jsonl(index) if row["batch"] in batches]
    assert len(cohort) == 360 and len({row["id"] for row in cohort}) == 360
    cells = Counter((row["task"], row["law"]) for row in cohort)
    assert len(cells) == 36 and set(cells.values()) == {10}, cells
    templates = {job["family"]: job for job in build(PROJECT / "pipeline/configs/smoke_source_reviewed.jsonl")}
    jobs = []
    for row in sorted(cohort, key=lambda r: (r["batch"], r["task"], r["law"], r["id"])):
        assert hashlib.sha256(row["prompt"].encode()).hexdigest() == row["prompt_sha256"], row["id"]
        paths = row.get("paths")
        assert not paths or set(paths) == {"path_a", "path_b"}, row["id"]
        for path, prompt in (("A", paths["path_a"]), ("B", paths["path_b"])) if paths else ((None, row["prompt"]),):
            job = copy.deepcopy(templates[row["task"]])
            job.update(job_id=f"{run}_{row['id']}_{path or 'single'}_seed0000",
                       program_id=row["id"], path=path, seed=0, prompt=prompt,
                       prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                       item_prompt_sha256=row["prompt_sha256"], batch=row["batch"],
                       law=row["law"], dataset_version=dataset_version, run=run)
            def asset(record):
                return {**record, "local": record["file"], "asset_slug": record["slug"]}
            job["source_video"] = asset(row["source_video"]) if row.get("source_video") else None
            job["reference_images"] = [asset(ref) for ref in row["reference_images"]]
            job["reference_order"] = [ref["asset_slug"] for ref in job["reference_images"]]
            task = row["task"]
            assert bool(job["source_video"]) == (task in ("TVE", "RVE", "TAE")), row["id"]
            count = len(job["reference_images"])
            assert (count == 0 if task in ("T2V", "TVE", "TAE") else count >= 2 if task == "MRVG" else count == 1), row["id"]
            jobs.append(job)
    assert len(jobs) == 480 and len({j["job_id"] for j in jobs}) == 480
    assert set(Counter(j["batch"] for j in jobs).values()) == {48}
    assert set(Counter(j["family"] for j in jobs).values()) == {80}
    overlap = sorted(row["id"] for row in cohort if row["id"] in {j["program_id"] for j in templates.values()})
    assert len(overlap) == exposed, overlap
    return cohort, jobs, overlap


def main():
    index = PROJECT / "data/intake/index.jsonl"
    cohort, jobs, overlap = compile_main(index)
    target = PROJECT / "pipeline/configs" / RUN
    target.mkdir()  # an existing freeze requires review, never automatic replacement
    write_plan(cohort, target / "cohort.jsonl")
    write_plan(jobs, target / "bernini.jsonl")
    hashes = {name: hashlib.sha256((target / name).read_bytes()).hexdigest()
              for name in ("cohort.jsonl", "bernini.jsonl")}
    manifest = {"run": RUN, "decision": "D196", "dataset_version": "v2026-10-10",
                "index_sha256": hashlib.sha256(index.read_bytes()).hexdigest(),
                "batches": list(range(1, 11)), "items": 360, "calls": 480, "seed": 0,
                "file_sha256": hashes, "smoke_exposed_programs": overlap,
                "pilot_history": "Batch 1 contains reworked pilot items; cohort is not unseen."}
    (target / "freeze.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
