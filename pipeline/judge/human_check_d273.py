#!/usr/bin/env python3
"""Human check of D273/D275: the rater exports against the frozen records, the judge and the baseline.

    python pipeline/judge/human_check_d273.py check     # exports complete and tied to the frozen draw; no result
    python pipeline/judge/human_check_d273.py report    # writes first_look.json (numbers before the second look)
    python pipeline/judge/human_check_d273.py second    # builds each rater's second-look page (design 4.3)
    python pipeline/judge/human_check_d273.py final [ratings dir] [out dir]   # reference label, G5, baseline: final.json
    python pipeline/judge/human_check_d273.py call      # after `final` stops on open questions: builds the short-call page

Exports: every `videogear_d273_<rater>_*.csv` in `artifacts/judge_v2/ratings/d273/`; a later export may hold a
different browser's answers, so they are merged, and two exports may not give one question two answers.
The human verdict comes from the same Stage 2 code as the judge's (design 4.2). Judge answers: the scores of
record (`judge_results/<model>/scores.json`, v6, D287). Baseline: `results/DQ2_d273_mig_20261026` (D278.6).
Intervals: 95 % percentile bootstrap over items, 2,000 replicates, seed 0 (design 4.6, as `report_dq_g6.boot`).
"""

import csv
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

JV = ROOT / "artifacts/judge_v2"
RATINGS = JV / "ratings/d273"
import os
VARIANT = ""
OUT = JV / ("analysis/human_check_d273" + ("_" + VARIANT if VARIANT else ""))
REF_OUT = JV / "analysis/human_check_d273"  # call decisions of D299 stay the reference in every variant
JUDGE_RESULTS = ROOT / ("judge_results_" + VARIANT if VARIANT else "judge_results")
DQ_RUN = "DQ2_d273"
CONTROL_RUN = "R01_controls"
FORMS = {"curator_A": "d273_curator_a_d286", "curator_B": "d273_curator_b_d286"}
SCORES = ("law", "operation", "scene", "visual")


