#!/usr/bin/env python3
"""Human check of Gemini Omni 1.2 Flash (D327 addendum (a); design of 2026-11-22: both raters rate all 71 units with a
video, 94 paths, then a short call on their disagreements; no second look). The D273 rules and code: the human verdict
comes from the same Stage 2 code as the judge's (`stage2_v2.score`), intervals are the 95 % item bootstrap of
`human_check_d273.boot` (2,000 replicates, seed 0). Judge: the judge of record on the native arm (v6, grid 896, D312;
round of `analysis/gemini_s2/native.json`). The no-video item (TVE-Commutativity-27) has no human answer; in the
"all items" rates it fails, as in the main result (D322 third addendum (c)).

    python -B -X utf8 pipeline/judge/human_check_gemini.py check  [ratings dir]            # exports complete; no result
    python -B -X utf8 pipeline/judge/human_check_gemini.py report [ratings dir] [out dir]  # first_look.json
    python -B -X utf8 pipeline/judge/human_check_gemini.py call   [ratings dir] [out dir]  # call_list + call.html
    python -B -X utf8 pipeline/judge/human_check_gemini.py final  [ratings dir] [out dir]  # reference label: final.json

Exports: `videogear_d327_<rater>_*.csv` (form), `videogear_d327call_curators_*.csv` (call page) in `artifacts/judge_v2/ratings/d327/`;
a later export wins. Out: `artifacts/judge_v2/analysis/human_check_gemini/`. Agents never answer a rating or call question.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

import report_gemini as rg  # sets JUDGE_VARIANT=g896 before report_results is read
import human_check_d273 as hc
import records_v2 as rv
import stage2_v2 as s2

ROOT = rg.ROOT
JV = ROOT / "artifacts/judge_v2"
RATINGS = JV / "ratings/d327"
OUT = JV / "analysis/human_check_gemini"
RATERS = {"curator_A": "gemini_s2_curator_a", "curator_B": "gemini_s2_curator_b"}
NO_VIDEO = {"TVE-Commutativity-27"}
TASKS = ("T2V", "SRVG", "MRVG", "TVE", "RVE", "TAE")


def form_data(folder, name="data.js"):
    text = (JV / "forms" / folder / name).read_text(encoding="utf-8")
    return json.loads(text[len("window.FORM = "):].rstrip().rstrip(";"))


def exports(pattern, form_id, ratings):
    """{(unit, video, qid): answer}, {(unit, video): defect note}; files sorted by name (= export time), later wins."""
    answers, notes = {}, {}
    for path in sorted(ratings.glob(pattern)):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r["form_id"] != form_id:
                    raise SystemExit(f"{path.name}: form {r['form_id']} is not {form_id}")
                if r["record_defect"]:
                    notes[(r["unit"], r["video"])] = r["defect_note"]
                if r["answer"].strip():
                    answers[(r["unit"], r["video"], r["qid"])] = r["answer"]
    return answers, notes


def judge_answers():
    native = json.loads((JV / "analysis/gemini_s2/native.json").read_text(encoding="utf-8"))["gemini"]
    out = {}
    for plan_file in sorted((ROOT / rg.rr.CALLS).glob("gem_s2_R*.json")):
        batch = plan_file.stem[len("gem_s2_"):]
        for c in json.loads(plan_file.read_text(encoding="utf-8"))["calls"]:
            if c["arm"] == "native":
                r = json.loads((ROOT / rg.rr.RES / native["round"] / batch / f"{c['call_id']}.json").read_text(encoding="utf-8"))
                out.setdefault(c["item"], {})[c["path_key"]] = r["answers"] if r["status"] == "complete" else None
    return out


def load(ratings):
    """{item: unit} with record, judge answers and each rater's answers; list of problems."""
    judge, records, units, problems = judge_answers(), {}, {}, []
    for rater, folder in RATERS.items():
        key = json.loads((JV / "forms" / f"{folder}.key.json").read_text(encoding="utf-8"))
        answers, notes = exports(f"videogear_d327_{rater.lower()}_*.csv", key["form_id"], ratings)
        n = 0
        for code_video, v in key["videos"].items():
            code, video = code_video.split("/")
            if v["batch"] not in records:
                records[v["batch"]] = rv.load(ROOT / f"pipeline/configs/rule_records_v2/{v['batch']}.json")
            rec = records[v["batch"]][v["item"]]
            u = units.setdefault(v["item"], {"item": v["item"], "task": rec["task"], "law": rec["law"], "record": rec,
                                             "judge": judge.get(v["item"]), "human": {}, "codes": {}, "defects": {}})
            qs = rv.questions(rec, v["path_key"])
            given = {q["qid"]: answers.get((code, video, q["qid"])) for q in qs}
            extra = {k[2] for k in answers if k[:2] == (code, video)} - set(given)
            problems += [f"{rater} {code_video} {q}: not answered" for q, a in given.items() if not a]
            problems += [f"{rater} {code_video} {q}: not a question of the record" for q in extra]
            opts = {q["qid"]: q["options"] for q in qs}
            problems += [f"{rater} {code_video} {q}: {a!r} not an option" for q, a in given.items() if a and a not in opts[q]]
            u["human"].setdefault(rater, {})[v["path_key"]] = given
            u["codes"].setdefault(rater, {})[v["path_key"]] = code_video
            if (code, video) in notes:
                u["defects"][f"{rater}|{v['path_key']}"] = notes[(code, video)]
            n += len(given)
        print(f"{rater}: {len(key['videos'])} videos, {n} questions, {len(answers)} answers, {len(notes)} defect notes")
    for u in units.values():
        if not u["judge"] or set(u["judge"]) != set(rv.path_keys(u["law"])) or None in u["judge"].values():
            problems.append(f"{u['item']}: judge answers do not cover its paths")
        if set(u["human"]) != set(RATERS):
            problems.append(f"{u['item']}: not in both forms")
    if len(units) != 71 or set(units) & NO_VIDEO:
        problems.append(f"{len(units)} units, expected 71 without {sorted(NO_VIDEO)}")
    return units, problems


