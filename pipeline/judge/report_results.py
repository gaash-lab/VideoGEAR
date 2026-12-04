#!/usr/bin/env python3
"""Scores of record (D248) from the judge results of one model, and the results workbook.

For each model in RUNS it checks every judge call of its Tier A, B and C plans (plan coverage,
status, video hash, template, thinking, question set, answer options, retries; 180 items for each
task it supports), scores every item with `stage2_v2.score` (frozen, D264) and writes
`judge_results/<model>/scores.json`. It then rebuilds `judge_results/VideoGEAR_judge_results.xlsx`
from every scores.json there (`report_workbook.py`).

Population (D276): the whole benchmark, every item of the tasks a model supports (1,080 for a
full-coverage model); `benchmark_without_exposed` = the same without the six smoke-exposed Bernini
programs (D196). No table is split by tier or by item group (D272 item 1, D276). Reported values (D248 section 4): the four scores in
[0, 1], Overall = mean of the item Overalls (Stage 2: Scene and Visual capped at Operation, D285), Success Rate = share of items with every Law and
Operation question yes. Intervals (D246 section 4.8): 95 % percentile item bootstrap over the item
frame (sorted item ids), 2,000 replicates, seed 0; all paths of an item stay together.

    python pipeline/judge/report_results.py bernini_r_1_3b   # check, score, write, rebuild workbook
    python pipeline/judge/report_results.py --workbook       # rebuild the workbook only
"""

import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

import os
VARIANT = ""
OUT = ROOT / ("judge_results_" + VARIANT if VARIANT else "judge_results")
RES = "artifacts/judge_v2/results"
CALLS = "pipeline/configs/judge_v2/calls"
RUN = "mig_g896_20261103"  # one execution condition for every model (D185, D268); judge v6 (D284)
BRIDGE = ("R01_development", f"{RES}/R01_g896_20261103/development", f"{CALLS}/R01_development_all.json")  # D284 check run
RUNS = {  # model -> plan tag of pipeline/configs/judge_v2/calls/<T>_<tag>_<batch>.json (D272.5, judge order)
    "bernini_r_1_3b": "bernini", "loomvideo": "loom", "wan2_1_vace_1_3b": "vace", "lance_3b": "lance",
    "joyai_video_edit": "joy", "phantom_wan_1_3b": "phantom", "sana_streaming": "sanas", "ltx_2_5": "ltx",
    "cosmos3_edge": "cosmos", "sana_video_2b": "sanav",
}


def sources(model):
    """(batch, results folder, plan file) of every plan of the model. Development paths come from the
    model's own R01 plan if it has one (LTX-2.5, Cosmos3-Edge, SANA-Video2B), else from the D284 check run."""
    tag, out = RUNS[model], []
    for t in "ABC":
        for p in sorted((ROOT / CALLS).glob(f"{t}_{tag}_R*.json")):
            batch = p.stem[len(f"{t}_{tag}_"):]
            out.append((batch, f"{RES}/{t}_{tag}_{RUN}/{batch}", f"{CALLS}/{p.name}"))
    return out if any(b == "R01_development" for b, _, _ in out) else out + [BRIDGE]
EXPOSED = {"bernini_r_1_3b": {"MRVG-Commutativity-03", "RVE-Idempotence-03", "SRVG-Identity-03",
                              "TAE-NonCommutativity-03", "T2V-Inverse-04", "TVE-LWW-04"}}  # D196
