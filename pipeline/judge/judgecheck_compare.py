#!/usr/bin/env python3
"""Judge checks for the supplement (reviewer requests, 2026-11-16): each arm of run_queue_judgecheck.sh against the
human reference label, with the gate code of record (human_check_d273.py: reference label, build_rows, gate,
agreement, controls_rates; bar 0.75, D313, D324).

Arms (folders in artifacts/judge_v2/results/):
  record  G6_run2_mig_g896_20261103   4 fps, thinking off, engine of record (MIG share, 32,768 tokens); equals the
                                      scores of record (G6 PASS), so its gate numbers must match final.json (self-test)
  base4   judgecheck_base4_20261117   4 fps, thinking off, 49,152 tokens, 96 images, no share cap
  fps8    judgecheck_fps8_20261117    8 fps (step 0.125 s), otherwise as base4
  think   judgecheck_think_20261117   4 fps, thinking on (effort medium), otherwise as base4
Every arm is read only when all 374 calls (304 unit paths, 70 control paths) are complete and carry the settings of
the arm. Differences: arm minus base4 on the same units and questions, 95 % item bootstrap (2,000, seed 0, as
human_check_d273.boot). Answer identity base4 against record shows the engine change alone.
Writes artifacts/judge_v2/analysis/judgecheck_20261117.json. From the project root:

    python -B -X utf8 pipeline/judge/judgecheck_compare.py            # every arm whose folder is complete
    python -B -X utf8 pipeline/judge/judgecheck_compare.py --selftest # record arm only; must equal final.json (g896)
"""
import json
import os
import sys
from pathlib import Path

os.environ["JUDGE_VARIANT"] = "g896"  # judge of record = grid 896; the reference label of D299 (REF_OUT) in every variant
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import human_check_d273 as hc  # noqa: E402

RES = ROOT / "artifacts/judge_v2/results"
OUT = ROOT / "artifacts/judge_v2/analysis/judgecheck_20261117.json"
ARMS = {"record": ("G6_run2_mig_g896_20261103", 0.25, False),
        "base4": ("judgecheck_base4_20261117", 0.25, False),
        "fps8": ("judgecheck_fps8_20261117", 0.125, False),
        "think": ("judgecheck_think_20261117", 0.25, True)}
CALLS = sorted((ROOT / "pipeline/configs/judge_v2/calls").glob("G6r2_*.json"))


def plan_calls():
    out = {}
    for p in CALLS:
        step = p.stem[len("G6r2_"):]
        for c in json.loads(p.read_text(encoding="utf-8"))["calls"]:
            out[c["call_id"]] = (step, c)
    return out


def arm_answers(arm, calls):
    """{call_id: answers} when every call is complete with the arm's settings; else (None, list of problems)."""
    run, step_s, thinking = ARMS[arm]
    folder, got, problems = RES / run, {}, []
    if not folder.exists():
        return None, [f"{run}: no folder"]
    for cid, (step, c) in calls.items():
        f = folder / step / f"{cid}.json"
        if not f.exists():
            problems.append(f"{cid}: no result")
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        bad = []
        if r["status"] != "complete":
            bad.append(r["status"])
        if r["call"].get("video_sha256") != c["video_sha256"]:
            bad.append("other video")
        if r["frames"]["step_s"] != step_s or r["frames"]["grid_long_side"] != 896:
            bad.append(f"frames {r['frames']['step_s']} {r['frames']['grid_long_side']}")
        if bool(r["thinking"].get("enable_thinking")) != thinking or r["template"] != "stage1_template_v6":
            bad.append(f"thinking {r['thinking']} template {r['template']}")
        if bad:
            problems.append(f"{cid}: {', '.join(bad)}")
            continue
        got[cid] = r
    return (got if not problems else None), problems


def cost(results):
    tokens = [a.get("prompt_tokens") or 0 for r in results.values() for a in r["attempts"][-1:]]
    seconds = [r["seconds"]["judge"] for r in results.values()]
    repaired = sum(len(r["attempts"]) > 1 for r in results.values())
    return {"calls": len(results), "max_prompt_tokens": max(tokens), "mean_judge_seconds": round(sum(seconds) / len(seconds), 2),
            "repair_attempts": repaired}


def evaluate(units, arm, results):
    """Gate and agreement of one arm; units get the arm's answers as `judge`."""
    for u in units:
        u["judge"] = {path: results[f"{u['model']}__{u['item']}__{path}"]["answers"] for path in u["paths"]}
    hc.CONTROL_RUN = ARMS[arm][0]
    unit_rows, q_rows = hc.build_rows(units)
    ctl = hc.controls_rates()
    doc = {"controls": ctl,
           "g5_by_score": {s: hc.gate(s, [r for r in q_rows if r["score"] == s], ctl[s]) for s in hc.SCORES},
           "by_question_type": {k: hc.gate(k, [r for r in q_rows if r["kind"] == k], None) for k in sorted({r["kind"] for r in q_rows})},
           "success": hc.agreement(unit_rows, "judge", "reference")}
    exact = {}
    for s in hc.SCORES:
        pairs = [(r["judge_scores"][s], r["reference_scores"][s]) for r in unit_rows
                 if r["judge_scores"][s] is not None and r["reference_scores"][s] is not None]
        exact[s] = {"judge_human_exact": round(sum(a == b for a, b in pairs) / len(pairs), 4),
                    "judge_human_rho": round(hc.spearman(*zip(*map(list, pairs))), 4)}
    doc["score_agreement"] = exact
    return doc, unit_rows, q_rows


