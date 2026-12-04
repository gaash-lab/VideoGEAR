#!/usr/bin/env python3
"""Direct-question baseline (design 4.9, D278) on the judge host, in the VQAScore form (Lin et al.,
ECCV 2024: ask "Does this figure show '{text}'? Please answer yes or no." and read the answer
likelihood, not a generated choice). Same frozen judge, engine and frames as `judge_v2.py`; per path the
judge sees the frames, the source and the references in the Stage 1 order, then one question with the
path's prompt. One output token, greedy, no JSON constraint; the result keeps the log probabilities of
"Yes", "No", "yes" and "no" at that token (raw log probabilities of the full vocabulary, vLLM default
`raw_logprobs`). Scores (in `report_dq_g6.py`): VQAScore = P(Yes); pass = P(Yes) + P(yes) > P(No) + P(no);
a paired unit passes when both paths pass, and its score is the lower of its two paths.
`direct_question_v1` (a lettered choice in constrained JSON) is kept as history; it is the biased form
that VQAScore warns against.

    python direct_question.py --plan DQ_d273.json --out <result dir> [--limit N]
"""

import argparse
import json
import math
import time
from pathlib import Path

import judge_v2 as J  # sets the offline / single-process environment before vLLM loads
import frames as F

VERSION = "direct_question_v2"
WORDS = ("Yes", "No", "yes", "no")
INTRO = ("You are checking one short video. You see it as frames taken at the listed times, then its "
         "first and last frame in a larger size.")


def question(prompt):
    return f"Does this video follow the instruction \"{prompt}\"? Please answer yes or no."


def content(prompt, refs, source_times, output_times):
    """Same image order as `stage1_v2.content` (references, source frames, output frames, two stills)."""
    parts = [{"type": "text", "text": INTRO}]
    for label in refs:
        parts += [{"type": "text", "text": f"{label[0].upper()}{label[1:]}:"}, {"type": "image"}]
    if source_times is not None:
        parts.append({"type": "text", "text": "The source video, before it was edited, at these times:"})
        for t in source_times:
            parts += [{"type": "text", "text": f"[source {t:.2f} s]"}, {"type": "image"}]
        parts.append({"type": "text", "text": "The video to check (the edited video), at these times:"})
    else:
        parts.append({"type": "text", "text": "The video to check, at these times:"})
    for t in output_times:
        parts += [{"type": "text", "text": f"[{t:.2f} s]"}, {"type": "image"}]
    parts += [{"type": "text", "text": "First frame of the video to check, larger:"}, {"type": "image"},
              {"type": "text", "text": "Last frame of the video to check, larger:"}, {"type": "image"},
              {"type": "text", "text": question(prompt)}]
    return parts


def word_ids(tokenizer):
    ids = {w: tokenizer.encode(w, add_special_tokens=False) for w in WORDS}
    bad = {w: i for w, i in ids.items() if len(i) != 1}
    if bad:
        raise SystemExit(f"answer words are not single tokens: {bad}")
    return {w: i[0] for w, i in ids.items()}


def generate(judge, parts, images, ids):
    from vllm import SamplingParams

    prompt = judge.processor.apply_chat_template([{"role": "user", "content": parts}], tokenize=False,
                                                 add_generation_prompt=True, **judge.template_kwargs)
    params = SamplingParams(temperature=0.0, max_tokens=1, seed=0, logprobs=len(ids),
                            logprob_token_ids=list(ids.values()))  # vLLM 0.31: logprobs must equal the id count
    out = judge.llm.generate({"prompt": prompt, "multi_modal_data": {"image": images}}, params, use_tqdm=False)[0]
    o = out.outputs[0]
    step = o.logprobs[0]
    logprobs = {w: step[i].logprob for w, i in ids.items()}
    return o.text, len(out.prompt_token_ids or []), logprobs