SCORES = ("law", "operation", "scene", "visual")
TASKS = ("T2V", "SRVG", "MRVG", "TVE", "RVE", "TAE")
LAWS = ("Identity", "Idempotence", "Inverse", "Commutativity", "Non-commutativity", "Last-write-wins")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_and_score(model):
    srcs = sources(model)
    round_name = " + ".join(sorted({f.split("/")[-2] for _, f, _ in srcs}))
    frozen = json.loads((ROOT / "pipeline/configs/rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))["batches"]
    problems, items, questions, runtimes = [], [], [], {}
    n_calls = n_retry = 0
    for batch, folder, plan_file in srcs:
        rec_file = ROOT / f"pipeline/configs/rule_records_v2/{batch}.json"
        if frozen.get(batch, {}).get("sha256", {}).get("records") != sha(rec_file):
            problems.append(f"{batch}: records file differs from FROZEN.json")
        recs = rv.load(rec_file)
        plan = json.loads((ROOT / plan_file).read_text(encoding="utf-8"))
        if plan["records_sha256"] != sha(rec_file):
            problems.append(f"{batch}: plan built from other records")
        rts = sorted((ROOT / folder).glob("runtime_*.json"))
        runtimes[batch] = [json.loads(p.read_text(encoding="utf-8")) for p in rts]
        answers = defaultdict(dict)
        for c in (c for c in plan["calls"] if c["model"] == model):
            n_calls += 1
            f = ROOT / folder / f"{c['call_id']}.json"
            if not f.exists():
                problems.append(f"{c['call_id']}: no result")
                continue
            r = json.loads(f.read_text(encoding="utf-8"))
            rec, key = recs[c["item"]], c["path_key"]
            want = {q["qid"]: q for q in rv.questions(rec, key)}
            bad = []
            if r["call"].get("video_sha256") != c["video_sha256"]:
                bad.append("video hash differs from the plan")
            if r["template"] != "stage1_template_v6" or r["thinking"] != {"enable_thinking": False}:  # v6 (D284)
                bad.append("template or thinking differs from the judge of record (v6, D284)")
            if r["status"] == "complete":
                if set(r["answers"]) != set(want):
                    bad.append("question set differs from the record")
                bad += [f"{q}: {a!r} not an option" for q, a in r["answers"].items()
                        if q in want and a not in want[q]["options"]]
            n_retry += len(r["attempts"]) > 1
            problems += [f"{c['call_id']}: {x}" for x in bad]
            ok = r["status"] == "complete" and not bad
            answers[c["item"]][key] = r["answers"] if ok else None
            if ok:
                for q in rv.questions(rec, key):
                    a = r["answers"][q["qid"]]
                    questions.append({"call_id": c["call_id"], "item": c["item"], "path": key, "qid": q["qid"],
                                      "score": q["score"], "weight": q["weight"], "question": q["text"],
                                      "judge_answer": a, "expected": q["expected"],
                                      "yes": (a == "none") if q["type"] == "severity" else
                                      s2.order_ok({**q, "answer": a}, r["answers"]) if q["type"] == "order" else
                                      (a == q["expected"])})
        for item, ans in answers.items():
            rec = recs[item]
            for key in rv.path_keys(rec["law"]):
                ans.setdefault(key, None)
            items.append({"item": item, "batch": batch, "task": rec["task"], "law": rec["law"],
                          "exposed": item in EXPOSED.get(model, ()), **s2.score(rec, ans)})
    per_task = defaultdict(int)
    for i in items:
        per_task[i["task"]] += 1
    problems += [f"{t}: {n} items, not 180 (6 laws x 30)" for t, n in per_task.items() if n != 180]
    if len({i["item"] for i in items}) != len(items):
        problems.append("an item is scored twice")
    audit = {"calls": n_calls, "items": len(items), "items_by_task": dict(per_task),
             "technical_errors": sum(i["technical_error"] for i in items),
             "calls_with_retry": n_retry, "problems": problems,
             "condition": sorted({(rt["cuda_visible_devices"], rt["gpu_memory_utilization"], rt["template"],
                                   rt["revision"]) for v in runtimes.values() for rt in v}),
             "host_code_sha256": sorted({json.dumps(rt["code_sha256"], sort_keys=True) for v in runtimes.values() for rt in v}),
             "stage2": s2.VERSION, "stage2_sha256": sha(ROOT / "pipeline/judge/stage2_v2.py")}
    return round_name, items, questions, audit


def summary(rows, reps=2000, seed=0):
    """Mean of each reported value with a 95 % percentile item bootstrap over the item frame (D246 4.8)."""
    rows = [r for r in rows if not r["technical_error"]]
    if not rows:
        return {"items": 0}

    def values(sample):
        out = {}
        for k in SCORES:
            v = [r["reported"][k] for r in sample if r["reported"][k] is not None]
            out[k] = sum(v) / len(v) if v else None
        out["overall"] = sum(r["overall"] for r in sample) / len(sample)  # D285: mean of the item Overalls
        out["success"] = sum(r["success"] for r in sample) / len(sample)
        return out

    point = values(rows)
    rows = sorted(rows, key=lambda r: r["item"])  # same frame + seed -> same draws for every model
    rng = random.Random(seed)
    draws = defaultdict(list)
    for _ in range(reps):
        sample = [rows[rng.randrange(len(rows))] for _ in rows]
        for k, v in values(sample).items():
            if v is not None:
                draws[k].append(v)
    out = {"items": len(rows)}
    for k, v in point.items():
        d = sorted(draws[k])
        out[k] = round(v, 4) if v is not None else None
        out[k + "_ci"] = [round(d[int(0.025 * len(d))], 4), round(d[int(0.975 * len(d)) - 1], 4)] if d else None
    return out


def tables(items):
    pops = {"benchmark": items, "benchmark_without_exposed": [i for i in items if not i["exposed"]]}
    out = {}
    for name, rows in pops.items():
        out[name] = {"total": summary(rows),
                     "by_task": {t: summary([r for r in rows if r["task"] == t]) for t in TASKS if any(r["task"] == t for r in rows)},
                     "by_law": {l: summary([r for r in rows if r["law"] == l]) for l in LAWS if any(r["law"] == l for r in rows)}}
    out["benchmark"]["task_x_law"] = {f"{t}|{l}": summary([r for r in items if r["task"] == t and r["law"] == l], reps=0)
                                     for t in TASKS for l in LAWS}
    return out


def write_model(model):
    round_name, items, questions, audit = check_and_score(model)
    folder = OUT / model
    folder.mkdir(parents=True, exist_ok=True)
    asked = Counter(q["score"] for q in questions)
    ct = Counter(q["score"] for q in questions if q["judge_answer"] == rv.CANNOT_TELL)
    cannot_tell = {s: {"answers": ct[s], "questions": asked[s], "share": round(ct[s] / asked[s], 4) if asked[s] else None}
                   for s in SCORES}  # D248 section 3, D285
    doc = {"model": model, "round": round_name, "stage2": s2.VERSION, "audit": audit, "cannot_tell": cannot_tell,
           "tables": tables(items), "items": items, "questions": questions}
    (folder / "scores.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{model}: {audit['calls']} calls, {audit['items']} items, {audit['technical_errors']} technical errors, "
          f"{len(audit['problems'])} problems -> {folder / 'scores.json'}")
    for p in audit["problems"][:20]:
        print("  ", p)
    t = doc["tables"]["benchmark"]["total"]
    print(f"  benchmark: {t['items']} items, Overall {t['overall']} {t['overall_ci']}, Success {t['success']} {t['success_ci']}")


if __name__ == "__main__":
    for m in [a for a in sys.argv[1:] if not a.startswith("--")]:
        write_model(m)
