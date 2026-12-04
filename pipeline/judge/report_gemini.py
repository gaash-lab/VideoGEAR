#!/usr/bin/env python3
"""D322: Gemini Omni 1.2 Flash on the S2 subset, scored exactly as the scores of record, next to the open models on the
SAME items. Reuses report_results.py (summary, the 2,000-draw item bootstrap, seed 0) and the frozen stage2_v2.score;
every Gemini judge result passes the checks of report_results.check_and_score (video hash = plan, template v6,
thinking off, question set, answer options). Reads the open models' item scores from judge_results/ (judge of
record, D312). Writes artifacts/judge_v2/analysis/gemini_s2/<arm>.json; never writes into judge_results*/.

    python pipeline/judge/report_gemini.py --open-only                  # open models on the S2 items (no Gemini needed)
    python pipeline/judge/report_gemini.py --round <results round> [--arm native|480p] [--max-rank 2]
        [--known-failed-items TVE-Commutativity-27]   # D322 third addendum: failed in the main result (all 72),
                                                      # plus the answered-items line (71) for Gemini and the open models
"""
import argparse
import json
import os
import random
from collections import defaultdict
from pathlib import Path

# the package holds only the judge of record
import report_results as rr  # noqa: E402
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

ROOT = rr.ROOT
PLAN = ROOT / "pipeline/configs/closed_20261107/gemini.jsonl"
OUT = ROOT / "artifacts/judge_v2/analysis/gemini_s2"
MODEL = "gemini_omni_1_2_flash"


def subset_items(max_rank):
    return {json.loads(l)["program_id"] for l in PLAN.read_text(encoding="utf-8").splitlines() if json.loads(l)["rank"] <= max_rank}


def tables(rows):
    return {"total": rr.summary(rows),
            "by_task": {t: rr.summary([r for r in rows if r["task"] == t]) for t in rr.TASKS if any(r["task"] == t for r in rows)},
            "by_law": {l: rr.summary([r for r in rows if r["law"] == l]) for l in rr.LAWS if any(r["law"] == l for r in rows)}}


def open_models(items):
    out = {}
    for model in rr.RUNS:
        doc = json.loads((rr.OUT / model / "scores.json").read_text(encoding="utf-8"))
        rows = [r for r in doc["items"] if r["item"] in items]
        out[model] = {"items": len(rows), "tasks": sorted({r["task"] for r in rows}), "tables": tables(rows)}
    return out


def success_all(rows, reps=2000, seed=0):
    """Success Rate over every item, a no-video item counting as a failure (02_fairness_protocol: "a refused path
    scores as a failed path for Success Rate"; D322 third addendum (c)). The same 2,000-draw item bootstrap, seed 0,
    sorted frame as report_results.summary. rr.summary drops technical_error rows, so it cannot do this."""
    ok = [(r["item"], 0 if r.get("no_video") else int(r["success"])) for r in rows
          if r.get("no_video") or not r["technical_error"]]
    if not ok:
        return {"items": 0}
    ok.sort()
    vals = [v for _, v in ok]
    rng = random.Random(seed)
    draws = sorted(sum(vals[rng.randrange(len(vals))] for _ in vals) / len(vals) for _ in range(reps))
    return {"items": len(vals), "success": round(sum(vals) / len(vals), 4),
            "success_ci": [round(draws[int(0.025 * reps)], 4), round(draws[int(0.975 * reps) - 1], 4)]}


def success_tables(rows):
    return {"total": success_all(rows),
            "by_task": {t: success_all([r for r in rows if r["task"] == t]) for t in rr.TASKS if any(r["task"] == t for r in rows)},
            "by_law": {l: success_all([r for r in rows if r["law"] == l]) for l in rr.LAWS if any(r["law"] == l for r in rows)}}


def failed_rows(known_failed, frozen):
    """D322 third addendum (c): an item whose every path returned no video has no judge call. Its row carries
    no_video; the frozen score gives technical_error (no graded scores exist without a video), and success_all counts
    it as a failure for Success Rate over all items."""
    rows = []
    for batch in frozen:
        if batch == "C01_controls":
            continue
        recs = rv.load(ROOT / f"pipeline/configs/rule_records_v2/{batch}.json")
        for item in sorted(known_failed & set(recs)):
            rec = recs[item]
            ans = {key: None for key in rv.path_keys(rec["law"])}
            rows.append({"item": item, "batch": batch, "task": rec["task"], "law": rec["law"], "no_video": True, **s2.score(rec, ans)})
    if {r["item"] for r in rows} != known_failed:
        raise SystemExit(f"known failed items without a frozen record: {sorted(known_failed - {r['item'] for r in rows})}")
    return rows


