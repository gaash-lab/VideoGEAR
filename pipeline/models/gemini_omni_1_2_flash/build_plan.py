#!/usr/bin/env python3
"""Freeze the plan of Gemini Omni 1.2 Flash on the closed-model subset (S10 list, 480 paths).

Prompts and inputs come from the current index (data/intake/index.jsonl, the final prompt of every
path and its media with hashes), exactly as the open models received them: on 2026-11-07 the index
prompts, prompt hashes, reference order and source videos matched all 978 current rows of the
Bernini Tier B/C and D286 plans with no difference. Every input file is hashed on disk here.
Runs choose rows by `rank` (S2 = rank <= 2, S5 = rank <= 5, S10 = all).

    python -I pipeline/models/gemini_omni_1_2_flash/build_plan.py
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = "closed_20261107"
OUT = ROOT / "pipeline/configs" / RUN / "gemini.jsonl"
DRAW = ROOT / "pipeline/configs/closed_subset/subset_draw_20261107.json"
TASK = {"T2V": "text_to_video", "SRVG": "reference_to_video", "MRVG": "reference_to_video",
        "TVE": "edit", "RVE": "edit", "TAE": "edit"}
SETTINGS = {"model": "gemini-omni-1.2-flash", "resolution": "720p", "aspect_ratio": "16:9",
            "duration": "5s", "seed": 0, "delivery": "inline"}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def media(rec):
    """Index media record -> plan record; the file must exist and match its hash."""
    path = ROOT / rec["file"]
    assert path.is_file(), rec["file"]
    assert sha256(path) == rec["sha256"], f"hash differs on disk: {rec['file']}"
    return {**rec, "local": rec["file"]}


def build():
    index = {}
    for line in (ROOT / "data/intake/index.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            index[r["id"]] = r
    draw = json.loads(DRAW.read_text(encoding="utf-8"))
    plan = []
    for cell, items in draw["cells"].items():
        for it in items:
            item = index[it["id"]]
            assert item["prompt_sha256"] == it["prompt_sha256"], f"{it['id']}: index changed after the draw"
            assert hashlib.sha256(item["prompt"].encode()).hexdigest() == item["prompt_sha256"], it["id"]
            paths = [("A", item["paths"]["path_a"]), ("B", item["paths"]["path_b"])] if item["paths"] \
                else [(None, item["prompt"])]
            refs = [media(r) for r in item.get("reference_images") or []]
            src = media(item["source_video"]) if item.get("source_video") else None
            for path, prompt in paths:
                plan.append({
                    "run": RUN, "job_id": f"{RUN}_{item['id']}_{path or 'single'}_seed0000",
                    "rank": it["rank"], "cell": cell, "program_id": item["id"], "batch": item["batch"],
                    "family": item["task"], "law": item["law"], "path": path,
                    "prompt": prompt, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                    "item_prompt_sha256": item["prompt_sha256"], "dataset_version": item["dataset_version"],
                    "reference_images": refs, "reference_order": [r["slug"] for r in refs],
                    "source_video": src, "mask": None, "seed": 0, "prompt_enhancement": False,
                    "task_mode": TASK[item["task"]], "settings": SETTINGS,
                    "model": {"id": SETTINGS["model"], "route": "Gemini API (AI Studio), Interactions API"},
                })
    return plan


def pilot(plan):
    """12 calls: both paths of the rank-1 Commutativity item of every task."""
    return [j["job_id"] for j in plan if j["rank"] == 1 and j["law"] == "Commutativity"]


if __name__ == "__main__":
    plan = build()
    assert len(plan) == 480 and len({j["job_id"] for j in plan}) == 480
    assert sum(j["rank"] <= 2 for j in plan) == 96 and sum(j["rank"] <= 5 for j in plan) == 240
    assert all(j["source_video"] for j in plan if j["family"] in ("TVE", "RVE", "TAE"))
    assert all(len(j["reference_images"]) == 1 for j in plan if j["family"] in ("SRVG", "RVE"))
    assert all(len(j["reference_images"]) <= 6 for j in plan)       # Omni 1.2 limit
    assert not any(j["reference_images"] for j in plan if j["family"] in ("T2V", "TVE", "TAE"))
    p = pilot(plan)
    assert len(p) == 12 and {j["family"] for j in plan if j["job_id"] in p} == set(TASK)
    text = "".join(json.dumps(j, ensure_ascii=False, sort_keys=True) + "\n" for j in plan)
    if OUT.exists() and OUT.read_text(encoding="utf-8") != text:
        sys.exit(f"{OUT} exists and differs: frozen, not overwritten")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")   # LF on every host
    (OUT.parent / "pilot_job_ids.txt").write_text("\n".join(p) + "\n", encoding="utf-8", newline="\n")
    print(OUT, len(plan), "rows; sha256", hashlib.sha256(text.encode()).hexdigest())
