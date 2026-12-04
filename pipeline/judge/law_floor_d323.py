#!/usr/bin/env python3
"""What the Law score means (D323, reviewer response 2026-11-16): the Law score of a video in which nothing happens,
the judge on the control videos that do nothing, how far each model is above that level, and whether the two paths of
a pair end alike. Read-only on the records, the judge answers and the ratings; writes one JSON.

    python -B -I pipeline/judge/law_floor_d323.py

Definitions
  do nothing   every state slot keeps its start value, no event is seen, the order question gets "only one of them or
               neither", every statement and visual question is answered as expected. Scored by stage2_v2.score.
  every step   every "event:" question of every path of the unit is yes (Identity has none and is left out).
  A equals B   the final answers of the two paths agree on every slot of the record's relation (paired laws); pairs
               with a missing or "cannot tell" answer on those slots are not comparable.
Intervals: percentile item-clustered bootstrap, 4,000 replicates, seed 0. Fisher: exact, two-sided.
"""
import glob
import json
import os
import random
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

VARIANT = ""
SUFFIX = "_" + VARIANT if VARIANT else ""
JUDGE_RESULTS = ROOT / ("judge_results" + SUFFIX)
CONTROL_RUN = "R01_controls"
OUT = ROOT / f"artifacts/judge_v2/analysis/law_floor_d323{SUFFIX}.json"
LAWS = ["Identity", "Idempotence", "Inverse", "Last-write-wins", "Commutativity", "Non-commutativity"]
PAIRED = ("Commutativity", "Non-commutativity")


def records():
    out = {}
    for f in sorted(glob.glob(str(ROOT / "pipeline/configs/rule_records_v2/R[0-9][0-9]_*.json"))):
        out.update(rv.load(f))
    return out


def answers(rec, mode):
    """Answers of an ideal video: 'perfect' (every expected answer) or 'nothing' (nothing happens)."""
    out = {}
    for key in rv.path_keys(rec["law"]):
        a = {}
        for q in rv.questions(rec, key):
            if mode == "perfect" or not (q["type"] in ("value", "order") or q["qid"].startswith(("event:", "detail:"))):
                a[q["qid"]] = q["expected"]
            elif q["type"] == "value":
                a[q["qid"]] = rec["start"][q["qid"].split(":", 1)[1]]
            elif q["type"] == "order":
                a[q["qid"]] = "only one of them or neither"
            else:
                a[q["qid"]] = rv.NO
        out[key] = a
    return out


def boot(rows, reps=4000, seed=0):
    """rows: (item, value 0/1); percentile interval of the mean over items."""
    by = defaultdict(list)
    for item, v in rows:
        by[item].append(v)
    items, rnd, est = sorted(by), random.Random(seed), []
    for _ in range(reps):
        s = [x for i in (rnd.choice(items) for _ in items) for x in by[i]]
        est.append(sum(s) / len(s))
    est.sort()
    return [round(est[int(0.025 * reps)], 4), round(est[int(0.975 * reps) - 1], 4)]


def fisher(a, n, b, m):
    tot, k = n + m, a + b
    p = lambda x: comb(n, x) * comb(m, k - x) / comb(tot, k)  # noqa: E731
    p0 = p(a)
    return sum(p(x) for x in range(max(0, k - m), min(n, k) + 1) if p(x) <= p0 * (1 + 1e-9))


def rate(rows):
    k = sum(v for _, v in rows)
    return {"n": len(rows), "yes": k, "rate": round(k / len(rows), 4) if rows else None,
            "ci": boot(rows) if rows else None, "items": len({i for i, _ in rows})}


def unit_view(rec, given):
    """(every step seen, every Law question yes, finals on the relation slots per path) from one set of answers."""
    per, _ = s2.judged(rec, given)
    ev = [q["ok"] for qs in per.values() for q in qs if q["qid"].startswith("event:")]
    law = [q["ok"] for qs in per.values() for q in qs if q["score"] == "law"]
    finals = None
    if rec["law"] in PAIRED:
        finals = {k: [given[k].get("final:" + s) for s in rec["relation"]["slots"]] for k in ("path_a", "path_b")}
    return bool(ev) and all(ev), all(law), finals


def comparable(finals):
    vals = finals["path_a"] + finals["path_b"]
    return None not in vals and rv.CANNOT_TELL not in vals


