#!/usr/bin/env python3
"""What the paper's claims need from the final labels (D299), beside `human_check_d273.py final`.

    python -B -X utf8 pipeline/judge/human_check_models.py   # writes analysis/human_check_d273/model_checks.json

1. Judge error rates per model and family against the reference, with class counts (design 4.8).
2. Pairwise claims on Law and Operation, the judge-primary scores (Operation: operation_pairs.json): paired item bootstrap, Holm within a task, then the q0/q1
   range test of design 4.8. A claim that can reverse inside the range is "not established".
3. The first break of two-step paths on the human labels, beside the judge on the same units (paper, Where the Chain Breaks).
4. Design-weighted human means of the four scores (scoring criteria section 6).
5. Rankings: census order of the judge's rates within a task, item-bootstrap and rank intervals (design 4.8), human answers beside them.
6. Static edits (D290.3): the second reading and the "right from the first frame" split on the human answers.
"""
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.argv = sys.argv[:1]
import failure_analyses as fa  # noqa: E402
import human_check_d273 as h  # noqa: E402

FAMILIES = {"Wan transformer": {"wan2_1_vace_1_3b", "bernini_r_1_3b", "phantom_wan_1_3b", "loomvideo"},  # design 4.8
            "Alibaba origin": {"wan2_1_vace_1_3b", "loomvideo"}}
STAGES = ["start", "step 1", "step 2", "order", "final", "none"]


def rates(qs):
    """q1 and q0 of the judge against the reference, with intervals over items and class counts."""
    yes, no = [q for q in qs if q["reference"]], [q for q in qs if not q["reference"]]
    return {"q1": h.boot(qs, lambda s: h.conditional(s, "judge", "reference", True)),
            "q0": h.boot(qs, lambda s: h.conditional(s, "judge", "reference", False)),
            "yes": {"questions": len(yes), "units": len({q["unit"] for q in yes})},
            "no": {"questions": len(no), "units": len({q["unit"] for q in no})}}


def difference(qs, inside, value):
    def gap(s):
        a = h.conditional([q for q in s if q["model"] in inside], "judge", "reference", value)
        b = h.conditional([q for q in s if q["model"] not in inside], "judge", "reference", value)
        return None if a is None or b is None else a - b
    return h.boot(qs, gap)


def errors(unit_rows, q_rows):
    groups = {m: {m} for m in sorted({r["model"] for r in unit_rows})}
    out = {"by_model": {}, "by_family": {}}
    for name, models in groups.items():
        qs = [q for q in q_rows if q["model"] in models]
        units = [r for r in unit_rows if r["model"] in models]
        out["by_model"][name] = {"units": len(units), "success_human": sum(r["reference"] for r in units), "success_judge": sum(bool(r["judge"]) for r in units),
                                 **{s: rates([q for q in qs if q["score"] == s]) for s in ("law", "operation")}}
    for name, models in FAMILIES.items():
        item = {}
        for s in ("law", "operation"):
            qs = [q for q in q_rows if q["score"] == s]
            item[s] = {"inside": rates([q for q in qs if q["model"] in models]), "outside": rates([q for q in qs if q["model"] not in models]),
                       "q1_inside_minus_outside": difference(qs, models, True), "q0_inside_minus_outside": difference(qs, models, False)}
        out["by_family"][name] = item
    return out


def corrected_range(p, q0, q1):
    """Range of the corrected rate when q0 and q1 move inside their intervals; 0 to 1 when the judge carries no signal there."""
    values = []
    for a, b in product(q0, q1):
        if a + b <= 1:
            return 0.0, 1.0
        values.append(min(1.0, max(0.0, (p + a - 1) / (a + b - 1))))
    return min(values), max(values)