def gemini(round_name, arm, items, known_failed=frozenset()):
    frozen = json.loads((ROOT / "pipeline/configs/rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))["batches"]
    problems, rows, n_calls = [], [], 0
    for plan_file in sorted((ROOT / rr.CALLS).glob("gem_s2_R*.json")):
        batch = plan_file.stem[len("gem_s2_"):]
        rec_file = ROOT / f"pipeline/configs/rule_records_v2/{batch}.json"
        if frozen.get(batch, {}).get("sha256", {}).get("records") != rr.sha(rec_file):
            problems.append(f"{batch}: records file differs from FROZEN.json")
        recs = rv.load(rec_file)
        plan = json.loads(plan_file.read_text(encoding="utf-8"))
        if plan["records_sha256"] != rr.sha(rec_file):
            problems.append(f"{batch}: plan built from other records")
        answers = defaultdict(dict)
        for c in (c for c in plan["calls"] if c["arm"] == arm and c["item"] in items):
            n_calls += 1
            f = ROOT / rr.RES / round_name / batch / f"{c['call_id']}.json"
            if not f.exists():
                problems.append(f"{c['call_id']}: no result")
                continue
            r = json.loads(f.read_text(encoding="utf-8"))
            rec, key = recs[c["item"]], c["path_key"]
            want = {q["qid"]: q for q in rv.questions(rec, key)}
            bad = []
            if r["call"].get("video_sha256") != c["video_sha256"]:
                bad.append("video hash differs from the plan")
            if r["template"] != "stage1_template_v6" or r["thinking"] != {"enable_thinking": False}:
                bad.append("template or thinking differs from the judge of record (v6, D284)")
            if r["status"] == "complete":
                if set(r["answers"]) != set(want):
                    bad.append("question set differs from the record")
                bad += [f"{q}: {a!r} not an option" for q, a in r["answers"].items() if q in want and a not in want[q]["options"]]
            problems += [f"{c['call_id']}: {x}" for x in bad]
            answers[c["item"]][key] = r["answers"] if r["status"] == "complete" and not bad else None
        for item, ans in answers.items():
            rec = recs[item]
            for key in rv.path_keys(rec["law"]):
                ans.setdefault(key, None)  # a refused or failed path stays missing: it fails, as in the record
            rows.append({"item": item, "batch": batch, "task": rec["task"], "law": rec["law"], **s2.score(rec, ans)})
    missing = set(items - {r["item"] for r in rows})
    if missing != set(known_failed):
        problems.append(f"subset items with no Gemini call {sorted(missing)} differ from --known-failed-items {sorted(known_failed)}")
    rows += failed_rows(missing & set(known_failed), frozen)
    answered = [r for r in rows if not r.get("no_video")]
    return {"calls": n_calls, "items": len(rows), "technical_errors": sum(r["technical_error"] and not r.get("no_video") for r in rows),
            "no_video_items": sorted(known_failed), "problems": problems,
            "note": "tables: graded scores and Success over items with a video (rr.summary drops no-video rows); "
                    "success_all_items: Success Rate over all items, a no-video item = failure (main result, D322 (c))",
            "tables": tables(rows), "success_all_items": success_tables(rows),
            "answered_items": {"items": len(answered), "tables": tables(answered)}, "item_rows": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round")
    ap.add_argument("--arm", default="native", choices=["native", "480p"])
    ap.add_argument("--max-rank", type=int, default=2)
    ap.add_argument("--open-only", action="store_true")
    ap.add_argument("--known-failed-items", nargs="*", default=[],
                    help="items with no Gemini video on any path (D322 third addendum): failed in the main result; "
                         "the answered-items line leaves them out for Gemini and the open models alike")
    a = ap.parse_args()
    items = subset_items(a.max_rank)
    known = set(a.known_failed_items)
    if not known <= items:
        raise SystemExit(f"not subset items: {sorted(known - items)}")
    OUT.mkdir(parents=True, exist_ok=True)
    doc = {"subset": f"rank <= {a.max_rank}", "items": len(items), "judge": "v6, grid 896 (D312)", "open_models": open_models(items)}
    if known:
        doc["open_models_answered_items"] = {"items": len(items - known), "left_out": sorted(known),
                                             "models": open_models(items - known)}
    if not a.open_only:
        if not a.round:
            raise SystemExit("--round is needed for Gemini")
        doc["gemini"] = {"model": MODEL, "arm": a.arm, "round": a.round, **gemini(a.round, a.arm, items, known)}
    name = "open_models_only" if a.open_only else a.arm
    (OUT / f"{name}.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(items)} subset items -> {OUT / (name + '.json')}")
    for m, d in doc["open_models"].items():
        print(f"  {m:20s} items {d['items']:3d} tasks {','.join(d['tasks'])}")
    if "gemini" in doc:
        g = doc["gemini"]
        print(f"  gemini {a.arm}: calls {g['calls']} items {g['items']} (no video: {g['no_video_items']}) "
              f"answered {g['answered_items']['items']} technical errors {g['technical_errors']} problems {len(g['problems'])}")
        for p in g["problems"][:20]:
            print("   ", p)


if __name__ == "__main__":
    main()
