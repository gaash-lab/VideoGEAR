"""Evaluate your own model on VideoGEAR with the judge of record.

Put one video per path in a folder, named <item id>__<path>.mp4, where <path> is `path_a` and `path_b` for the
two paired laws (Commutativity, Non-commutativity) and `single` for the other four laws:

    my_outputs/T2V-Commutativity-01__path_a.mp4
    my_outputs/T2V-Commutativity-01__path_b.mp4
    my_outputs/T2V-Inverse-01__single.mp4

Item ids, tasks, prompts and inputs are in data/intake/index.jsonl (one prompt per path in `paths`). A task is
evaluated when its 180 items all have every path; partial tasks are refused (the paper scores whole tasks).
Editing and reference tasks need the benchmark inputs first: `python get_videogear.py`.

    python evaluate_model.py plan  --model my_model --outputs my_outputs   # check the folder, write the judge plans
    python evaluate_model.py judge --model my_model                        # run the judge (GPU, see README)
    python evaluate_model.py score --model my_model                        # scores, as in the paper

Everything is written to eval/<model>/: plans/, results/, scores.json. The judge, Stage 2 (the law applied in
code) and the bootstrap intervals are the paper's own code (pipeline/judge/).
"""

import argparse
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import records_v2 as rv  # noqa: E402
import report_results as rr  # noqa: E402
import stage2_v2 as s2  # noqa: E402

RECORDS = ROOT / "pipeline/configs/rule_records_v2"
FROZEN = RECORDS / "FROZEN.json"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def benchmark():
    """item id -> (records batch, index row), for the 1,080 benchmark items (controls excluded)."""
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))["batches"]
    index = rv.load_index(ROOT / "data/intake/index.jsonl")
    return {i: (b, index[i]) for b, v in frozen.items() if b.startswith("R") for i in v["items"]}, frozen