def law_pairs(data, model_rates, score="law"):
    """Design 4.8: paired tests on a judge-primary score, Holm over all pairs of one task table, then the range test.
    Law since D299; Operation too since D313 (judge-primary at 0.75), written to a separate file."""
    out = {}
    for task in fa.TASKS:
        models = [m for m, d in data.items() if any(i["task"] == task for i in d["items"].values())]
        p = {}
        for m in models:
            law = [q["yes"] for k, paths in data[m]["q"].items() if data[m]["items"][k]["task"] == task for qs in paths.values() for q in qs if q["score"] == score]
            p[m] = sum(law) / len(law)
        rows = []
        for n, a in enumerate(models):
            for b in models[n + 1:]:
                its = [k for k, i in data[a]["items"].items() if i["task"] == task and k in data[b]["items"]]
                rows.append({"a": a, "b": b, **fa.boot_diff({k: [(data[a]["items"][k]["scores"][score], data[b]["items"][k]["scores"][score])] for k in its})})
        fa.holm(rows)
        for r in rows:
            ra = corrected_range(p[r["a"]], model_rates[r["a"]][score]["q0"]["ci"], model_rates[r["a"]][score]["q1"]["ci"])
            rb = corrected_range(p[r["b"]], model_rates[r["b"]][score]["q0"]["ci"], model_rates[r["b"]][score]["q1"]["ci"])
            low, high = ra[0] - rb[1], ra[1] - rb[0]
            r["range_of_difference"] = [round(low, 4), round(high, 4)]
            r["holm_significant"] = r["p_holm"] < 0.05
            r["same_sign_over_range"] = low > 0 or high < 0
            r["status"] = "established" if r["holm_significant"] and r["same_sign_over_range"] else "not established"
        out[task] = {"judge_law_yes_rate": {m: round(v, 4) for m, v in p.items()}, "pairs": rows,
                     "holm_significant": sum(r["holm_significant"] for r in rows), "established": sum(r["status"] == "established" for r in rows), "total": len(rows)}
    return out


def first_break(qs):
    steps = fa.steps(qs)
    if not steps:
        return None
    one, two, order = steps
    if not all(q["yes"] for q in qs if q["qid"].startswith("start:")):
        return "start"
    if not one["yes"]:
        return "step 1"
    if not two["yes"]:
        return "step 2"
    if not order["yes"]:
        return "order"
    return "final" if not all(q["yes"] for q in qs if q["qid"].startswith("final:")) else "none"


def chain(data, unit_rows, q_rows):
    by = {(q["unit"], q["path"], q["qid"]): q for q in q_rows}
    paths, mismatch = [], 0
    for r in unit_rows:
        for path, qs in data[r["model"]]["q"][r["item"]].items():
            for q in qs:
                mismatch += bool(q["yes"]) != bool(by[(r["unit"], path, q["qid"])]["judge"])
            human = first_break([{**q, "yes": by[(r["unit"], path, q["qid"])]["reference"]} for q in qs])
            if human:
                paths.append({"item": r["item"], "task": r["task"], "human": human, "judge": first_break(qs), "weight": r["weight"]})
    assert not mismatch, f"{mismatch} judge answers differ from scores.json"

    def block(rows):
        total = {}
        for who in ("human", "judge"):
            total[who] = {}
            for st in STAGES:
                def wshare(s, w=who, x=st):
                    return sum(p["weight"] for p in s if p[w] == x) / sum(p["weight"] for p in s)
                total[who][st] = {"count": sum(p[who] == st for p in rows), **h.boot(rows, wshare)}
        total["paths"] = len(rows)
        total["items"] = len({p["item"] for p in rows})
        total["same_stage"] = round(sum(p["human"] == p["judge"] for p in rows) / len(rows), 4)
        return total
    out = {"all": block(paths)}
    out.update({t: block([p for p in paths if p["task"] == t]) for t in fa.TASKS if any(p["task"] == t for p in paths)})
    out["all"]["judge_by_human"] = {a: dict(Counter(p["judge"] for p in paths if p["human"] == a)) for a in STAGES}
    return out


def human_means(unit_rows, reps=2000):
    """Design-weighted mean of each score on the reference label, t-form interval as `human_check_d273.weighted`."""
    import numpy as np
    from scipy.stats import t as student_t
    rows = sorted(unit_rows, key=lambda r: r["unit"])
    w, w0, cell = h.raowu(rows, reps)
    out = {}
    groups = [("all", "all", ("law", "operation", "scene", "visual"))]
    groups += [("task", t, ("law", "operation", "scene", "visual")) for t in fa.TASKS]
    groups += [("law", x, ("law",)) for x in sorted({r["law"] for r in rows})]
    for kind, name, scores in groups:
        for score in scores:
            g = np.array([(kind == "all" or r[kind] == name) and r["reference_scores"][score] is not None for r in rows])
            v = np.array([r["reference_scores"][score] if r["reference_scores"][score] is not None else 0.0 for r in rows])
            j = np.array([r["judge_scores"][score] if r["judge_scores"][score] is not None else 0.0 for r in rows])
            df = int(g.sum()) - len({c for c, x in zip(cell, g) if x})
            point = float((w0[g] * v[g]).sum() / w0[g].sum())
            half = float(student_t.ppf(0.975, df) * ((w[:, g] * v[g]).sum(1) / w[:, g].sum(1)).std(ddof=1))
            out[f"{kind}|{name}|{score}"] = {"units": int(g.sum()), "human": round(point, 4), "ci": [round(point - half, 4), round(point + half, 4)],
                                             "judge_same_units": round(float((w0[g] * j[g]).sum() / w0[g].sum()), 4)}
    return out