def rows_of(units, who=("judge", "curator_A", "curator_B")):
    """Unit rows (success per source) and question rows (yes per source), as hc.build_rows."""
    unit_rows, q_rows = [], []
    for u in sorted(units.values(), key=lambda x: x["item"]):
        src = {"judge": u["judge"], **u["human"]}
        row = {"item": u["item"], "task": u["task"], "law": u["law"]}
        maps = {}
        for w in who:
            row[w] = s2.score(u["record"], src[w])["success"]
            maps[w] = hc.yes_map(u["record"], src[w])
        unit_rows.append(row)
        for k, m in maps[who[0]].items():
            q = {"item": u["item"], "task": u["task"], "law": u["law"], "path": k[0], "qid": k[1], "score": m["score"], "kind": m["kind"]}
            for w in who:
                q[w], q[w + "_answer"] = maps[w][k]["ok"], maps[w][k]["answer"]
            q_rows.append(q)
    return unit_rows, q_rows


def rate(rows, who):
    return hc.boot(rows, lambda s: sum(bool(r[who]) for r in s) / len(s))


def all_items_rate(rows, who, task=None):
    """Success over every subset item of the task (12; TVE 11 rated + the no-video item, a failure)."""
    mine = [r for r in rows if task is None or r["task"] == task]
    extra = len([i for i in NO_VIDEO if task is None or i.split("-")[0] == task])
    return {"items": len(mine) + extra, "yes": sum(bool(r[who]) for r in mine), "rate": round(sum(bool(r[who]) for r in mine) / (len(mine) + extra), 4)}


def signature(rec, answers):
    """Everything the reference label feeds: the Stage 2 score of the unit and the yes/no of every question."""
    m = hc.yes_map(rec, answers)
    return json.dumps(s2.score(rec, answers), sort_keys=True, default=str), tuple(sorted((k, v["ok"]) for k, v in m.items()))


def swapped(base, other, keys):
    a = json.loads(json.dumps(base))
    for p, q in keys:
        a[p][q] = other[p][q]
    return a