def merged_exports(rater):
    """{(code, video, qid): answer}, {(code, video): defect note}; stops on two answers to one question."""
    key = json.loads((JV / "forms" / f"{FORMS[rater]}.key.json").read_text(encoding="utf-8"))
    answers, notes = {}, {}
    for path in sorted(RATINGS.glob(f"videogear_d273_{rater}_*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r["form_id"] != key["form_id"]:
                    raise SystemExit(f"{path.name}: form {r['form_id']} is not {key['form_id']}")
                if r["record_defect"]:
                    notes[(r["unit"], r["video"])] = r["defect_note"]
                if not r["answer"].strip():
                    continue
                k = (r["unit"], r["video"], r["qid"])
                if answers.setdefault(k, r["answer"]) != r["answer"]:
                    answers[k] = r["answer"]  # sorted by export time: the later export holds the answer of record
                    print(f"NOTE {rater} {k}: answer changed between exports; the later one is kept")
    return key["videos"], answers, notes


def load():
    """Units of the frozen draw with the records, each rater's answers, the judge's answers and the baseline's."""
    manifest = json.loads((ROOT / "pipeline/configs/judge_v2/sampling_manifest_d273.json").read_text(encoding="utf-8"))
    records, problems = {}, []
    units = {u["unit"]: {**u, "human": {}} for u in manifest["units"]}
    for u in units.values():
        if u["batch"] not in records:
            records[u["batch"]] = rv.load(ROOT / f"pipeline/configs/rule_records_v2/{u['batch']}.json")
        u["record"] = records[u["batch"]][u["item"]]
    defects = {}
    for rater in FORMS:
        videos, answers, notes = merged_exports(rater)
        seen = 0
        for code_video, v in videos.items():
            code, video = code_video.split("/")
            u = units[f"{v['model']}|{v['item']}"]
            if rater not in u["raters"]:
                problems.append(f"{rater} {code_video}: unit not given to this rater in the draw")
            given = {q["qid"]: answers.get((code, video, q["qid"])) for q in rv.questions(u["record"], v["path_key"])}
            extra = {k[2] for k in answers if k[:2] == (code, video)} - set(given)
            problems += [f"{rater} {code_video} {q}: not answered" for q, a in given.items() if not a]
            problems += [f"{rater} {code_video} {q}: not a question of the record" for q in extra]
            options = {q["qid"]: q["options"] for q in rv.questions(u["record"], v["path_key"])}
            problems += [f"{rater} {code_video} {q}: {a!r} not an option" for q, a in given.items()
                         if a and a not in options[q]]
            u["human"].setdefault(rater, {})[v["path_key"]] = given
            u.setdefault("codes", {})[rater] = code
            seen += len(given)
            if (code, video) in notes:
                defects[f"{u['unit']}|{v['path_key']}|{rater}"] = notes[(code, video)]
        print(f"{rater}: {len(videos)} videos, {seen} questions, {len(answers)} answers")
    judge = {}
    for model in {u["model"] for u in units.values()}:
        doc = json.loads((JUDGE_RESULTS / model / "scores.json").read_text(encoding="utf-8"))
        for q in doc["questions"]:
            judge.setdefault((model, q["item"]), {}).setdefault(q["path"], {})[q["qid"]] = q["judge_answer"]
    for u in units.values():
        u["judge"] = judge.get((u["model"], u["item"]))
        if not u["judge"] or set(u["judge"]) != set(u["paths"]):
            problems.append(f"{u['unit']}: judge answers do not cover its paths")
        u["dq"] = []
        for path, entry in u["paths"].items():
            r = json.loads((JV / f"results/{DQ_RUN}/dq__{u['model']}__{u['item']}__{path}.json")
                           .read_text(encoding="utf-8"))
            if r["status"] != "complete":
                problems.append(f"{u['unit']} {path}: baseline call not complete")
            if r["call"].get("video_sha256") != entry["sha256"]:
                problems.append(f"{u['unit']} {path}: baseline saw another video than the draw")
            u["dq"].append(r["answers"])
    return list(units.values()), problems, defects


def yes_map(record, answers):
    """{(path, qid): is it yes} and the question's score and kind, by the Stage 2 rule."""
    per_path, _ = s2.judged(record, answers)
    return {(p, q["qid"]): {"ok": q["ok"], "answer": q["answer"], "score": q["score"], "kind": q["qid"].split(":")[0]}
            for p, qs in per_path.items() for q in qs}


def boot(rows, value, reps=2000):
    """value(rows) with a percentile interval over items; rows carry `item`."""
    by = defaultdict(list)
    for r in rows:
        by[r["item"]].append(r)
    items, rng, draws = sorted(by), random.Random(0), []
    for _ in range(reps):
        sample = [r for i in (rng.choice(items) for _ in items) for r in by[i]]
        v = value(sample)
        if v is not None:
            draws.append(v)
    draws.sort()
    point = value(rows)
    return {"value": None if point is None else round(point, 4),
            "ci": [round(draws[int(0.025 * len(draws))], 4), round(draws[int(0.975 * len(draws)) - 1], 4)] if draws else None}


def share(rows, a, b):
    return sum(r[a] == r[b] for r in rows) / len(rows) if rows else None


def kappa(rows, a, b):
    if not rows:
        return None
    po = share(rows, a, b)
    pa, pb = sum(bool(r[a]) for r in rows) / len(rows), sum(bool(r[b]) for r in rows) / len(rows)
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else None


def conditional(rows, want, truth, value):
    """Share of rows with rows[truth] == value that also have rows[want] == value."""
    mine = [r for r in rows if bool(r[truth]) == value]
    return sum(bool(r[want]) == value for r in mine) / len(mine) if mine else None


def agreement(rows, a, b):
    """a against b; `b` is the reference for sensitivity and specificity."""
    return {"n": len(rows), "items": len({r["item"] for r in rows}),
            "b_yes": sum(bool(r[b]) for r in rows), "b_no": sum(not r[b] for r in rows),
            "agreement": boot(rows, lambda s: share(s, a, b)),
            "kappa": boot(rows, lambda s: kappa(s, a, b)),
            "sensitivity": boot(rows, lambda s: conditional(s, a, b, True)),
            "specificity": boot(rows, lambda s: conditional(s, a, b, False))}


def auroc(rows, score, truth):
    pos = [r[score] for r in rows if r[truth]]
    neg = [r[score] for r in rows if not r[truth]]
    if not pos or not neg:
        return None
    return sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))


def build_rows(units):
    unit_rows, question_rows = [], []
    for u in units:
        rec = u["record"]
        verdict = {"judge": s2.score(rec, u["judge"])}
        maps = {"judge": yes_map(rec, u["judge"])}
        for rater, answers in u["human"].items():
            verdict[rater] = s2.score(rec, answers)
            maps[rater] = yes_map(rec, answers)
        row = {"unit": u["unit"], "item": u["item"], "model": u["model"], "task": u["task"], "law": u["law"],
               "raters": u["raters"], "judge": verdict["judge"]["success"], "dq": all(a["pass"] for a in u["dq"]),
               "dq_score": min(a["p_yes"] for a in u["dq"]), "weight": 1 / u["inclusion_probability"]}
        for who in verdict:
            if who != "judge":
                row[who] = verdict[who]["success"]
            row[who + "_reported"] = verdict[who]["reported"]
            row[who + "_scores"] = verdict[who]["scores"]
            row[who + "_overall"] = verdict[who]["overall"]
        unit_rows.append(row)
        for k, m in maps["judge"].items():
            q = {"unit": u["unit"], "item": u["item"], "model": u["model"], "task": u["task"], "law": u["law"],
                 "path": k[0], "qid": k[1], "score": m["score"], "kind": m["kind"], "judge": m["ok"], "judge_answer": m["answer"]}
            for rater in u["human"]:
                q[rater] = maps[rater][k]["ok"]
                q[rater + "_answer"] = maps[rater][k]["answer"]
            question_rows.append(q)
    return unit_rows, question_rows