def rankings(data, unit_rows, reps=2000):
    """Design 4.8: the census order of the judge's rates within a task, item-bootstrap intervals and bootstrap rank intervals,
    with the human answers on the same model's units beside them. Reports an order; makes no pairwise claim."""
    import numpy as np
    from scipy.stats import rankdata
    getters = {"overall": lambda i: i["overall"], "success": lambda i: float(bool(i["success"])),
               **{s: (lambda i, s=s: None if i["scores"][s] is None else (i["scores"][s] - 1) / 4) for s in ("law", "operation", "scene", "visual")}}
    out, entries = {}, []
    for task in fa.TASKS:
        models = [m for m, d in data.items() if any(i["task"] == task for i in d["items"].values())]
        items = sorted(set.intersection(*[{k for k, i in data[m]["items"].items() if i["task"] == task} for m in models]))
        task_rows = [r for r in unit_rows if r["task"] == task]
        block = {"items": len(items), "scores": {}}
        for score, get in getters.items():
            x = np.array([[np.nan if get(data[m]["items"][k]) is None else get(data[m]["items"][k]) for m in models] for k in items], dtype=float)
            point = np.nanmean(x, axis=0)
            rng = np.random.default_rng(0)
            draws = np.array([np.nanmean(x[rng.integers(0, len(items), len(items))], axis=0) for _ in range(reps)])
            ranks = rankdata(-draws, axis=1, method="min")
            rows = [{"model": m, "value": round(float(point[n]), 4),
                     "ci": [round(float(v), 4) for v in np.percentile(draws[:, n], [2.5, 97.5])],
                     "rank_ci": [int(v) for v in np.percentile(ranks[:, n], [2.5, 97.5], method="nearest")],
                     "share_rank_1": round(float((ranks[:, n] == 1).mean()), 3)} for n, m in enumerate(models)]
            rows.sort(key=lambda r: -r["value"])
            for n, r in enumerate(rows, 1):
                r["rank"] = n
            block["scores"][score] = rows
        block["human_line"] = {"units": len(task_rows), "human_overall": round(sum(r["reference_overall"] for r in task_rows) / len(task_rows), 4),
                               "judge_overall": round(sum(r["judge_overall"] for r in task_rows) / len(task_rows), 4),
                               "rho": h.boot(task_rows, lambda s: h.spearman([r["judge_overall"] for r in s], [r["reference_overall"] for r in s]))}
        sample = {}
        for row in block["scores"]["overall"]:
            mine = [r for r in task_rows if r["model"] == row["model"]]
            sample[row["model"]] = {"units": len(mine), "human_overall": round(sum(r["reference_overall"] for r in mine) / len(mine), 4) if mine else None,
                                    "judge_overall": round(sum(r["judge_overall"] for r in mine) / len(mine), 4) if mine else None,
                                    "human_pass": sum(bool(r["reference"]) for r in mine), "judge_pass": sum(bool(r["judge"]) for r in mine)}
            entries.append({"task": task, "model": row["model"], "census": row["value"], **sample[row["model"]]})
        block["human_by_model"] = sample
        out[task] = block
    # does the order hold on human answers? judge census order against the human mean on the sampled units, within each task
    usable = [e for e in entries if e["units"]]
    same, opposite, tied = 0, 0, 0
    per_task = {}
    for task in fa.TASKS:
        g = [e for e in usable if e["task"] == task]
        a = b = c = 0
        for n, e in enumerate(g):
            for f in g[n + 1:]:
                d = (e["census"] - f["census"]) * (e["human_overall"] - f["human_overall"])
                a, b, c = a + (d > 0), b + (d < 0), c + (d == 0)
        per_task[task] = {"same": a, "opposite": b, "tied": c, "top_judge": max(g, key=lambda e: e["census"])["model"], "top_human": max(g, key=lambda e: e["human_overall"])["model"],
                          "rho": round(h.spearman([e["census"] for e in g], [e["human_overall"] for e in g]), 3) if len(g) > 2 else None}
        same, opposite, tied = same + a, opposite + b, tied + c
    out["order_check"] = {"entries": len(usable), "pairs_same_order": same, "pairs_opposite": opposite, "pairs_tied": tied, "per_task": per_task,
                          "rho_all_entries": round(h.spearman([e["census"] for e in usable], [e["human_overall"] for e in usable]), 3)}
    return out