def disagreements(units):
    """Questions for the call: the two literal answers differ AND the difference can change a score or the yes/no of
    any question (Stage 2 compares answers across questions and paths, so one answer can flip another question).
    The D273 rule (yes/no or visual severity per question) put questions with two equal answers on the call; this
    rule never does. A difference left out is checked to change nothing whatever the call decides (all 2^k choices of
    the k called questions of the unit; above k = 10 every difference of the unit is called)."""
    out = []
    for u in sorted(units.values(), key=lambda x: x["item"]):
        rec, t, i = u["record"], u["human"]["curator_A"], u["human"]["curator_B"]
        diffs = [(p, q) for p in sorted(t) for q in sorted(t[p]) if t[p][q] != i[p][q]]
        called = {d for d in diffs if signature(rec, swapped(t, i, [d])) != signature(rec, t)
                  or signature(rec, swapped(i, t, [d])) != signature(rec, i)}
        rest = [d for d in diffs if d not in called]
        if rest:
            fixed = sorted(called)
            if len(fixed) > 10:
                called |= set(rest)
            else:
                for choice in range(2 ** len(fixed)):
                    base = swapped(t, i, [d for b, d in enumerate(fixed) if choice >> b & 1])
                    if signature(rec, base) != signature(rec, swapped(base, i, rest)):
                        called |= set(rest)
                        break
        for p, q in sorted(called):
            text = {x["qid"]: x["text"] for x in rv.questions(rec, p)}[q]
            out.append({"name": f"{u['item']}|{p}|{q}", "item": u["item"], "path": p, "qid": q,
                        "codes": {r: u["codes"][r][p] for r in RATERS}, "question": text, "curator_A": t[p][q], "curator_B": i[p][q]})
    return out