def spearman(x, y):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        out, i = [0.0] * len(v), 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2
            i = j + 1
        return out
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx, sy = sum((a - mx) ** 2 for a in rx) ** 0.5, sum((b - my) ** 2 for b in ry) ** 0.5
    return sxy / (sx * sy) if sx and sy else None


def alpha_interval(x, y):
    """Krippendorff's alpha, interval data, two raters, no missing."""
    pooled = x + y
    do = sum((a - b) ** 2 for a, b in zip(x, y)) / len(x)
    m = sum(pooled) / len(pooled)
    de = 2 * sum((v - m) ** 2 for v in pooled) / (len(pooled) - 1)
    return 1 - do / de if de else None


def score_pairs(rows, a, b, s):
    return [(r[a + "_reported"][s], r[b + "_reported"][s]) for r in rows
            if r[a + "_reported"][s] is not None and r[b + "_reported"][s] is not None]


def extras(unit_rows, q_rows, both, q_both):
    out = {"same_units_success": {}, "score_correlation": {}, "matched_on_overlap": {}, "judge_misses": {},
           "rater_score_agreement": {}}
    for rater in FORMS:
        mine = [r for r in unit_rows if rater in r]
        out["same_units_success"][rater] = {
            "n": len(mine), "human": sum(bool(r[rater]) for r in mine), "judge": sum(bool(r["judge"]) for r in mine),
            "baseline": sum(bool(r["dq"]) for r in mine),
            "judge_yes_human_no": sum(bool(r["judge"]) and not r[rater] for r in mine),
            "judge_no_human_yes": sum(bool(r[rater]) and not r["judge"] for r in mine),
            "baseline_yes_human_no": sum(bool(r["dq"]) and not r[rater] for r in mine),
            "baseline_no_human_yes": sum(bool(r[rater]) and not r["dq"] for r in mine)}
        units = {r["unit"] for r in mine if r[rater] and not r["judge"]}
        out["judge_misses"][rater] = {"units": len(units), "not_yes_questions_by_kind": dict(Counter(
            q["kind"] for q in q_rows if q["unit"] in units and q["score"] in ("law", "operation") and q[rater] and not q["judge"]))}
        out["score_correlation"][rater] = {}
        for s in SCORES:
            def rho(rows, s=s, rater=rater):
                p = score_pairs(rows, "judge", rater, s)
                return spearman([a for a, _ in p], [b for _, b in p]) if len(p) > 2 else None

            def mad(rows, s=s, rater=rater):
                p = score_pairs(rows, "judge", rater, s)
                return sum(abs(a - b) for a, b in p) / len(p) if p else None
            pairs = score_pairs(mine, "judge", rater, s)
            out["score_correlation"][rater][s] = {"spearman": boot(mine, rho), "mean_abs_diff": boot(mine, mad),
                                                  "mean_judge": round(sum(a for a, _ in pairs) / len(pairs), 4),
                                                  "mean_human": round(sum(b for _, b in pairs) / len(pairs), 4)}
    for s in SCORES:
        def rho(rows, s=s):
            p = score_pairs(rows, "curator_A", "curator_B", s)
            return spearman([a for a, _ in p], [b for _, b in p]) if len(p) > 2 else None

        def alpha(rows, s=s):
            p = score_pairs(rows, "curator_A", "curator_B", s)
            return alpha_interval([a for a, _ in p], [b for _, b in p]) if len(p) > 2 else None
        out["rater_score_agreement"][s] = {"spearman": boot(both, rho), "alpha": boot(both, alpha)}
        qs = [r for r in q_both if r["score"] == s]
        rr = share(qs, "curator_A", "curator_B")
        out["matched_on_overlap"][s] = {"rater_rater": round(rr, 4),
                                        **{f"judge_{x}": round(share(qs, "judge", x), 4) for x in FORMS},
                                        **{f"diff_{x}": round(share(qs, "judge", x) - rr, 4) for x in FORMS}}
    # A second look covers what can change a score: a yes/no difference, or a different severity on a visual question.
    look = [r for r in q_both if r["curator_A"] != r["curator_B"] or (r["kind"] == "visual" and r["curator_A_answer"] != r["curator_B_answer"])]
    out["second_look"] = {"questions": len(look), "by_kind": dict(Counter(r["kind"] for r in look)),
                          "videos": len({(r["unit"], r["path"]) for r in look}), "units": len({r["unit"] for r in look})}
    return out


