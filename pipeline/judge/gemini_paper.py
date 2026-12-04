#!/usr/bin/env python3
"""Numbers and the supplement table for the closed model in the paper (D322, D327).

Reads the report of record (`report_gemini.py` output, `artifacts/judge_v2/analysis/gemini_s2/{native,480p}.json`) and the
open models' scores of record at grid 896 (`judge_results/<model>/scores.json`). Gemini's item with no video counts
as a failure for Success (fourth addendum to D322). Paired comparison on the items both models have: exact two-sided
McNemar test on the discordant items and a 2,000-draw item bootstrap (seed 0) of the difference in Success.

    python -I pipeline/judge/gemini_paper.py   # writes artifacts/judge_v2/analysis/gemini_s2/paper_numbers.json
                                               # and paper/01_overleaf/tables/supp_closed_model.tex; self-checks first
"""
import json
import math
import random
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/paper_tables"))
from table_file import write_table  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
AN = ROOT / "artifacts/judge_v2/analysis/gemini_s2"
TASKS = ["T2V", "SRVG", "MRVG", "TVE", "RVE", "TAE"]
LAWS = ["Identity", "Idempotence", "Inverse", "Commutativity", "Non-commutativity", "Last-write-wins"]
NAMES = {"bernini_r_1_3b": "Bernini-R-1.3B", "cosmos3_edge": "Cosmos3-Edge", "joyai_video_edit": "JoyAI-Video-Edit",
         "lance_3b": "Lance-3B", "loomvideo": "LoomVideo", "ltx_2_5": "LTX-2.5", "phantom_wan_1_3b": "Phantom-Wan-1.3B",
         "sana_streaming": "SANA-Streaming", "sana_video_2b": "SANA-Video2B", "wan2_1_vace_1_3b": "Wan2.1-VACE-1.3B"}


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def boot(pairs, reps=2000, seed=0):
    rng = random.Random(seed)
    ds = sorted(sum(a - b for a, b in (pairs[rng.randrange(len(pairs))] for _ in pairs)) / len(pairs) for _ in range(reps))
    return ds[int(0.025 * reps)], ds[int(0.975 * reps) - 1]


SCORE_KEYS = ["success", "law", "operation", "overall"]


def value(row, key):
    """The value report_results.summary averages: success and overall per item, the others from `reported`."""
    if key == "success":
        return 0 if row.get("no_video") else int(row["success"])
    if row.get("no_video") or row.get("technical_error"):
        return None
    return row["overall"] if key == "overall" else row["reported"][key]


def whole_benchmark(rows, cell_size, key, strata="task"):
    """Estimate of a model's mean over every non-development item of the task-law cells it covers, from the subset (a
    sample of 2 items per cell). Stratified estimator with finite-population correction and a 95% interval: Wilson
    score interval on the effective sample size for Success (a proportion), t interval with n - H degrees of freedom
    for the other scores. strata: "task" (the 6 tasks: cells collapsed by task, 12 sampled per task; the method of
    record, chosen by the open-model check), "cell" (the 36 cells: with 2 items a cell whose two items agree shows no
    variance, so the interval is too narrow) or "none" (simple random sampling of the subset)."""
    from scipy.stats import t as tdist
    group = {"task": lambda c: c[0], "cell": lambda c: c, "none": lambda c: "all"}[strata]
    covered = {(r["task"], r["law"]) for r in rows}
    N = {}
    for c in covered:
        N[group(c)] = N.get(group(c), 0) + cell_size[c]
    vals = {}
    for r in rows:
        v = value(r, key)
        if v is not None:
            vals.setdefault(group((r["task"], r["law"])), []).append(v)
    Ntot = sum(N.values())
    est = var = 0.0
    for h, v in vals.items():
        w, m = N[h] / Ntot, sum(v) / len(v)
        est += w * m
        if len(v) > 1:
            s2 = sum((x - m) ** 2 for x in v) / (len(v) - 1)
            var += w * w * (1 - len(v) / N[h]) * s2 / len(v)
    n, H = sum(len(v) for v in vals.values()), len(vals)
    se = math.sqrt(var)
    q = float(tdist.ppf(0.975, n - H))
    ci = [max(0.0, est - q * se), min(1.0, est + q * se)]
    if key == "success":
        # a proportion: Wilson score interval on the design's effective sample size (n_eff = p(1-p)/se^2, at most n;
        # n when se = 0), which keeps its coverage near 0 where the t interval collapses to a point
        n_eff = n if se == 0 or est in (0.0, 1.0) else min(n, est * (1 - est) / se ** 2)
        z2 = q * q
        centre = (est + z2 / (2 * n_eff)) / (1 + z2 / n_eff)
        half = q * math.sqrt(est * (1 - est) / n_eff + z2 / (4 * n_eff ** 2)) / (1 + z2 / n_eff)
        ci = [max(0.0, centre - half), min(1.0, centre + half)]
    return {"estimate": est, "se": se, "ci": ci, "strata": strata, "groups": H, "sampled": n}