def report(units, out):
    unit_rows, q_rows = rows_of(units)
    doc = {"status": "first look: both raters apart, before the call; not the reference label", "units": len(unit_rows),
           "questions": len(q_rows),
           "success_rate": {w: rate(unit_rows, w) for w in ("judge", "curator_A", "curator_B")},
           "success_by_task": {t: {w: rate([r for r in unit_rows if r["task"] == t], w)["value"] for w in ("judge", "curator_A", "curator_B")}
                               for t in TASKS},
           "rater_vs_rater": {"success": hc.agreement(unit_rows, "curator_A", "curator_B"), "questions": hc.agreement(q_rows, "curator_A", "curator_B"),
                              "by_score": {s: hc.agreement([r for r in q_rows if r["score"] == s], "curator_A", "curator_B") for s in hc.SCORES}},
           "judge_vs_rater": {r: {"success": hc.agreement(unit_rows, "judge", r), "questions": hc.agreement(q_rows, "judge", r)} for r in RATERS},
           "for_the_call": {"questions": len(disagreements(units)),
                            "success_units_differ": sum(r["curator_A"] != r["curator_B"] for r in unit_rows)}}
    out.mkdir(parents=True, exist_ok=True)
    (out / "first_look.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"written: {out / 'first_look.json'}; {doc['for_the_call']['questions']} questions for the call")


def call_page(units, out):
    """Each disagreement once, on curator_A's copy of the media, both answers in brackets, no judge answer."""
    still = disagreements(units)
    out.mkdir(parents=True, exist_ok=True)
    (out / "call_list.json").write_text(json.dumps(still, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    want = {s["codes"]["curator_A"] + "/" + s["qid"]: s for s in still}
    data = form_data(RATERS["curator_A"])
    units_out, asked = [], 0
    for u in data["units"]:
        videos = []
        for v in u["videos"]:
            qs = [{**q, "text": f"{q['text']} [curator_A: {s['curator_A']}; curator_B: {s['curator_B']}]"}
                  for q in v["questions"] for s in [want.get(f"{u['unit']}/{v['video']}/{q['qid']}")] if s]
            if qs:
                videos.append({**v, "questions": qs})
                asked += len(qs)
        if videos:
            units_out.append({**u, "videos": videos})
    if asked != len(still):
        raise SystemExit(f"{asked} questions on the page, {len(still)} open")
    body = {"round": "d327call", "rater": "curators", "units": units_out}
    body["form_id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]
    folder = JV / "forms" / RATERS["curator_A"]
    (folder / "call_data.js").write_text("window.FORM = " + json.dumps(body, ensure_ascii=False) + ";\n", encoding="utf-8")
    page = (folder / "form.html").read_text(encoding="utf-8")
    for old, new in (('<script src="data.js"></script>', '<script src="call_data.js"></script>'),
                     ("<h2>Welcome</h2>", "<h2>Short call</h2>"),
                     ("You answer short questions about each video. No scores, no hurry.",
                      "curator_A and curator_B decide together. Each question shows both answers in brackets. "
                      "Pick the answer you both accept for what the video shows.")):
        if page.count(old) != 1:
            raise SystemExit(f"form text changed: {old}")
        page = page.replace(old, new)
    (folder / "call.html").write_text(page, encoding="utf-8")
    print(f"{folder / 'call.html'}: {len(units_out)} units, {asked} questions, form {body['form_id']}")
    return body["form_id"]


def final(units, ratings, out):
    """Reference label: the agreed answers; the call's decisions where the two differ. Stops while one is open."""
    still = disagreements(units)
    decisions = {}
    if still:
        if not (JV / "forms" / RATERS["curator_A"] / "call_data.js").exists():
            raise SystemExit(f"{len(still)} call questions open; build the call page first (`call`)")
        call = form_data(RATERS["curator_A"], "call_data.js")
        key = json.loads((JV / "forms" / f"{RATERS['curator_A']}.key.json").read_text(encoding="utf-8"))["videos"]
        got, _ = exports("videogear_d327call_curators_*.csv", call["form_id"], ratings)
        for (unit, video, qid), a in got.items():
            v = key[f"{unit}/{video}"]
            decisions[f"{v['item']}|{v['path_key']}|{qid}"] = a
    open_ = [s["name"] for s in still if s["name"] not in decisions]
    unknown = set(decisions) - {s["name"] for s in still}
    if open_ or unknown:
        raise SystemExit(f"{len(open_)} of {len(still)} call questions open; {len(unknown)} decisions match no open question")
    for u in units.values():
        ref = json.loads(json.dumps(u["human"]["curator_A"]))  # a difference not on the call changes nothing (disagreements)
        for s in still:
            if s["item"] == u["item"]:
                ref[s["path"]][s["qid"]] = decisions[s["name"]]
        u["human"]["reference"] = ref
    unit_rows, q_rows = rows_of(units, ("judge", "reference", "curator_A", "curator_B"))
    doc = {"status": "reference label: agreed answers and the curators' call decisions", "units": len(unit_rows),
           "questions": len(q_rows), "call_decisions": len(decisions),
           "success_judge_vs_reference": hc.agreement(unit_rows, "judge", "reference"),
           "success_rater_vs_rater": hc.agreement(unit_rows, "curator_A", "curator_B"),
           "questions_judge_vs_reference": {s: hc.agreement([r for r in q_rows if r["score"] == s], "judge", "reference") for s in hc.SCORES},
           "questions_rater_vs_rater": {s: hc.agreement([r for r in q_rows if r["score"] == s], "curator_A", "curator_B") for s in hc.SCORES},
           "success_answered_items": {w: rate(unit_rows, w) for w in ("judge", "reference")},
           "success_all_items": {w: all_items_rate(unit_rows, w) for w in ("judge", "reference")},
           "success_all_items_by_task": {t: {w: all_items_rate(unit_rows, w, t) for w in ("judge", "reference")} for t in TASKS},
           "judge_yes_reference_no": sum(bool(r["judge"]) and not r["reference"] for r in unit_rows),
           "judge_no_reference_yes": sum(bool(r["reference"]) and not r["judge"] for r in unit_rows),
           "unit_success": [{"item": r["item"], "task": r["task"], "law": r["law"], "judge": bool(r["judge"]),
                             "reference": bool(r["reference"])} for r in unit_rows]}
    gem = json.loads((JV / "analysis/gemini_s2/native.json").read_text(encoding="utf-8"))["gemini"]["success_all_items"]
    for t in TASKS:  # the judge column must equal the Gemini result of record (Tab. S15/S16)
        if abs(doc["success_all_items_by_task"][t]["judge"]["rate"] - gem["by_task"][t]["success"]) > 1e-4:
            raise SystemExit(f"{t}: judge Success differs from analysis/gemini_s2/native.json")
    out.mkdir(parents=True, exist_ok=True)
    (out / "final.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"written: {out / 'final.json'}")
    return doc


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("check", "report", "call", "final"):
        sys.exit(__doc__)
    ratings = Path(sys.argv[2]) if len(sys.argv) > 2 else RATINGS
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else OUT
    units, problems = load(ratings)
    print(f"{len(units)} units; {len(problems)} problems")
    print("\n".join(problems[:40]))
    if sys.argv[1] != "check":
        if problems:
            raise SystemExit("fix the problems first")
        {"report": lambda: report(units, out), "call": lambda: call_page(units, out),
         "final": lambda: final(units, ratings, out)}[sys.argv[1]]()
