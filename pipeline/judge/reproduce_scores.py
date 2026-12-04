#!/usr/bin/env python3
"""Recompute every score in judge_results/<model>/scores.json from the judge's stored answers.

Stage 1 of the judge (Qwen3.8-27B-FP8 on video frames) needs a large GPU. Its answers are stored in each
scores.json ("questions": one row per question of every completed judge call). This script rebuilds the answers
of every path, runs Stage 2 (`stage2_v2.score`, the code that applies the law) on the frozen rule records and the
table code of report_results.py (means and 95 % item-bootstrap intervals, 2,000 replicates, seed 0), and compares
the result with the stored items and tables, field by field. No GPU; a few minutes on a laptop.

    python pipeline/judge/reproduce_scores.py            # all ten models
    python pipeline/judge/reproduce_scores.py ltx_2_5    # one model
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import records_v2 as rv  # noqa: E402
import report_results as rr  # noqa: E402
import stage2_v2 as s2  # noqa: E402


def records():
    frozen = json.loads((ROOT / "pipeline/configs/rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))["batches"]
    out = {}
    for batch in frozen:
        out.update(rv.load(ROOT / f"pipeline/configs/rule_records_v2/{batch}.json"))
    return out


def reproduce(model, recs):
    doc = json.loads((ROOT / "judge_results" / model / "scores.json").read_text(encoding="utf-8"))
    answers = defaultdict(lambda: defaultdict(dict))  # item -> path -> {qid: answer}
    for q in doc["questions"]:
        answers[q["item"]][q["path"]][q["qid"]] = q["judge_answer"]
    items, differ = [], []
    for old in doc["items"]:
        rec = recs[old["item"]]
        ans = {k: (dict(answers[old["item"]][k]) if k in answers[old["item"]] else None) for k in rv.path_keys(rec["law"])}
        new = {"item": old["item"], "batch": old["batch"], "task": rec["task"], "law": rec["law"],
               "exposed": old["exposed"], **s2.score(rec, ans)}
        items.append(new)
        if json.dumps(new, sort_keys=True) != json.dumps(old, sort_keys=True):
            differ.append(old["item"])
    same_tables = json.dumps(rr.tables(items), sort_keys=True) == json.dumps(doc["tables"], sort_keys=True)
    t = doc["tables"]["benchmark"]["total"]
    print(f"{model:18s} items {len(items) - len(differ)}/{len(items)} identical, tables identical: {same_tables}; "
          f"Overall {t['overall']} {t['overall_ci']}, Success {t['success']} {t['success_ci']}")
    return not differ and same_tables


def main(models):
    recs = records()
    models = models or sorted(p.name for p in (ROOT / "judge_results").iterdir() if (p / "scores.json").exists())
    ok = all([reproduce(m, recs) for m in models])
    print("ALL SCORES REPRODUCED" if ok else "DIFFERENCES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