def run_call(judge, call, out_dir, ids):
    path = out_dir / f"{call['call_id']}.json"
    if path.exists() and json.loads(path.read_text())["status"] in ("complete", "technical_error"):
        return None
    started = time.monotonic()
    J.check_file(call["video"], call["video_sha256"])
    images, manifest, info, times = F.sample_output(call["video"])
    source_images, source_manifest, source_times = [], [], None
    if call["source"]:
        J.check_file(call["source"]["path"], call["source"]["sha256"])
        source_images, source_manifest, _ = F.sample_source(call["source"]["path"], times)
        source_times = [m["time_s"] for m in source_manifest]
    ref_images, ref_manifest = [], []
    for ref in call["references"]:
        J.check_file(ref["path"], ref["sha256"])
        rgb, entry = F.load_reference(ref["path"], ref["label"])
        ref_images.append(rgb)
        ref_manifest.append({**entry, "slug": ref["slug"]})
    pil = [F.to_pil(x) for x in ref_images + source_images + images]
    J.check_ram()
    parts = content(call["prompt"], [r["label"] for r in call["references"]], source_times, times)
    assert sum(p["type"] == "image" for p in parts) == len(pil), call["call_id"]
    t0 = time.monotonic()
    try:
        text, prompt_tokens, logprobs = generate(judge, parts, pil, ids)
        p = {w: math.exp(v) for w, v in logprobs.items()}
        answers = {"text": text, "logprobs": logprobs, "p_yes": p["Yes"],
                   "pass": p["Yes"] + p["yes"] > p["No"] + p["no"]}
        status, error = "complete", None
    except ValueError as exc:  # a prompt longer than max_model_len
        answers, prompt_tokens, status, error = None, None, "technical_error", str(exc)[:300]
    result = {"call": call, "status": status, "finished_at_utc": J.utc(), "template": VERSION,
              "question": question(call["prompt"]), "thinking": judge.template_kwargs, "frames": F.protocol(),
              "inputs": {"output": {**info, "images": manifest}, "source": source_manifest, "references": ref_manifest},
              "prompt_tokens": prompt_tokens, "answers": answers, "error": error,
              "seconds": {"judge": round(time.monotonic() - t0, 2), "total": round(time.monotonic() - started, 2)}}
    J.write_json(path, result)
    if judge.free_gib() < J.STOP_GIB:
        raise SystemExit(f"free GPU memory below the {J.STOP_GIB} GiB stop line")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--grid-side", type=int, default=F.GRID_SIDE)  # D302: long side of the grid frames; recorded by F.protocol()
    parser.add_argument("--share-gib", type=float)  # D302: vLLM share on a whole H100 (as judge_v2.py, D260)
    parser.add_argument("--stop-gib", type=float, default=J.RESERVE_GIB)  # D302: free GPU memory under which the run stops
    args = parser.parse_args()
    F.GRID_SIDE = args.grid_side
    J.STOP_GIB = args.stop_gib
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    judge = J.Judge(share_gib=args.share_gib)
    judge.template = VERSION  # runtime_record reads it (judge_v2 sets it from --template since D283)
    ids = word_ids(judge.processor.tokenizer)
    J.write_json(out_dir / f"runtime_{int(time.time())}.json",
                 {**J.runtime_record(judge, argparse.Namespace(records=args.plan, plan=args.plan)),
                  "template": VERSION, "runner": "direct_question.py", "runner_sha256": F.file_sha(__file__),
                  "answer_token_ids": ids, "sampling": {"temperature": 0.0, "max_tokens": 1, "seed": 0,
                                                        "logprobs": "raw_logprobs of the answer word tokens"}})
    for n, call in enumerate(plan["calls"][: args.limit or None], 1):
        result = run_call(judge, call, out_dir, ids)
        print(json.dumps({"n": n, "call": call["call_id"], "skipped": result is None,
                          **({"status": result["status"], "answer": result["answers"],
                              "seconds": result["seconds"]["total"]} if result else {})}), flush=True)


if __name__ == "__main__":
    main()