def report(units):
    unit_rows, q_rows = build_rows(units)
    both = [r for r in unit_rows if len(r["raters"]) == 2]
    q_both = [r for r in q_rows if "curator_A" in r and "curator_B" in r]
    out = {"status": "first look: raters apart, before the second look on the overlap (design 4.3); not the reference label",
           "units": len(unit_rows), "overlap_units": len(both), "questions": len(q_rows), "overlap_questions": len(q_both)}
    out["success_rate"] = {who: {"units": sum(1 for r in unit_rows if who in r),
                                 "same_units": boot([r for r in unit_rows if who in r], lambda s: sum(bool(x[who]) for x in s) / len(s))}
                           for who in ("judge", "dq", "curator_A", "curator_B")}
    out["rater_vs_rater"] = {
        "success": agreement(both, "curator_A", "curator_B"),
        "questions": agreement(q_both, "curator_A", "curator_B"),
        "same_literal_answer": boot(q_both, lambda s: sum(x["curator_A_answer"] == x["curator_B_answer"] for x in s) / len(s)),
        "by_score": {s: agreement([r for r in q_both if r["score"] == s], "curator_A", "curator_B") for s in SCORES},
        "by_kind": {k: agreement([r for r in q_both if r["kind"] == k], "curator_A", "curator_B")
                    for k in sorted({r["kind"] for r in q_both})}}
    out["disagreements"] = {"success_units": sum(r["curator_A"] != r["curator_B"] for r in both),
                            "questions_yes_no": sum(r["curator_A"] != r["curator_B"] for r in q_both),
                            "questions_literal": sum(r["curator_A_answer"] != r["curator_B_answer"] for r in q_both),
                            "units_with_a_yes_no_difference": len({r["unit"] for r in q_both if r["curator_A"] != r["curator_B"]})}
    out["judge_vs_rater"] = {}
    for rater in FORMS:
        mine, q_mine = [r for r in unit_rows if rater in r], [r for r in q_rows if rater in r]
        out["judge_vs_rater"][rater] = {
            "success": agreement(mine, "judge", rater),
            "success_overlap": agreement([r for r in both], "judge", rater),
            "questions_overlap": agreement([r for r in q_both], "judge", rater),
            "by_score": {s: agreement([r for r in q_mine if r["score"] == s], "judge", rater) for s in SCORES},
            "by_kind": {k: agreement([r for r in q_mine if r["kind"] == k], "judge", rater)
                        for k in sorted({r["kind"] for r in q_mine})},
            "by_law": {l: agreement([r for r in mine if r["law"] == l], "judge", rater) for l in sorted({r["law"] for r in mine})},
            "by_task": {t: agreement([r for r in mine if r["task"] == t], "judge", rater) for t in sorted({r["task"] for r in mine})},
            "baseline_success": agreement(mine, "dq", rater),
            "judge_minus_baseline_agreement": boot(mine, lambda s: share(s, "judge", rater) - share(s, "dq", rater)),
            "baseline_auroc": boot(mine, lambda s: auroc(s, "dq_score", rater))}
    out["extras"] = extras(unit_rows, q_rows, both, q_both)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "first_look.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