def static_edits(data, unit_rows, q_rows):
    """D290.3: does the human start and end answers support 'editors show the end state from the first frame'?
    Same rule as `failure_analyses.a16`, on the reference label and on the judge, on the same units."""
    by = {(q["unit"], q["path"], q["qid"]): q for q in q_rows}
    rows, paths = [], []
    for r in unit_rows:
        if r["law"] not in fa.READ_LAWS:
            continue
        item = {"item": r["item"], "group": "editing" if r["task"] in fa.EDIT else "generation", "task": r["task"], "weight": r["weight"],
                "human_strict": bool(r["reference"]), "judge_strict": bool(r["judge"])}
        all_qs = data[r["model"]]["q"][r["item"]]
        for who, yes_key, answer_key, scene in (("human", "reference", "reference_answer", r["reference_scores"]["scene"]),
                                                ("judge", "judge", "judge_answer", r["judge_scores"]["scene"])):
            finals, events, static = [], [], False
            for path, qs in all_qs.items():
                look = lambda q: by[(r["unit"], path, q["qid"])]  # noqa: B023
                f = [look(q)[yes_key] for q in qs if q["qid"].startswith("final:")]
                e = [look(q)[yes_key] for q in qs if q["qid"].startswith("event:")]
                finals += f
                events += e
                start = {q["qid"][6:]: q for q in qs if q["qid"].startswith("start:")}
                changed = [(start[q["qid"][6:]], q) for q in qs if q["qid"].startswith("final:") and q["qid"][6:] in start and start[q["qid"][6:]]["expected"] != q["expected"]]
                static = static or (bool(changed) and all(look(s)[answer_key] == z["expected"] for s, z in changed))
                if f and all(f):
                    paths.append({"who": who, "task": r["task"], "item": r["item"], "no_event": not any(e), "weight": r["weight"]})
            second = bool(finals) and all(finals) and scene is not None and scene >= 3
            item[who + "_second"] = second
            item[who + "_kind"] = None if not second else "static" if static else "process" if all(events) else "partial"
        rows.append(item)

    def block(g):
        out = {"units": len(g), "items": len({x["item"] for x in g})}
        for who in ("human", "judge"):
            out[who] = {"strict": sum(x[who + "_strict"] for x in g), "second": sum(x[who + "_second"] for x in g),
                        "static": sum(x[who + "_kind"] == "static" for x in g), "process": sum(x[who + "_kind"] == "process" for x in g),
                        "partial": sum(x[who + "_kind"] == "partial" for x in g),
                        "second_rate": h.boot(g, lambda s, w=who: sum(x["weight"] for x in s if x[w + "_second"]) / sum(x["weight"] for x in s)),
                        "strict_rate": h.boot(g, lambda s, w=who: sum(x["weight"] for x in s if x[w + "_strict"]) / sum(x["weight"] for x in s))}
        out["both_second"] = sum(x["human_second"] and x["judge_second"] for x in g)
        out["both_static"] = sum(x["human_kind"] == "static" and x["judge_kind"] == "static" for x in g)
        return out
    out = {g: block([x for x in rows if x["group"] == g]) for g in ("editing", "generation")}
    out.update({t: block([x for x in rows if x["task"] == t]) for t in fa.TASKS})
    out["finals_right_no_event"] = {t: {who: {"paths": sum(p["who"] == who and p["task"] == t for p in paths),
                                              "no_event": sum(p["who"] == who and p["task"] == t and p["no_event"] for p in paths)}
                                        for who in ("human", "judge")} for t in fa.TASKS}
    return out


def main():
    units, problems, _ = h.load()
    if problems:
        raise SystemExit("fix the problems first")
    h.set_reference(units, h.RATINGS, h.OUT)
    unit_rows, q_rows = h.build_rows(units)
    data = fa.load()
    err = errors(unit_rows, q_rows)
    doc = {"note": "after the short call, D299; judge never retuned", "errors": err, "law_pairs": law_pairs(data, err["by_model"]),
           "chain": chain(data, unit_rows, q_rows), "human_means": human_means(unit_rows), "rankings": rankings(data, unit_rows), "static_edits": static_edits(data, unit_rows, q_rows)}
    path = h.OUT / "model_checks.json"
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"written: {path}")
    # D313: Operation is judge-primary at the 0.75 bar, so it gets the same pairwise and range tests (design 4.8)
    op = {"decision": "D313", "score": "operation", "pairs": law_pairs(data, err["by_model"], "operation")}
    (h.OUT / "operation_pairs.json").write_text(json.dumps(op, indent=1) + "\n", encoding="utf-8")
    print(f"written: {h.OUT / 'operation_pairs.json'}")


if __name__ == "__main__":
    main()