def plan(model, outputs):
    items, frozen = benchmark()
    outputs = Path(outputs).resolve()
    by_task = defaultdict(lambda: [0, 0])  # task -> [items with every path, items in the task]
    missing = defaultdict(list)
    for item, (batch, row) in items.items():
        keys = rv.path_keys(row["law"])
        have = [k for k in keys if (outputs / f"{item}__{k}.mp4").exists()]
        by_task[row["task"]][1] += 1
        by_task[row["task"]][0] += have == keys
        if have and have != keys:
            missing[row["task"]].append(f"{item}: has {have}, needs {keys}")
    tasks = [t for t, (n, total) in by_task.items() if n == total]
    partial = {t: n for t, (n, total) in by_task.items() if 0 < n < total}
    if partial or missing:
        for t in sorted(set(partial) | set(missing)):
            print(f"{t}: {by_task[t][0]} of {by_task[t][1]} items complete; e.g. {missing[t][:3]}")
        raise SystemExit("partial tasks are not scored: add the missing videos or remove the task's videos")
    if not tasks:
        raise SystemExit(f"no complete task in {outputs}")
    folder = ROOT / "eval" / model / "plans"
    folder.mkdir(parents=True, exist_ok=True)
    calls = defaultdict(list)
    for item, (batch, row) in sorted(items.items()):
        if row["task"] not in tasks:
            continue
        inputs = []
        for a in filter(None, [row.get("source_video") if row["task"] in rv.SOURCE_TASKS else None,
                               *(row.get("reference_images") or [] if row["task"] in rv.REFERENCE_TASKS else [])]):
            p = ROOT / a["file"]
            if not p.exists():
                raise SystemExit(f"{item}: input {a['file']} is missing; run python get_videogear.py first")
            inputs.append((a, p))
        source = next(({"path": str(p), "sha256": sha(p)} for a, p in inputs if a["role"] == "source"), None)
        refs = [{"slug": a["slug"], "path": str(p), "sha256": sha(p), "label": f"reference image {n + 1}"}
                for n, (a, p) in enumerate((a, p) for a, p in inputs if a["role"] != "source")]
        for key in rv.path_keys(row["law"]):
            video = outputs / f"{item}__{key}.mp4"
            calls[batch].append({"call_id": f"{model}__{item}__{key}", "model": model, "item": item, "path_key": key,
                                 "task": row["task"], "video": str(video), "video_sha256": sha(video),
                                 "source": source, "references": refs})
    for batch, cs in calls.items():
        doc = {"plan": f"{model}_{batch}", "records_batch": batch,
               "records_sha256": frozen[batch]["sha256"]["records"], "calls": cs}
        (folder / f"{batch}.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"tasks {sorted(tasks)}: {sum(map(len, calls.values()))} calls in {len(calls)} plans -> {folder}")


# The flags of the judge of record, as every one of its runs recorded them (runtime_*.json): template v6, grid frames at
# long side 896, vLLM held to a 36.36 GiB share of the GPU (0.3906 of a 93.1 GiB H100) and a stop line at 1 GiB free
# memory (the long 896 prompts grow memory outside vLLM's share). Your own flags come after these and win.
RECORD_FLAGS = ["--template", "stage1_template_v6", "--grid-side", "896", "--share-gib", "36.36", "--stop-gib", "1"]


def judge(model, extra):
    folder = ROOT / "eval" / model
    plans = sorted((folder / "plans").glob("*.json"))
    if not plans:
        raise SystemExit("no plans: run `evaluate_model.py plan` first")
    for p in plans:
        out = folder / "results" / p.stem
        cmd = [sys.executable, str(ROOT / "pipeline/judge/judge_v2.py"), "--plan", str(p),
               "--records", str(RECORDS / f"{p.stem}.json"), "--frozen", str(FROZEN), "--out", str(out),
               *RECORD_FLAGS, *extra]
        print(" ".join(cmd), flush=True)
        # As the judge of record ran: a step that stops (e.g. at the memory stop line) starts again with a fresh engine;
        # finished calls are skipped. At most 3 attempts a plan.
        for attempt in (1, 2, 3):
            if subprocess.run(cmd).returncode == 0:
                break
            print(f"{p.stem}: attempt {attempt} ended early", flush=True)
        else:
            raise SystemExit(f"{p.stem}: the judge stopped 3 times; see its output above, then run this step again")


def score(model):
    folder = ROOT / "eval" / model
    rows, problems = [], []
    for p in sorted((folder / "plans").glob("*.json")):
        recs = rv.load(RECORDS / f"{p.stem}.json")
        answers = defaultdict(dict)
        for c in json.loads(p.read_text(encoding="utf-8"))["calls"]:
            f = folder / "results" / p.stem / f"{c['call_id']}.json"
            if not f.exists():
                problems.append(f"{c['call_id']}: no judge result")
                continue
            r = json.loads(f.read_text(encoding="utf-8"))
            want = {q["qid"] for q in rv.questions(recs[c["item"]], c["path_key"])}
            ok = r["status"] == "complete" and set(r["answers"] or {}) == want
            if r["status"] == "complete" and not ok:
                problems.append(f"{c['call_id']}: question set differs from the record")
            answers[c["item"]][c["path_key"]] = r["answers"] if ok else None
        for item, ans in answers.items():
            rec = recs[item]
            rows.append({"item": item, "batch": p.stem, "task": rec["task"], "law": rec["law"], "exposed": False,
                         **s2.score(rec, ans)})
    if problems:
        print("\n".join(problems[:20]))
        raise SystemExit(f"{len(problems)} calls are not done: run `evaluate_model.py judge` again")
    doc = {"model": model, "stage2": s2.VERSION, "tables": rr.tables(rows), "items": rows}
    doc["tables"].pop("benchmark_without_exposed")
    (folder / "scores.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    t = doc["tables"]["benchmark"]["total"]
    print(f"{model}: {t['items']} items | Overall {t['overall']} {t['overall_ci']} | Success {t['success']} "
          f"{t['success_ci']} | Law {t['law']} | Operation {t['operation']} -> {folder / 'scores.json'}")
    return doc


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("plan", "judge", "score"))
    ap.add_argument("--model", required=True, help="a name for your model (letters, digits, _ and -)")
    ap.add_argument("--outputs", help="folder of <item id>__<path>.mp4 files (step plan)")
    args, extra = ap.parse_known_args()  # extra arguments go to judge_v2.py (step judge)
    if not all(ch.isalnum() or ch in "_-" for ch in args.model):
        raise SystemExit("--model: use letters, digits, _ and - only")
    if args.step == "plan":
        if not args.outputs:
            raise SystemExit("--outputs is required for step plan")
        plan(args.model, args.outputs)
    elif args.step == "judge":
        judge(args.model, extra)
    else:
        score(args.model)
