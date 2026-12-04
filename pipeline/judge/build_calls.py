#!/usr/bin/env python3
"""Call plan for the judge host: one entry per video, with every input file and its hash.

    python pipeline/judge/build_calls.py <plan name> <records batch> [--items A,B] [--models m1,m2] [--tier B]
    python pipeline/judge/build_calls.py <plan name> <records batch> --controls

Writes pipeline/configs/judge_v2/calls/<plan name>.json. Items default to every item of the
records batch; models default to the 8 evaluated models. A model joins an item only when it
has the item's outputs (partial task coverage is valid, D183).
"""

import argparse
import json
from pathlib import Path

import records_v2 as rv

ROOT = Path(__file__).resolve().parents[2]
HOST_DATA = "/home/user/videogear"
CONFIGS = ROOT / "pipeline/configs"


def build(name, batch, items=None, models=None, tier="A"):
    records = rv.load(CONFIGS / "rule_records_v2" / f"{batch}.json")
    frozen = json.loads((CONFIGS / "rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))
    if batch not in frozen["batches"]:
        raise SystemExit(f"{batch} is not frozen")
    index = rv.load_index(ROOT / "data/intake/index.jsonl")
    outputs = json.loads((CONFIGS / f"judge_v2/outputs_tier_{tier.lower()}.json").read_text(encoding="utf-8"))["models"]
    calls = []
    for item_id in items or sorted(records):
        row, record = index[item_id], records[item_id]
        if record["prompt_sha256"] != row["prompt_sha256"]:
            raise SystemExit(f"{item_id}: record is stale for the prompt")
        source = row.get("source_video") if row["task"] in rv.SOURCE_TASKS else None
        refs = row.get("reference_images") or [] if row["task"] in rv.REFERENCE_TASKS else []
        for model in models or outputs:
            keys = rv.path_keys(record["law"])
            have = [k for k in keys if f"{item_id}|{k}" in outputs[model]["paths"]]
            if not have:
                continue
            if have != keys:
                raise SystemExit(f"{model} {item_id}: only paths {have}")
            for key in keys:
                out = outputs[model]["paths"][f"{item_id}|{key}"]
                calls.append({
                    "call_id": f"{model}__{item_id}__{key}", "model": model, "item": item_id,
                    "path_key": key, "task": row["task"],
                    "video": f"{outputs[model]['host_dir']}/{out['file']}", "video_sha256": out["sha256"],
                    "source": {"path": f"{HOST_DATA}/{source['file']}", "sha256": source["sha256"]} if source else None,
                    "references": [{"slug": r["slug"], "path": f"{HOST_DATA}/{r['file']}", "sha256": r["sha256"],
                                    "label": f"reference image {i + 1}"} for i, r in enumerate(refs)],
                })
    return write(name, batch, frozen, calls)


def build_controls(name, batch):
    """Calls of the controls (`controls_v2.json`, D253) judged with this records batch; the control
    videos are on the host under artifacts/judge_v2/controls/ (upload them first)."""
    records = rv.load(CONFIGS / "rule_records_v2" / f"{batch}.json")
    frozen = json.loads((CONFIGS / "rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))
    if batch not in frozen["batches"]:
        raise SystemExit(f"{batch} is not frozen")
    index = rv.load_index(ROOT / "data/intake/index.jsonl")
    controls = json.loads((CONFIGS / "judge_v2/controls_v2.json").read_text(encoding="utf-8"))["controls"]
    calls = []
    for c in controls:
        if c["record_batch"] != batch:
            continue
        record, row = records[c["item"]], index.get(c["item"])
        if row and record["prompt_sha256"] != row["prompt_sha256"]:
            raise SystemExit(f"{c['item']}: record is stale for the prompt")
        source = row.get("source_video") if row and row["task"] in rv.SOURCE_TASKS else None
        refs = row.get("reference_images") or [] if row and row["task"] in rv.REFERENCE_TASKS else []
        for key in rv.path_keys(record["law"]):
            video = c["paths"][key]
            calls.append({
                "call_id": f"control__{c['control_id']}__{key}", "model": "control", "control_type": c["type"],
                "expected": c["expected"], "item": c["item"], "path_key": key, "task": record["task"],
                "video": f"{HOST_DATA}/{video['file']}", "video_sha256": video["sha256"],
                "source": {"path": f"{HOST_DATA}/{source['file']}", "sha256": source["sha256"]} if source else None,
                "references": [{"slug": r["slug"], "path": f"{HOST_DATA}/{r['file']}", "sha256": r["sha256"],
                                "label": f"reference image {i + 1}"} for i, r in enumerate(refs)],
            })
    return write(name, batch, frozen, calls)


def write(name, batch, frozen, calls):
    plan = {"plan": name, "records_batch": batch,
            "records_sha256": frozen["batches"][batch]["sha256"]["records"], "calls": calls}
    path = CONFIGS / "judge_v2/calls" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")
    return path, plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("batch")
    parser.add_argument("--items", default="")
    parser.add_argument("--models", default="")
    parser.add_argument("--controls", action="store_true", help="plan the controls judged with this batch")
    parser.add_argument("--tier", default="A", help="output index outputs_tier_<tier>.json (D272)")
    args = parser.parse_args()
    split = lambda value: [v for v in value.split(",") if v] or None  # noqa: E731
    if args.controls:
        path, plan = build_controls(args.name, args.batch)
    else:
        path, plan = build(args.name, args.batch, split(args.items), split(args.models), args.tier)
    units = {(c["model"], c["item"]) for c in plan["calls"]}
    print(f"{path}: {len(units)} units, {len(plan['calls'])} calls")