def gemini_success(doc):
    rows = {r["item"]: (0 if r.get("no_video") or r.get("technical_error") else int(r["success"])) for r in doc["gemini"]["item_rows"]}
    for item in doc["gemini"].get("no_video_items") or []:
        rows[item] = 0
    return rows


def main():
    native = json.loads((AN / "native.json").read_text(encoding="utf-8"))
    p480 = json.loads((AN / "480p.json").read_text(encoding="utf-8"))
    gem = gemini_success(native)
    # self-checks against the report of record
    assert len(gem) == 72 and sum(gem.values()) == round(native["gemini"]["success_all_items"]["total"]["success"] * 72) == 32
    for t in TASKS:
        k = sum(v for i, v in gem.items() if i.startswith(t + "-"))
        assert abs(k / 12 - native["gemini"]["success_all_items"]["by_task"][t]["success"]) < 1e-3, t
    assert mcnemar(0, 0) == 1.0 and abs(mcnemar(25, 2) - 5.6e-6) < 1e-6

    open_rows = {}
    for d in sorted((ROOT / "judge_results").iterdir()):
        if d.is_dir():
            doc = json.loads((d / "scores.json").read_text(encoding="utf-8"))
            open_rows[d.name] = {r["item"]: int(r["success"]) for r in doc["items"] if r["item"] in gem and not r.get("technical_error")}
    paired = {}
    for m, rows in open_rows.items():
        pairs = [(gem[i], o) for i, o in sorted(rows.items())]
        b = sum(1 for a, o in pairs if a and not o)
        c = sum(1 for a, o in pairs if o and not a)
        lo, hi = boot(pairs)
        paired[m] = {"items": len(pairs), "gemini": sum(a for a, _ in pairs) / len(pairs), "open": sum(o for _, o in pairs) / len(pairs),
                     "difference": (b - c) / len(pairs), "ci": [lo, hi], "gemini_only": b, "open_only": c, "mcnemar_p": mcnemar(b, c)}
    by_task = {}
    for t in TASKS:
        items = [i for i in gem if i.startswith(t + "-")]
        full = {m: sum(rows[i] for i in items) for m, rows in open_rows.items() if all(i in rows for i in items)}
        best = max(full.values())
        by_task[t] = {"gemini": sum(gem[i] for i in items), "items": len(items), "best_open": best,
                      "best_open_models": sorted(NAMES[m] for m, v in full.items() if v == best)}
    token = {"Non-commutativity": "NonCommutativity", "Last-write-wins": "LWW"}  # law names as written in item IDs
    by_law = {l: sum(v for i, v in gem.items() if f"-{token.get(l, l)}-" in i) for l in LAWS}
    for l in LAWS:
        assert abs(by_law[l] / 12 - native["gemini"]["success_all_items"]["by_law"][l]["success"]) < 1e-3, l
    assert sum(by_law.values()) == 32, by_law
    # Whole-benchmark range (team lead, 2026-11-16): the subset is a stratified random sample, 2 items per task-law
    # cell from the cell's items outside the 36 development items; the population is every such item (29 per cell).
    dev = {c["development"] for c in json.loads((ROOT / "pipeline/configs/judge_v2/item_draw.json").read_text(encoding="utf-8"))["cells"].values()}
    index = [json.loads(l) for l in (ROOT / "data/intake/index.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    cell_of = {r["id"]: (r["task"], r["law"]) for r in index}
    cell_size = {}
    for r in index:
        if r["id"] not in dev:
            cell_size[cell_of[r["id"]]] = cell_size.get(cell_of[r["id"]], 0) + 1
    assert len(cell_size) == 36 and set(cell_size.values()) == {29}, cell_size
    grows = [dict(r) for r in native["gemini"]["item_rows"]]
    for item in set(gem) - {r["item"] for r in grows}:
        grows.append({"item": item, "task": cell_of[item][0], "law": cell_of[item][1], "no_video": True})
    assert len(grows) == 72 and all((r["task"], r["law"]) == cell_of[r["item"]] for r in grows)
    METHODS = ["task", "cell", "none"]
    whole = {s: {k: whole_benchmark(grows, cell_size, k, s) for k in SCORE_KEYS} for s in METHODS}
    for s in METHODS:
        assert abs(whole[s]["success"]["estimate"] - 32 / 72) < 1e-9  # equal cells, 2 per cell: the plain mean
    whole_by_task = {t: {k: whole_benchmark([r for r in grows if r["task"] == t], cell_size, k, "task")
                         for k in ("success", "law", "operation")} for t in TASKS}
    # Check of the methods on the open models, whose whole-benchmark results we have. (1) The actual subset: their range
    # from the same subset items against their actual mean over every non-development item of the cells they cover.
    # (2) Simulation: 1,000 fresh draws of 2 items per cell (seed 0); share of ranges that contain the actual mean.
    check, sim = {}, {s: {k: [0, 0] for k in SCORE_KEYS} for s in METHODS}
    rng = random.Random(0)
    for d in sorted((ROOT / "judge_results").iterdir()):
        if not d.is_dir():
            continue
        items = [r for r in json.loads((d / "scores.json").read_text(encoding="utf-8"))["items"] if not r.get("technical_error")]
        sub = [r for r in items if r["item"] in gem]
        covered = {(r["task"], r["law"]) for r in sub}
        pool = {}
        for r in items:
            if r["item"] not in dev and (r["task"], r["law"]) in covered:
                pool.setdefault((r["task"], r["law"]), []).append(r)
        truth = {}
        for k in SCORE_KEYS:
            pop = [v for v in (value(r, k) for p in pool.values() for r in p) if v is not None]
            truth[k] = sum(pop) / len(pop)
        res = {}
        for s in METHODS:
            res[s] = {}
            for k in SCORE_KEYS:
                est = whole_benchmark(sub, cell_size, k, s)
                res[s][k] = {"estimate": est["estimate"], "ci": est["ci"], "truth": truth[k],
                             "covered": est["ci"][0] <= truth[k] <= est["ci"][1]}
        check[NAMES[d.name]] = res
        for _ in range(1000):
            draw = [r for p in pool.values() for r in rng.sample(p, 2)]
            for s in METHODS:
                for k in SCORE_KEYS:
                    lo, hi = whole_benchmark(draw, cell_size, k, s)["ci"]
                    sim[s][k][0] += lo - 1e-12 <= truth[k] <= hi + 1e-12
                    sim[s][k][1] += 1
    coverage = {s: {k: sim[s][k][0] / sim[s][k][1] for k in SCORE_KEYS} for s in METHODS}
    actual = {s: f"{sum(m[s][k]['covered'] for m in check.values() for k in SCORE_KEYS)} of {len(check) * len(SCORE_KEYS)}"
              for s in METHODS}
    out_whole = {"population": "every item outside the 36 development items: 29 per task-law cell, 1,044 in all",
                 "method_of_record": "task",
                 "methods": {"task": "stratified by task (cells collapsed, 12 sampled of 174 per task), finite-population "
                                     "correction; 95% interval: Wilson score interval on the design's effective sample "
                                     "size for Success, t interval (df = sampled - strata) for the other scores",
                             "cell": "stratified by task-law cell (2 of 29 per cell)", "none": "simple random sample of 72"},
                 "gemini": whole, "gemini_by_task": whole_by_task,
                 "open_model_check_actual_subset": check, "open_model_check_actual_covered": actual,
                 "open_model_check_simulated_coverage": coverage}
    out = {"whole_benchmark": out_whole,
           "source": "native.json, 480p.json (report_gemini.py), judge_results", "success_72": 32 / 72,
           "success_72_ci": native["gemini"]["success_all_items"]["total"]["success_ci"],
           "answered_71": native["gemini"]["tables"]["total"], "success_72_480p": p480["gemini"]["success_all_items"]["total"]["success"],
           "by_task": by_task, "by_law_success_of_12": by_law, "paired": paired}
    (AN / "paper_numbers.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    f = lambda v: f"{v:.3f}".lstrip("0") if v < 1 else "1.00"  # noqa: E731
    sd = lambda v: f"{v:+.3f}".replace("0.", ".")  # noqa: E731
    om = native["open_models"]
    gt = native["gemini"]["tables"]["total"]
    order = sorted(om, key=lambda m: (-om[m]["items"], NAMES[m]))
    for m in order:  # the report's open-model Success equals the paired count on the same items
        assert om[m]["items"] == paired[m]["items"] and abs(om[m]["tables"]["total"]["success"] - paired[m]["open"]) < 1e-3, m

    # Table 1: every model on the subset items it covers; Gemini's Success on exactly those items; paired difference
    lines = [r"\begin{tabular}{@{}lrccccccc@{}}", r"\toprule",
             r"Model & Items & Success & Law & Operation & Overall & Gemini Success & Difference & 95\% interval \\",
             r"\midrule",
             f"Gemini Omni 1.2 Flash & 72 & {f(32 / 72)} & {f(gt['law'])}$^*$ & {f(gt['operation'])}$^*$ & {f(gt['overall'])}$^*$ & -- & -- & -- \\\\",
             r"\midrule"]
    for m in order:
        t, p = om[m]["tables"]["total"], paired[m]
        lines.append(f"{NAMES[m]} & {om[m]['items']} & {f(t['success'])} & {f(t['law'])} & {f(t['operation'])} & {f(t['overall'])} & "
                     f"{f(p['gemini'])} & {sd(p['difference'])} & {sd(p['ci'][0])} to {sd(p['ci'][1])} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    write_table(ROOT / "reproduced_tables/supp_closed_models.tex", "\n".join(lines) + "\n")

    # Table 2: Success by task, passes of the 12 subset items of the task; -- where a model does not take the task
    lines = [r"\begin{tabular}{@{}lcccccc@{}}", r"\toprule", "Model & " + " & ".join(TASKS) + r" \\", r"\midrule",
             "Gemini Omni 1.2 Flash & " + " & ".join(str(by_task[t]["gemini"]) for t in TASKS) + r" \\"]
    # the raters' agreed label on the same items (D327 addendum (a): human_check_gemini.py final; no-video item fails)
    hf = json.loads((ROOT / "artifacts/judge_v2/analysis/human_check_gemini/final.json").read_text(encoding="utf-8"))
    hb = hf["success_all_items_by_task"]
    assert all(hb[t]["judge"]["yes"] == by_task[t]["gemini"] and hb[t]["reference"]["items"] == 12 for t in TASKS)
    lines += [r"\quad by the raters & " + " & ".join(str(hb[t]["reference"]["yes"]) for t in TASKS) + r" \\", r"\midrule"]
    for m in order:
        cells = []
        for t in TASKS:
            bt = om[m]["tables"]["by_task"].get(t)
            if bt:
                assert bt["items"] == 12, (m, t)
                cells.append(str(round(bt["success"] * 12)))
            else:
                cells.append("--")
        lines.append(f"{NAMES[m]} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    write_table(ROOT / "reproduced_tables/supp_closed_tasks.tex", "\n".join(lines) + "\n")
    old = ROOT / "reproduced_tables/supp_closed_model.tex"
    if old.exists():
        old.unlink()  # the earlier draft table of this script (never pushed)
    print(json.dumps({"by_task": by_task, "by_law": by_law, "bernini": paired["bernini_r_1_3b"],
                      "joy": paired["joyai_video_edit"]}, indent=1))


if __name__ == "__main__":
    main()
