#!/usr/bin/env python3
"""Score the known-pass round (D326 (b)): 13 items, 18 paths, judged with their frozen records in the record
condition (round knownpass_g896_20261117; the two TVE Commutativity items in round knownpass_g896_20261123). Expected verdict for every item: Success (Stage 2, D248).

The curators confirm every video by eye before any number is used (D326 (b)): the check form
`artifacts/judge_v2/known_pass/check_form.html` (known_pass_form.py) exports `known_pass_check_<rater>_<time>.csv` into
`artifacts/judge_v2/known_pass/checks/` (a later export wins). --score needs both raters' exports, every video answered;
an item counts as a known pass only if both answer "yes" for every path; the others are listed with the curators' notes
and stay out of the count (the curators decide on them). The default run only checks the inputs and prints no score.
From the project root:

    python -B -X utf8 pipeline/judge/known_pass_score.py           # checks only: records, plans, hashes, condition
    python -B -X utf8 pipeline/judge/known_pass_score.py --score   # after the curators' confirmation: writes
                                                                   # artifacts/judge_v2/analysis/known_pass_g896.json
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

RES = ROOT / "artifacts/judge_v2/results/knownpass_g896_20261117"
# dropped after the curators' check of 2026-11-23 (D326 addendum (b3)): their prompts ask a square to match a 3:2 photo in
# size, which no video meets; videos, plans and results in artifacts/judge_v2/known_pass/superseded_20261123/. Their rows
# in the curators' exports are skipped.
DROPPED = {"RVE-Commutativity-10", "RVE-LWW-20"}
# Commutativity is covered by two TVE items built on 2026-11-23 (TVE-Commutativity-25, -27; plan KP_R18_C_TVE), judged
# in the same condition (whole H100 GPU-15e893c7, now in highq 14007) as round knownpass_g896_20261123
ROUND_OF = {"R18_C_TVE": ROOT / "artifacts/judge_v2/results/knownpass_g896_20261123"}
TABLE = ROOT / "pipeline/configs/judge_v2/known_pass.json"
CALLS = ROOT / "pipeline/configs/judge_v2/calls"
OUT = ROOT / "artifacts/judge_v2/analysis/known_pass_g896.json"
CHECKS = ROOT / "artifacts/judge_v2/known_pass/checks"
RATERS = ("curator_a", "curator_b")
SHARE = 0.3906  # record condition: MIG share of 36.36 GiB on the 93.09 GiB H100 (D326 (b))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check():
    """(items, problems); items = [(item, record, {path_key: answers or None})]."""
    frozen = json.loads((ROOT / "pipeline/configs/rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))["batches"]
    table = json.loads(TABLE.read_text(encoding="utf-8"))["items"]
    problems, items, seen = [], [], set()
    for batch in sorted({t["record_batch"] for t in table}):
        rec_file = ROOT / f"pipeline/configs/rule_records_v2/{batch}.json"
        if frozen.get(batch, {}).get("sha256", {}).get("records") != sha(rec_file):
            problems.append(f"{batch}: records file differs from FROZEN.json")
        plan = json.loads((CALLS / f"KP_{batch}.json").read_text(encoding="utf-8"))
        if plan["records_sha256"] != sha(rec_file):
            problems.append(f"{batch}: plan built from other records")
        res = ROUND_OF.get(batch, RES)
        for rt in sorted((res / batch).glob("runtime_*.json")):
            r = json.loads(rt.read_text(encoding="utf-8"))
            if r["gpu_memory_utilization"] != SHARE:
                problems.append(f"{rt.name}: share {r['gpu_memory_utilization']}, not the record condition")
        recs, calls = rv.load(rec_file), {c["call_id"]: c for c in plan["calls"]}
        for t in (t for t in table if t["record_batch"] == batch):
            rec, answers = recs[t["item"]], {}
            if set(t["paths"]) != set(rv.path_keys(rec["law"])):
                problems.append(f"{t['item']}: paths differ from the law")
            for key, p in t["paths"].items():
                cid = f"known_pass__{t['item']}__{key}"
                seen.add(cid)
                c, f = calls.get(cid), res / batch / f"{cid}.json"
                if c is None or not f.exists():
                    problems.append(f"{cid}: no plan entry or no result")
                    answers[key] = None
                    continue
                r = json.loads(f.read_text(encoding="utf-8"))
                want = {q["qid"]: q for q in rv.questions(rec, key)}
                bad = []
                # the review package ships no videos (they are drawn on Pexels sources, D129/D130): rebuild them with
                # known_pass.py after get_videogear.py; without the file, table, plan and result must still agree
                v = ROOT / p["file"]
                if not (p["sha256"] == c["video_sha256"] == r["call"]["video_sha256"] == (sha(v) if v.exists() else p["sha256"])):
                    bad.append("video hash differs (table, plan, result, file)")
                if r["template"] != "stage1_template_v6" or r["thinking"] != {"enable_thinking": False}:
                    bad.append("template or thinking differs from the judge of record")
                if r["frames"]["step_s"] != 0.25 or r["frames"]["grid_long_side"] != 896:
                    bad.append("frames differ from the record condition (4 fps, grid 896)")
                if r["status"] != "complete" or set(r["answers"]) != set(want):
                    bad.append(f"status {r['status']} or question set differs from the record")
                else:
                    bad += [f"{q}: {a!r} not an option" for q, a in r["answers"].items() if a not in want[q]["options"]]
                problems += [f"{cid}: {x}" for x in bad]
                answers[key] = None if bad else r["answers"]
            items.append((t["item"], rec, answers))
    extra = {f.stem for r in {RES, *ROUND_OF.values()} for f in r.glob("*/known_pass__*.json")} - seen
    problems += [f"{x}: result not in the table" for x in sorted(extra)]
    return items, problems


def owner_check():
    """({(item, path): {rater: (answer, note)}}, problems) from the check-form exports."""
    import csv
    table = json.loads(TABLE.read_text(encoding="utf-8"))["items"]
    want = {(t["item"], k) for t in table for k in t["paths"]}
    got, problems = {}, []
    for rater in RATERS:
        files = sorted(CHECKS.glob(f"known_pass_check_{rater}_*.csv"))
        if not files:
            problems.append(f"owner check: no export of {rater} in {CHECKS}")
            continue
        mine = {}
        for f in files:
            with open(f, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    k = (r["item"], r["path"])
                    if r["item"] in DROPPED:
                        continue
                    if r["rater"] != rater:
                        problems.append(f"{f.name}: rater {r['rater']!r} in a file of {rater}")
                    if k not in want:
                        problems.append(f"{f.name}: {k} is not a known-pass video")
                    elif r["answer"] not in ("", "yes", "no", "not sure"):
                        problems.append(f"{f.name}: {k} answer {r['answer']!r}")
                    elif r["answer"]:
                        mine[k] = (r["answer"], r["note"].strip())
        problems += [f"owner check: {rater} has not answered {k}" for k in sorted(want - set(mine))]
        for k, v in mine.items():
            got.setdefault(k, {})[rater] = v
    return got, problems


def main():
    items, problems = check()
    print(f"{len(items)} items, {sum(len(a) for _, _, a in items)} paths, problems: {len(problems)}")
    for p in problems:
        print("  ", p)
    if problems or "--score" not in sys.argv:
        print("checks only, no score printed (curators confirm every video first, D326 (b))")
        return 1 if problems else 0
    curators, owner_problems = owner_check()
    if owner_problems:
        for p in owner_problems:
            print("  ", p)
        print("no score: the curators' check is not complete")
        return 1
    rows = []
    for item, rec, answers in items:
        s = s2.score(rec, answers)
        check_ = {k: curators[(item, k)] for k in answers}
        rows.append({"item": item, "law": rec["law"], "task": rec["task"], "success": s["success"],
                     "curators_confirmed": all(a == "yes" for v in check_.values() for a, _ in v.values()),
                     "owner_check": {k: {r: {"answer": a, "note": n} for r, (a, n) in v.items()} for k, v in check_.items()},
                     "reported": s["reported"], "not_yes": {k: v["not_yes"] for k, v in s["paths"].items()}})
    ok = [r for r in rows if r["curators_confirmed"]]
    out = {"round": RES.name, "expected": "Success for every item", "stage2_sha256": sha(ROOT / "pipeline/judge/stage2_v2.py"),
           "confirmed_items": len(ok), "success": sum(r["success"] for r in ok), "items": len(rows),
           "not_confirmed": [r["item"] for r in rows if not r["curators_confirmed"]],
           "note": "success counts only items both curators confirmed on every path; not_confirmed items wait for the curators",
           "rows": rows}
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Success {out['success']} of {out['confirmed_items']} owner-confirmed items ({out['items']} built); "
          f"written {OUT}")
    for r in rows:
        if not r["curators_confirmed"]:
            print("   not confirmed by the curators (they decide):", r["item"], r["owner_check"])
        elif not r["success"]:
            print("   fail", r["item"], r["not_yes"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