def main():
    recs = records()
    assert len(recs) == 1080
    # 1. the scoring rules: a perfect video scores 1 everywhere; a video in which nothing happens
    floor = defaultdict(list)
    for iid, rec in recs.items():
        p = s2.score(rec, answers(rec, "perfect"))
        assert p["reported"]["law"] == 1.0 and p["success"], iid
        floor[rec["law"]].append(s2.score(rec, answers(rec, "nothing"))["reported"]["law"])
    level = {law: round(sum(v) / len(v), 4) for law, v in floor.items()}
    doc = {"decision": "D323", "variant": VARIANT or "record",
           "do_nothing_rules": {law: {"mean": level[law], "values": dict(Counter(floor[law]))} for law in LAWS}}

    # 2. the judge on the controls; do-nothing controls are unedited-source copies and frozen first frames
    controls = json.loads((ROOT / "pipeline/configs/judge_v2/controls_v2.json").read_text(encoding="utf-8"))["controls"]
    books = {b: rv.load(ROOT / f"pipeline/configs/rule_records_v2/{b}.json") for b in ("R01_development", "C01_controls")}
    res = ROOT / "artifacts/judge_v2/results" / CONTROL_RUN
    rows = []
    for c in controls:
        rec = books[c["record_batch"]][c["item"]]
        sub = "controls_R01" if c["record_batch"] == "R01_development" else "controls_C01"
        got = {k: json.loads((res / sub / f"control__{c['control_id']}__{k}.json").read_text(encoding="utf-8"))["answers"]
               for k in c["paths"]}
        judge = s2.score(rec, got)["reported"]["law"]
        ideal = s2.score(rec, answers(rec, "nothing"))["reported"]["law"]
        rows.append({"id": c["control_id"], "type": c["type"], "law": rec["law"], "judge_law": judge, "do_nothing_law": ideal})
    nothing = [r for r in rows if r["type"] in ("source_copy", "frozen_first") and r["law"] != "Identity"]
    real = [r for r in rows if r["type"] in ("real_clip", "real_both_orders", "constructed_pass")]
    doc["controls"] = {
        "do_nothing": {"n": len(nothing), "equal": sum(r["judge_law"] == r["do_nothing_law"] for r in nothing),
                       "lower": sum(r["judge_law"] < r["do_nothing_law"] for r in nothing),
                       "higher": sum(r["judge_law"] > r["do_nothing_law"] for r in nothing)},
        "real_and_constructed": {"n": len(real), "law_1": sum(r["judge_law"] == 1.0 for r in real)},
        "rows": rows}

    # 3. judge answers of the 10 models (scores of record of this variant)
    qs = defaultdict(lambda: defaultdict(dict))
    law_means = defaultdict(list)
    units = {}
    for f in sorted(glob.glob(str(JUDGE_RESULTS / "*/scores.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        for it in d["items"]:
            if not it.get("technical_error"):
                units[(d["model"], it["item"])] = it["law"]
                law_means[(d["model"], it["law"])].append(it["reported"]["law"])
        for q in d["questions"]:
            qs[(d["model"], q["item"])][q["path"]][q["qid"]] = q["judge_answer"]
    assert len(units) == 4860, len(units)
    models = {}
    for (m, law), v in sorted(law_means.items()):
        models.setdefault(m, {})[law] = {"mean": round(sum(v) / len(v), 4), "above_do_nothing": round(sum(v) / len(v) - level[law], 4)}
    doc["models"] = models
    doc["max_above_do_nothing_outside_identity_except_ltx"] = round(max(
        x["above_do_nothing"] for m, laws in models.items() if m != "ltx_2_5" for law, x in laws.items() if law != "Identity"), 4)
    checks = json.loads((ROOT / f"artifacts/judge_v2/analysis/human_check_d273{SUFFIX}/model_checks.json").read_text(encoding="utf-8"))
    human = {law: (checks["human_means"][f"law|{law}|law"]["human"] - 1) / 4 for law in LAWS}
    doc["human_means"] = {law: {"mean": round(human[law], 4), "above_do_nothing": round(human[law] - level[law], 4)} for law in LAWS}

    given_seen, ab_all, ab_seen = defaultdict(list), defaultdict(list), defaultdict(list)
    for (m, iid), law in units.items():
        if law == "Identity":
            continue
        seen, holds, finals = unit_view(recs[iid], qs[(m, iid)])
        if seen:
            given_seen[law].append((iid, int(holds)))
        if finals and comparable(finals):
            ab_all[law].append((iid, int(finals["path_a"] == finals["path_b"])))
            if seen:
                ab_seen[law].append((iid, int(finals["path_a"] == finals["path_b"])))
    doc["judge"] = {
        "every_step_seen_share": {law: round(len(given_seen[law]) / sum(1 for x in units.values() if x == law), 4) for law in LAWS[1:]},
        "law_holds_given_every_step_seen": {law: rate(given_seen[law]) for law in LAWS[1:]},
        "a_equals_b_all_pairs": {law: rate(ab_all[law]) for law in PAIRED},
        "a_equals_b_every_step_seen": {law: rate(ab_seen[law]) for law in PAIRED}}
    a, b = doc["judge"]["a_equals_b_every_step_seen"].values()
    doc["judge"]["fisher_every_step_seen"] = round(fisher(a["yes"], a["n"], b["yes"], b["n"]), 5)

    # 4. the same view on the human reference label (228 units; set_reference writes nothing once the call is closed)
    os.environ.setdefault("JUDGE_VARIANT", VARIANT)
    import human_check_d273 as H
    hunits, problems, _ = H.load()
    assert not problems, problems[:3]
    H.set_reference(hunits, H.RATINGS, H.OUT)
    hc = defaultdict(lambda: {"units": 0, "every_step_seen": 0, "law_holds_among_them": 0, "judge_every_step_seen": 0, "both": 0})
    for u in hunits:
        if u["law"] == "Identity":
            continue
        seen, holds, _ = unit_view(u["record"], u["human"]["reference"])
        jseen, _, _ = unit_view(u["record"], u["judge"])
        r = hc[u["law"]]
        r["units"] += 1; r["every_step_seen"] += seen; r["law_holds_among_them"] += seen and holds
        r["judge_every_step_seen"] += jseen; r["both"] += seen and jseen
    tot = {k: sum(r[k] for r in hc.values()) for k in ("units", "every_step_seen", "judge_every_step_seen", "both")}
    doc["human_sample"] = {"by_law": dict(hc), "total": tot}

    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"written {OUT}")
    print(json.dumps({k: doc[k] for k in ("do_nothing_rules", "max_above_do_nothing_outside_identity_except_ltx", "human_means")}, indent=1))
    print(json.dumps(doc["controls"]["do_nothing"]), json.dumps(doc["controls"]["real_and_constructed"]))
    print(json.dumps(doc["judge"], indent=1))
    print(json.dumps(doc["human_sample"]["total"]))


if __name__ == "__main__":
    main()