def second_look(units):
    """Design 4.3: each rater sees again, alone, only the shared questions where a score can change: a yes/no
    difference, or a different severity on a visual question. The page shows no earlier answer of anyone. It reuses
    the rater's media and guide; `second_look_list.json` holds both answers and is never shown to a rater."""
    _, q_rows = build_rows(units)
    look = [r for r in q_rows if "curator_A" in r and "curator_B" in r and
            (r["curator_A"] != r["curator_B"] or (r["kind"] == "visual" and r["curator_A_answer"] != r["curator_B_answer"]))]
    code = {u["unit"]: u["codes"] for u in units}
    video_of = {}
    for rater, form in FORMS.items():
        key = json.loads((JV / "forms" / f"{form}.key.json").read_text(encoding="utf-8"))["videos"]
        for code_video, v in key.items():
            video_of[(rater, f"{v['model']}|{v['item']}", v["path_key"])] = code_video.split("/")[1]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "second_look_list.json").write_text(json.dumps(look, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for rater, form in FORMS.items():
        folder = JV / "forms" / form
        text = (folder / "data.js").read_text(encoding="utf-8")
        data = json.loads(text[len("window.FORM = "):].rstrip().rstrip(";"))
        wanted = {(code[r["unit"]][rater], video_of[(rater, r["unit"], r["path"])], r["qid"]) for r in look}
        units_out = []
        for u in data["units"]:
            videos = []
            for v in u["videos"]:
                qs = [q for q in v["questions"] if (u["unit"], v["video"], q["qid"]) in wanted]
                if qs:
                    videos.append({**v, "questions": qs})
            if videos:
                units_out.append({**u, "videos": videos})
        asked = sum(len(v["questions"]) for u in units_out for v in u["videos"])
        if asked != len(look):
            raise SystemExit(f"{rater}: {asked} questions, {len(look)} expected")
        body = {"round": "d273second", "rater": rater, "units": units_out}
        body["form_id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]
        (folder / "second_look_data.js").write_text("window.FORM = " + json.dumps(body, ensure_ascii=False) + ";\n", encoding="utf-8")
        page = (ROOT / "pipeline/judge/rater_form.html").read_text(encoding="utf-8")
        for old, new in (('<script src="data.js"></script>', '<script src="second_look_data.js"></script>'),
                         ("<h2>Welcome</h2>", "<h2>Second look</h2>"),
                         ("You answer short questions about each video. No scores, no hurry.",
                          "You see only some questions from your rating, and no earlier answer. Look again and answer "
                          "what you see now. Same rules. No hurry.")):
            if page.count(old) != 1:
                raise SystemExit(f"form text changed: {old}")
            page = page.replace(old, new)
        (folder / "second_look.html").write_text(page, encoding="utf-8")
        print(f"{rater}: {folder / 'second_look.html'}: {len(units_out)} units, "
              f"{sum(len(u['videos']) for u in units_out)} videos, {asked} questions, form {body['form_id']}")


def visual_differs(a, b):
    return a["kind"] == "visual" and a["answer"] != b["answer"]


def set_reference(units, ratings, out):
    """Reference label (design 4.3): the single rater's answers; on the overlap the second-look answers, and the
    short call's decisions (`call_decisions.json`, {"<unit>|<path>|<qid>": answer}) where they still differ.
    Stops, with counts only, while a second look is missing or a question is still open."""
    videos = {r: json.loads((JV / "forms" / f"{f}.key.json").read_text(encoding="utf-8"))["videos"] for r, f in FORMS.items()}
    second = {}
    for rater, form in FORMS.items():
        text = (JV / "forms" / form / "second_look_data.js").read_text(encoding="utf-8")
        data = json.loads(text[len("window.FORM = "):].rstrip().rstrip(";"))
        asked = {(u["unit"], v["video"], q["qid"]) for u in data["units"] for v in u["videos"] for q in v["questions"]}
        got = {}
        for path in sorted(ratings.glob(f"videogear_d273second_{rater}_*.csv")):  # later export wins
            with open(path, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    if r["form_id"] != data["form_id"]:
                        raise SystemExit(f"{path.name}: form {r['form_id']} is not {data['form_id']}")
                    if r["answer"].strip():
                        got[(r["unit"], r["video"], r["qid"])] = r["answer"]
        if set(got) != asked:
            raise SystemExit(f"second look of {rater}: {len(set(got) & asked)} of {len(asked)} answered")
        second[rater] = got
    decisions_file = (REF_OUT if VARIANT else out) / "call_decisions.json"
    decisions = json.loads(decisions_file.read_text(encoding="utf-8")) if decisions_file.exists() else {}
    for path in sorted(ratings.glob("videogear_d273call_*.csv")):  # export of the call page; later export wins
        with open(path, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r["answer"].strip():
                    v = videos["curator_A"][f"{r['unit']}/{r['video']}"]
                    decisions[f"{v['model']}|{v['item']}|{v['path_key']}|{r['qid']}"] = r["answer"]
    still, used = [], set()
    for u in units:
        u["first"] = u["human"]
        if len(u["raters"]) == 1:
            u["human"] = {**u["human"], "reference": u["human"][u["raters"][0]]}
            continue
        now = {}
        for rater in FORMS:
            now[rater] = json.loads(json.dumps(u["human"][rater]))
            for code_video, v in videos[rater].items():
                code, video = code_video.split("/")
                if f"{v['model']}|{v['item']}" == u["unit"]:
                    for qid in now[rater][v["path_key"]]:
                        if (code, video, qid) in second[rater]:
                            now[rater][v["path_key"]][qid] = second[rater][(code, video, qid)]
        maps = {r: yes_map(u["record"], now[r]) for r in FORMS}
        ref = json.loads(json.dumps(now["curator_A"]))  # two "not yes" answers give the same score; asserted below
        settled = {}
        for k, a in maps["curator_A"].items():
            b = maps["curator_B"][k]
            if a["ok"] != b["ok"] or visual_differs(a, b):
                name = f"{u['unit']}|{k[0]}|{k[1]}"
                if name in decisions:
                    ref[k[0]][k[1]] = decisions[name]
                    settled[k] = decisions[name]
                    used.add(name)
                else:
                    text = {q["qid"]: q["text"] for q in rv.questions(u["record"], k[0])}[k[1]]
                    still.append({"name": name, "codes": u["codes"], "question": text, "curator_A": a["answer"], "curator_B": b["answer"]})
        u["human"] = {**u["human"], "reference": ref}
        u["now"] = now
    if still:
        out.mkdir(parents=True, exist_ok=True)
        lines = [f"# Short call: {len(still)} questions still differ after the second look", "",
                 "Write each decision in `call_decisions.json`; the curators decide, agents never do.", ""]
        lines += [f"- `{s['name']}` (curator_A {s['codes']['curator_A']}, curator_B {s['codes']['curator_B']}): {s['question']} "
                  f"curator_A: {s['curator_A']}; curator_B: {s['curator_B']}" for s in still]
        (out / "call_list.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (out / "call_list.json").write_text(json.dumps(still, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        raise SystemExit(f"{len(still)} questions still differ: {out / 'call_list.md'}")
    unknown = set(decisions) - used
    if unknown:
        raise SystemExit(f"call decisions that match no open question: {sorted(unknown)[:5]}")
    return len(decisions)


def call_page():
    """The short call (design 4.3): each open question once, on curator_A's copy of the media, with both second-look
    answers and no judge answer. Answers are the curators' decisions; `final` reads the export from the ratings folder."""
    still = {s["name"]: s for s in json.loads((OUT / "call_list.json").read_text(encoding="utf-8"))}
    form = FORMS["curator_A"]
    key = json.loads((JV / "forms" / f"{form}.key.json").read_text(encoding="utf-8"))["videos"]
    folder = JV / "forms" / form
    data = json.loads((folder / "data.js").read_text(encoding="utf-8")[len("window.FORM = "):].rstrip().rstrip(";"))
    units_out, asked = [], 0
    for u in data["units"]:
        videos = []
        for v in u["videos"]:
            k = key[f"{u['unit']}/{v['video']}"]
            qs = []
            for q in v["questions"]:
                s = still.get(f"{k['model']}|{k['item']}|{k['path_key']}|{q['qid']}")
                if s:
                    qs.append({**q, "text": f"{q['text']} [curator_A: {s['curator_A']}; curator_B: {s['curator_B']}]"})
            if qs:
                videos.append({**v, "questions": qs})
                asked += len(qs)
        if videos:
            units_out.append({**u, "videos": videos})
    if asked != len(still):
        raise SystemExit(f"{asked} questions on the page, {len(still)} open")
    body = {"round": "d273call", "rater": "curators", "units": units_out}
    body["form_id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]
    (folder / "call_data.js").write_text("window.FORM = " + json.dumps(body, ensure_ascii=False) + ";\n", encoding="utf-8")
    page = (ROOT / "pipeline/judge/rater_form.html").read_text(encoding="utf-8")
    for old, new in (('<script src="data.js"></script>', '<script src="call_data.js"></script>'),
                     ("<h2>Welcome</h2>", "<h2>Short call</h2>"),
                     ("You answer short questions about each video. No scores, no hurry.",
                      "curator_A and curator_B decide together. Each question shows both second-look answers in brackets. "
                      "Pick the answer you both accept for what the video shows.")):
        if page.count(old) != 1:
            raise SystemExit(f"form text changed: {old}")
        page = page.replace(old, new)
    (folder / "call.html").write_text(page, encoding="utf-8")
    print(f"{folder / 'call.html'}: {len(units_out)} units, {sum(len(u['videos']) for u in units_out)} videos, {asked} questions, form {body['form_id']}")


def controls_rates():
    """Judge on the controls (design 4.10, D298): must-fail controls that pass, real clips that pass."""
    controls = json.loads((ROOT / "pipeline/configs/judge_v2/controls_v2.json").read_text(encoding="utf-8"))["controls"]
    res = JV / "results" / CONTROL_RUN
    rows = []
    for c in controls:
        rec = rv.load(ROOT / f"pipeline/configs/rule_records_v2/{c['record_batch']}.json")[c["item"]]
        sub = "controls_R01" if c["record_batch"] == "R01_development" else "controls_C01"
        answers = {k: json.loads((res / sub / f"control__{c['control_id']}__{k}.json").read_text(encoding="utf-8"))["answers"]
                   for k in c["paths"]}
        m = yes_map(rec, answers)
        rows.append({"id": c["control_id"], "type": c["type"], "expected": c["expected"], "success": s2.score(rec, answers)["success"],
                     **{s: all(x["ok"] for x in m.values() if x["score"] == s) for s in SCORES}})
    must_fail = [r for r in rows if r["expected"] in ("fail", "not_pass", "undecided_or_fail")]
    real = [r for r in rows if r["type"] in ("real_clip", "real_both_orders")]
    noise = [r for r in rows if r["type"] == "noise"]
    rate = lambda group, k: {"yes": sum(bool(r[k]) for r in group), "n": len(group)}  # noqa: E731
    return {"success": {"false_pass": rate(must_fail, "success"), "real_pass": rate(real, "success")},
            **{s: {"false_pass": rate(must_fail, "success"), "real_pass": rate(real, "success")} for s in ("law", "operation")},
            **{s: {"false_pass": rate(noise, s), "real_pass": rate(real, s)} for s in ("scene", "visual")},
            "as_expected": sum(r["success"] == (r["expected"] == "pass") for r in rows if r["expected"] != "pass_allowed"),
            "checked": sum(r["expected"] != "pass_allowed" for r in rows)}


def gate(name, qs, controls, bar=0.75):
    """G5 for one score or question type (design 4.10; reading: D298). `bar`: sensitivity and specificity bar, 0.75
    (D313, D324)."""
    over = [r for r in qs if "curator_A" in r and "curator_B" in r]
    rr = share(over, "curator_A", "curator_B")
    jr = share(over, "judge", "reference")
    apart = sum(share(over, "judge", x) for x in FORMS) / len(FORMS)
    sens, spec = boot(qs, lambda s: conditional(s, "judge", "reference", True)), boot(qs, lambda s: conditional(s, "judge", "reference", False))
    yes, no = [r for r in qs if r["reference"]], [r for r in qs if not r["reference"]]
    count = lambda rows: {"questions": len(rows), "units": len({r["unit"] for r in rows}), "items": len({r["item"] for r in rows})}  # noqa: E731
    enough = all(c["units"] >= 10 and c["items"] >= 5 for c in (count(yes), count(no)))
    # whole numbers, not floats: -16/320 is exactly -5 points and passes, but the float difference is -0.05000000000000004
    gap = sum(r["judge"] == r["reference"] for r in over) - sum(r["curator_A"] == r["curator_B"] for r in over)
    matched_ci = boot(over, lambda s: share(s, "judge", "reference") - share(s, "curator_A", "curator_B")) if over else None
    tests = {"matched": 20 * gap >= -len(over) if over else None,
             "sensitivity": sens["value"] is not None and sens["value"] >= bar,
             "specificity": spec["value"] is not None and spec["value"] >= bar}
    if controls:
        tests["false_pass"] = controls["false_pass"]["yes"] / controls["false_pass"]["n"] <= 0.10
        tests["real_pass"] = controls["real_pass"]["yes"] / controls["real_pass"]["n"] >= 0.80
    status = "unvalidated" if not enough or not over else "judge-primary" if all(tests.values()) else "human-primary"
    return {"name": name, "status": status, "tests": tests, "rater_rater": round(rr, 4) if over else None,
            "judge_reference": round(jr, 4) if over else None, "matched_difference": round(jr - rr, 4) if over else None,
            "matched_ci": matched_ci["ci"] if over else None, "matched_counts": {"questions": len(over), "gap": gap},
            "judge_each_rater_mean_minus_rater_rater": round(apart - rr, 4) if over else None,
            "sensitivity": sens, "specificity": spec, "reference_yes": count(yes), "reference_no": count(no), "controls": controls}


def raowu(rows, reps=2000):
    """Rao-Wu replicate weights inside each task-law cell (N = 29), as `simulate_sample.py`. Returns (replicates, weights, cells)."""
    import numpy as np
    cell = [(r["task"], r["law"]) for r in rows]
    w0 = np.array([r["weight"] for r in rows])
    rng = np.random.default_rng(20261026)
    w = np.empty((reps, len(rows)))
    for c in sorted(set(cell)):  # a set's order changes per run, and the draws with it
        idx = [i for i, x in enumerate(cell) if x == c]
        n = len(idx)
        lam = np.sqrt(1 - n / 29)
        draw = rng.multinomial(n - 1, [1 / n] * n, size=reps)
        w[:, idx] = w0[idx] * (1 - lam + lam * n / (n - 1) * draw)
    return w, w0, cell


def weighted(unit_rows, reps=2000):
    """Descriptive rates (design 4.6, plan section 4): Hajek human rate and human-corrected judge rate, Rao-Wu
    replicates inside each task-law cell (N = 29), t-form intervals, as `simulate_sample.py`. The judge census is fixed."""
    import numpy as np
    from scipy.stats import t as student_t
    census = defaultdict(list)
    for folder in JUDGE_RESULTS.iterdir():
        f = folder / "scores.json"
        if folder.is_dir() and f.exists():
            for i in json.loads(f.read_text(encoding="utf-8"))["items"]:
                if i["batch"] != "R01_development" and not i["technical_error"]:
                    census[("task", i["task"])].append(i["success"])
                    census[("law", i["law"])].append(i["success"])
                    census[("all", "all")].append(i["success"])
    rows = sorted(unit_rows, key=lambda r: r["unit"])
    h = np.array([float(r["reference"]) for r in rows])
    j = np.array([float(r["judge"]) for r in rows])
    w, w0, cell = raowu(rows, reps)
    out = {}
    for (kind, name), values in sorted(census.items()):
        g = np.array([kind == "all" or r[kind] == name for r in rows])
        df = g.sum() - len({c for c, x in zip(cell, g) if x})
        tq = student_t.ppf(0.975, df)
        est = (w[:, g] * h[g]).sum(1) / w[:, g].sum(1)
        point = float((w0[g] * h[g]).sum() / w0[g].sum())
        half = float(tq * est.std(ddof=1))
        p = sum(values) / len(values)
        item = {"judge_census": round(p, 4), "human_weighted": round(point, 4),
                "human_ci": [round(max(0, point - half), 4), round(min(1, point + half), 4)],
                "units": int(g.sum()), "human_yes": int(h[g].sum())}
        if 0 < h[g].sum() < g.sum() and (1 - h[g]).sum() > 0:
            q1 = float((w0[g] * h[g] * j[g]).sum() / (w0[g] * h[g]).sum())
            q0 = float((w0[g] * (1 - h[g]) * (1 - j[g])).sum() / (w0[g] * (1 - h[g])).sum())
            if q0 + q1 > 1:  # at or below 1 the judge carries no signal in this cell and the correction has no meaning
                item["corrected_judge"] = round(float(np.clip((p + q0 - 1) / (q0 + q1 - 1), 0, 1)), 4)
                item["q1"], item["q0"] = round(q1, 4), round(q0, 4)
        out[f"{kind}|{name}"] = item
    return out


def final(units, ratings, out):
    decided = set_reference(units, ratings, out)
    unit_rows, q_rows = build_rows(units)
    both = [r for r in unit_rows if len(r["raters"]) == 2]
    ctl = controls_rates()
    doc = {"status": "after the second look; reference label of design 4.3", "call_decisions": decided, "units": len(unit_rows),
           "controls": ctl,
           "g5_by_score": {s: gate(s, [r for r in q_rows if r["score"] == s], ctl[s]) for s in SCORES},
           "by_question_type": {k: gate(k, [r for r in q_rows if r["kind"] == k], None) for k in sorted({r["kind"] for r in q_rows})},
           "weighted": weighted(unit_rows)}
    table = {}
    for s in SCORES:
        pairs = [(r["judge_scores"][s], r["reference_scores"][s]) for r in unit_rows
                 if r["judge_scores"][s] is not None and r["reference_scores"][s] is not None]
        rr = [(r["curator_A_scores"][s], r["curator_B_scores"][s]) for r in both
              if r["curator_A_scores"][s] is not None and r["curator_B_scores"][s] is not None]
        table[s] = {"judge_human_exact": round(sum(a == b for a, b in pairs) / len(pairs), 4), "judge_human_rho": round(spearman(*zip(*map(list, pairs))), 4),
                    "human_human_exact": round(sum(a == b for a, b in rr) / len(rr), 4),
                    "human_human_alpha": round(alpha_interval(*map(list, zip(*rr))), 4), "g5": doc["g5_by_score"][s]["status"],
                    "mean_absolute_difference": round(sum(abs((a - 1) / 4 - (b - 1) / 4) for a, b in pairs) / len(pairs), 4),
                    "mean_judge": round(sum((a - 1) / 4 for a, _ in pairs) / len(pairs), 4), "mean_human": round(sum((b - 1) / 4 for _, b in pairs) / len(pairs), 4)}
    table["overall"] = {"judge_human_rho": round(spearman([r["judge_overall"] for r in unit_rows], [r["reference_overall"] for r in unit_rows]), 4),
                        "human_human_alpha": round(alpha_interval([r["curator_A_overall"] for r in both], [r["curator_B_overall"] for r in both]), 4)}
    table["success"] = {"judge_human_agreement": round(share(unit_rows, "judge", "reference"), 4),
                        "human_human_agreement": round(share(both, "curator_A", "curator_B"), 4),
                        "human_human_kappa": round(kappa(both, "curator_A", "curator_B"), 4)}
    doc["table_agreement"] = table
    doc["success_judge"] = agreement(unit_rows, "judge", "reference")
    doc["success_baseline"] = agreement(unit_rows, "dq", "reference")
    doc["baseline_comparison"] = {
        "judge_minus_baseline_agreement": boot(unit_rows, lambda s: share(s, "judge", "reference") - share(s, "dq", "reference")),
        "judge_minus_baseline_kappa": boot(unit_rows, lambda s: kappa(s, "judge", "reference") - kappa(s, "dq", "reference")),
        "baseline_auroc": boot(unit_rows, lambda s: auroc(s, "dq_score", "reference")),
        "judge_overall_auroc": boot(unit_rows, lambda s: auroc(s, "judge_overall", "reference")),
        "always_fail_agreement": round(sum(not r["reference"] for r in unit_rows) / len(unit_rows), 4)}
    doc["by_law"] = {l: agreement([r for r in unit_rows if r["law"] == l], "judge", "reference") for l in sorted({r["law"] for r in unit_rows})}
    doc["by_task"] = {t: agreement([r for r in unit_rows if r["task"] == t], "judge", "reference") for t in sorted({r["task"] for r in unit_rows})}
    out.mkdir(parents=True, exist_ok=True)
    (out / "final.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"written: {out / 'final.json'}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("check", "report", "second", "final", "call"):
        sys.exit(__doc__)
    units, problems, defects = load()
    print(f"{len(units)} units; rated by curator_A {sum('curator_A' in u['human'] for u in units)}, "
          f"by curator_B {sum('curator_B' in u['human'] for u in units)}, by both {sum(len(u['human']) == 2 for u in units)}; "
          f"{len(problems)} problems; {len(defects)} videos marked as record defect")
    print("\n".join(problems[:40]))
    if sys.argv[1] == "report":
        if problems:
            raise SystemExit("fix the problems first")
        report(units)
        print(f"written: {OUT / 'first_look.json'}")
    if sys.argv[1] == "second":
        if problems:
            raise SystemExit("fix the problems first")
        second_look(units)
    if sys.argv[1] == "call":
        call_page()
    if sys.argv[1] == "final":
        if problems:
            raise SystemExit("fix the problems first")
        final(units, Path(sys.argv[2]) if len(sys.argv) > 2 else RATINGS, Path(sys.argv[3]) if len(sys.argv) > 3 else OUT)