def paired(rows_a, rows_b, key, field):
    """Arm a minus arm b on the same rows (matched by key): share agreeing with the reference, item bootstrap."""
    b = {key(r): r for r in rows_b}
    merged = [{"item": r["item"], "a": r[field] == r["reference"], "b": b[key(r)][field] == b[key(r)]["reference"]}
              for r in rows_a if key(r) in b]
    return {"n": len(merged), **hc.boot(merged, lambda s: (sum(x["a"] for x in s) - sum(x["b"] for x in s)) / len(s))}


def paired_conditional(rows_a, rows_b, key, truth_value):
    """Sensitivity (truth_value True) or specificity (False), arm a minus arm b on the same reference questions."""
    b = {key(r): r for r in rows_b}
    merged = [{"item": r["item"], "a": r["judge"] == truth_value, "b": b[key(r)]["judge"] == truth_value}
              for r in rows_a if key(r) in b and bool(r["reference"]) == truth_value]
    return {"n": len(merged), **hc.boot(merged, lambda s: (sum(x["a"] for x in s) - sum(x["b"] for x in s)) / len(s))}


def main():
    selftest = "--selftest" in sys.argv
    units, problems, _ = hc.load()
    if problems:
        raise SystemExit(f"{len(problems)} problems in the human-check data: {problems[:3]}")
    hc.set_reference(units, hc.RATINGS, hc.REF_OUT)
    calls = plan_calls()
    if len(calls) != 374:
        raise SystemExit(f"expected 374 G6 run-2 calls, found {len(calls)}")
    doc, rows = {"status": "judge checks for the supplement; reference label of D299; gate code of record"}, {}
    for arm in (["record"] if selftest else list(ARMS)):
        results, why = arm_answers(arm, calls)
        if results is None:
            doc[arm] = {"skipped": why[:5], "problems": len(why)}
            print(f"{arm}: skipped ({len(why)} problems, first: {why[:2]})")
            continue
        d, unit_rows, q_rows = evaluate(units, arm, results)
        d["cost"] = cost(results)
        doc[arm] = d
        rows[arm] = (unit_rows, q_rows, results)
        g = d["g5_by_score"]
        print(arm, d["cost"], "| success agreement", d["success"]["agreement"]["value"], "kappa", d["success"]["kappa"]["value"],
              "sens", d["success"]["sensitivity"]["value"], "spec", d["success"]["specificity"]["value"])
        for s in hc.SCORES:
            print(f"   {s:9s} {g[s]['status']:13s} diff {g[s]['matched_difference']} sens {g[s]['sensitivity']['value']} spec {g[s]['specificity']['value']}")
        for k in ("event", "order"):
            if k in d["by_question_type"]:
                q = d["by_question_type"][k]
                print(f"   type {k:6s} sens {q['sensitivity']['value']} spec {q['specificity']['value']} ({q['status']})")
    if selftest:
        ref = json.loads((hc.OUT / "final.json").read_text(encoding="utf-8"))
        mine = doc["record"]
        for s in hc.SCORES:
            for k in ("matched_difference", "rater_rater", "judge_reference"):
                assert mine["g5_by_score"][s][k] == ref["g5_by_score"][s][k], (s, k, mine["g5_by_score"][s][k], ref["g5_by_score"][s][k])
            for k in ("sensitivity", "specificity"):
                assert mine["g5_by_score"][s][k]["value"] == ref["g5_by_score"][s][k]["value"], (s, k)
        assert mine["success"]["agreement"]["value"] == ref["success_judge"]["agreement"]["value"]
        assert mine["success"]["kappa"]["value"] == ref["success_judge"]["kappa"]["value"]
        print("selftest ok: the record arm reproduces final.json (g896) on every gate number and on Success")
        return
    if "base4" in rows:
        qkey = lambda r: (r["unit"], r["path"], r["qid"])  # noqa: E731
        ukey = lambda r: r["unit"]  # noqa: E731
        base_u, base_q, base_res = rows["base4"]
        doc["differences_vs_base4"] = {}
        for arm in ("fps8", "think", "record"):
            if arm not in rows:
                continue
            u, q, _ = rows[arm]
            d = {"success_agreement": paired(u, base_u, ukey, "judge")}
            for s in hc.SCORES:
                qs, bs = [r for r in q if r["score"] == s], [r for r in base_q if r["score"] == s]
                d[s] = {"agreement": paired(qs, bs, qkey, "judge"), "sensitivity": paired_conditional(qs, bs, qkey, True),
                        "specificity": paired_conditional(qs, bs, qkey, False)}
            for k in ("event", "order"):
                qs, bs = [r for r in q if r["kind"] == k], [r for r in base_q if r["kind"] == k]
                d["type_" + k] = {"sensitivity": paired_conditional(qs, bs, qkey, True), "specificity": paired_conditional(qs, bs, qkey, False)}
            doc["differences_vs_base4"][arm] = d
        if "record" in rows:
            rec = rows["record"][2]
            same = [base_res[c]["answers"] == rec[c]["answers"] for c in base_res]
            ans = [base_res[c]["answers"][k] == rec[c]["answers"][k] for c in base_res for k in base_res[c]["answers"]]
            doc["engine_change"] = {"calls_identical": round(sum(same) / len(same), 4), "answers_identical": round(sum(ans) / len(ans), 4)}
            print("engine change (base4 against record):", doc["engine_change"])
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"written: {OUT}")


if __name__ == "__main__":
    main()
