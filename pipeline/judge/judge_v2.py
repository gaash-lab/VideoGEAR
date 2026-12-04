#!/usr/bin/env python3
"""Stage 1 v2 runner on the judge host (D246 section 2.1): one offline vLLM call per video.

    python judge_v2.py --plan calls.json --records R01_development.json --frozen FROZEN.json \
        --out <result dir> [--limit N] [--thinking [--effort xhigh|medium|low]] [--template NAME]

Pinned engine: one sequence at a time, VLLM_ENABLE_V1_MULTIPROCESSING=0, thinking off, greedy,
seed 0, no penalties, no prefix caching, JSON constrained to the option letters. Frames come
from `frames.py` as an image list. Every input file is hash-checked before its call. A reply
that is not valid gets one repair attempt; both attempts are kept. A call with no valid reply
(also a context overflow) is a technical error, counted apart. The run stops when free GPU
memory falls below the 8 GiB reserve. One result file per call; finished calls are skipped.
`--thinking` is the G3 Thinking arm: thinking on, the qwen3 reasoning parser (the JSON constraint
starts after the reasoning), MAX_TOKENS_THINKING; the answer is the text after the reasoning.
`--effort` is Qwen3.8's `reasoning_effort` (chat template; its default is xhigh).
`--share-gib N` fixes vLLM's share of a GPU shared with another process (D260, whole H100).
On Slurm the run also stops when the job's free RAM falls below 16 GiB (after it drops the page cache
of its own weights), so a generator beside it, which stops at 8 GiB, is not stopped by the judge.
"""

import os
import sys

# torchcodec 0.17.0 in venv129 is a CUDA 13 build (needs libnvrtc.so.13, not on gpu2); we never
# decode with it, and vLLM guards every torchcodec import with ImportError. The stub package
# raises ImportError; PYTHONPATH carries it into vLLM's subprocesses (model inspection).
STUBS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs")
sys.path.insert(0, STUBS)
os.environ["PYTHONPATH"] = os.pathsep.join([STUBS] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p])
os.environ["VLLM_ENABLE_V1_MULTIPROCESSING"] = "0"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

import frames as F  # noqa: E402
import records_v2 as rv  # noqa: E402
import stage1_v2 as s1  # noqa: E402

MODEL = os.environ.get("VIDEOGEAR_JUDGE_MODEL", "/tmp/videogear-user/judge-qwen38/model/Qwen--Qwen3.8-27B-FP8")
REVISION = "017b9c7af6b5689d5dd426a76e0bc077eb5ca20a"
RESERVE_GIB = 8.0
STOP_GIB = RESERVE_GIB  # stop line after each call; --stop-gib changes only this (D302), never vLLM's share in Judge
RAM_RESERVE_GIB = 16.0  # job RAM left free; the generator beside the judge stops at 8 (D260)
MAX_TOKENS = 1024
MAX_TOKENS_THINKING = 16384  # longest G1/round prompt 7,666 tokens; 32,768 context
ENGINE = {"max_model_len": 32768, "max_num_seqs": 1, "seed": 0, "enable_prefix_caching": False,
          "trust_remote_code": False,
          "limit_mm_per_prompt": {"image": {"count": 64, "width": 896, "height": 896}, "video": 0}}
GIB = 1024 ** 3


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def smi(*args):
    return subprocess.run(["nvidia-smi", *args], capture_output=True, text=True, timeout=30).stdout.strip()


class Health(threading.Thread):
    """GPU health every 2 s (temperature, SM clock, power, throttle reasons) during a call."""

    QUERY = "--query-gpu=temperature.gpu,clocks.sm,power.draw,clocks_throttle_reasons.active"

    def __init__(self):
        super().__init__(daemon=True)
        self.samples, self.stop = [], threading.Event()

    def run(self):
        while not self.stop.is_set():
            try:
                self.samples.append([round(time.time(), 1)] + smi(self.QUERY, "--format=csv,noheader").split(", "))
            except Exception as error:  # an unreadable sample is recorded, not hidden
                self.samples.append([round(time.time(), 1), f"unreadable: {error!r}"])
            self.stop.wait(2.0)


def ram_reserve_gib():
    """Free RAM of the whole Slurm job (all its steps, page cache included), or None off Slurm."""
    job = Path(f"/sys/fs/cgroup/memory/slurm/uid_{os.getuid()}/job_{os.environ.get('SLURM_JOB_ID')}")
    if not job.exists():
        return None
    read = lambda name: int((job / name).read_text())  # noqa: E731
    return (read("memory.limit_in_bytes") - read("memory.usage_in_bytes")) / GIB


def release_model_cache():
    for p in Path(MODEL).rglob("*.safetensors"):
        with p.open("rb") as f:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def check_ram():
    """D260: the judge shares 13206 with a generator; it stops first, above the generator's 8 GiB gate."""
    reserve = ram_reserve_gib()
    if reserve is not None and reserve < RAM_RESERVE_GIB:
        release_model_cache()
        reserve = ram_reserve_gib()
        if reserve < RAM_RESERVE_GIB:
            raise SystemExit(f"job RAM reserve {reserve:.2f} GiB is below the {RAM_RESERVE_GIB} GiB judge reserve")
    return None if reserve is None else round(reserve, 2)


class Judge:
    def __init__(self, thinking=False, effort=None, share_gib=None):
        import torch
        from transformers import AutoProcessor
        from vllm import LLM

        self.torch = torch
        self.thinking = thinking
        self.template_kwargs = {"enable_thinking": thinking, **({"reasoning_effort": effort} if thinking and effort else {})}
        self.max_tokens = MAX_TOKENS_THINKING if thinking else MAX_TOKENS
        free, total = torch.cuda.mem_get_info()
        if share_gib:
            # shared whole GPU (D260): a fixed vLLM share (36.36 GiB = the MIG share of rounds 1-4);
            # the other process keeps everything above the share plus the reserve plus 2 GiB
            self.utilization = round(share_gib * GIB / total, 4)
            need = (share_gib + RESERVE_GIB + 2.0) * GIB
        else:
            # leave the reserve plus 2 GiB outside vLLM's share: G1 measured 2.9 GiB of growth outside it
            self.utilization = round((total - (RESERVE_GIB + 2.0) * GIB) / total, 3)
            need = total * self.utilization
        if free < need:
            raise SystemExit(f"GPU not free enough: {free / GIB:.1f} of {total / GIB:.1f} GiB")
        self.processor = AutoProcessor.from_pretrained(MODEL)
        extra = {"structured_outputs_config": {"reasoning_parser": "qwen3"}} if thinking else {}
        self.llm = LLM(model=MODEL, gpu_memory_utilization=self.utilization, **ENGINE, **extra)
        self.total = total
        release_model_cache()  # the weights are on the GPU now; their file pages only fill the job's RAM

    def free_gib(self):
        return self.torch.cuda.mem_get_info()[0] / GIB

    def generate(self, parts, images, qs):
        from vllm import SamplingParams
        from vllm.sampling_params import StructuredOutputsParams

        prompt = self.processor.apply_chat_template([{"role": "user", "content": parts}], tokenize=False,
                                                    add_generation_prompt=True, **self.template_kwargs)
        params = SamplingParams(temperature=0.0, max_tokens=self.max_tokens, seed=0,
                                structured_outputs=StructuredOutputsParams(json=s1.schema(qs)))
        out = self.llm.generate({"prompt": prompt, "multi_modal_data": {"image": images}}, params,
                                use_tqdm=False)[0]
        o = out.outputs[0]
        reasoning = getattr(o, "reasoning", None) or getattr(o, "reasoning_content", None)
        return o.text, o.finish_reason, len(out.prompt_token_ids or []), len(o.token_ids), reasoning


def check_file(path, expected):
    if F.file_sha(path) != expected:
        raise SystemExit(f"input changed or missing: {path}")


def run_call(judge, call, record, out_dir):
    path = out_dir / f"{call['call_id']}.json"
    if path.exists() and json.loads(path.read_text())["status"] in ("complete", "technical_error"):
        return None
    started = time.monotonic()
    check_file(call["video"], call["video_sha256"])
    images, manifest, info, times = F.sample_output(call["video"])
    source_images, source_manifest, source_times = [], [], None
    if call["source"]:
        check_file(call["source"]["path"], call["source"]["sha256"])
        source_images, source_manifest, _ = F.sample_source(call["source"]["path"], times)
        source_times = [m["time_s"] for m in source_manifest]
    ref_images, ref_manifest = [], []
    for ref in call["references"]:
        check_file(ref["path"], ref["sha256"])
        rgb, entry = F.load_reference(ref["path"], ref["label"])
        ref_images.append(rgb)
        ref_manifest.append({**entry, "slug": ref["slug"]})
    qs = rv.questions(record, call["path_key"], {r["slug"]: r["label"] for r in call["references"]})
    pil = [F.to_pil(x) for x in ref_images + source_images + images]
    decode_s = round(time.monotonic() - started, 2)
    ram_before = check_ram()
    health = Health()
    health.start()
    free_before = judge.free_gib()
    attempts, answers, repair = [], None, None
    for attempt in range(2):
        parts = s1.content(qs, [r["label"] for r in call["references"]], source_times, times, repair, judge.template)
        if sum(p["type"] == "image" for p in parts) != len(pil):
            raise SystemExit(f"{call['call_id']}: image placeholders do not match the image list")
        t0 = time.monotonic()
        record_attempt = {"attempt": attempt}
        try:
            text, finish, prompt_tokens, output_tokens, reasoning = judge.generate(parts, pil, qs)
            record_attempt.update(raw=text, finish_reason=finish, prompt_tokens=prompt_tokens,
                                  output_tokens=output_tokens, **({"reasoning": reasoning} if reasoning else {}))
            answers = s1.parse(text.rsplit("</think>", 1)[-1] if judge.thinking else text, qs)
        except ValueError as error:  # invalid reply, or a prompt longer than max_model_len
            repair = str(error)[:300]
            record_attempt["error"] = repair
        record_attempt["seconds"] = round(time.monotonic() - t0, 2)
        attempts.append(record_attempt)
        if answers is not None:
            break
    health.stop.set()
    health.join()
    free_after = judge.free_gib()
    result = {"call": call, "status": "complete" if answers is not None else "technical_error",
              "finished_at_utc": utc(), "template": judge.template, "thinking": judge.template_kwargs, "frames": F.protocol(),
              "inputs": {"output": {**info, "images": manifest}, "source": source_manifest,
                         "references": ref_manifest},
              "questions": [{"key": k, "qid": q["qid"]} for k, q in zip(s1.keys(qs), qs)],
              "attempts": attempts, "answers": answers,
              "seconds": {"decode": decode_s, "judge": round(sum(a["seconds"] for a in attempts), 2),
                          "total": round(time.monotonic() - started, 2)},
              "gpu_free_gib": {"before": round(free_before, 2), "after": round(free_after, 2)},
              "ram_reserve_gib": {"before": ram_before, "after": ram_reserve_gib()},
              "health": health.samples}
    write_json(path, result)
    check_ram()
    if free_after < STOP_GIB:
        raise SystemExit(f"free GPU memory {free_after:.2f} GiB is below the {STOP_GIB} GiB stop line")
    return result


def runtime_record(judge, args):
    import torch
    import transformers
    import vllm

    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
    return {"started_at_utc": utc(), "host": os.uname().nodename,
            "slurm": {k: os.environ.get(k) for k in ("SLURM_JOB_ID", "SLURM_STEP_ID")},
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "nvidia_smi_L": smi("-L"), "driver": smi("--query-gpu=driver_version", "--format=csv,noheader"),
            "gpu_total_gib": round(judge.total / GIB, 2), "gpu_memory_utilization": judge.utilization,
            "versions": {"vllm": vllm.__version__, "torch": torch.__version__, "cuda": torch.version.cuda,
                         "transformers": transformers.__version__, "opencv": F.cv2.__version__},
            "model": MODEL, "revision": REVISION, "config_sha256": sha(Path(MODEL) / "config.json"),
            "chat_template_sha256": hashlib.sha256((judge.processor.chat_template or "").encode()).hexdigest(),
            "engine": ENGINE, "thinking": judge.template_kwargs,
            "sampling": {"temperature": 0.0, "max_tokens": judge.max_tokens, "seed": 0,
                                           "structured_outputs": "json schema of option letters"},
            "reserve_gib": RESERVE_GIB, "stop_gib": STOP_GIB, "template": judge.template, "frames": F.protocol(),
            "code_sha256": {name: sha(Path(__file__).parent / name) for name in
                            ("judge_v2.py", "frames.py", "records_v2.py", "stage1_v2.py",
                             "stubs/torchcodec/__init__.py")},
            "records": args.records, "records_sha256": sha(args.records), "plan": args.plan,
            "plan_sha256": sha(args.plan)}


def main():
    global STOP_GIB
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--frozen", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--thinking", action="store_true")
    parser.add_argument("--effort", choices=("xhigh", "medium", "low"))
    parser.add_argument("--share-gib", type=float)
    parser.add_argument("--template", choices=sorted(s1.TEMPLATES), default="stage1_template_v6")  # the judge of record
    parser.add_argument("--grid-side", type=int, default=F.GRID_SIDE)  # D302: long side of the grid frames; recorded by F.protocol()
    parser.add_argument("--stop-gib", type=float, default=RESERVE_GIB)  # D302: free GPU memory under which the run stops
    # Judge checks for the supplement (reviewer requests, 2026-11-16): 8 fps grid (--step 0.125) and thinking on need a
    # longer context and more images per call than the engine of record; the defaults keep the engine of record, and
    # the runtime record and F.protocol() store what was used.
    parser.add_argument("--step", type=float, default=F.STEP)
    parser.add_argument("--max-model-len", type=int, default=ENGINE["max_model_len"])
    parser.add_argument("--max-images", type=int, default=ENGINE["limit_mm_per_prompt"]["image"]["count"])
    args = parser.parse_args()
    F.GRID_SIDE = args.grid_side
    F.STEP = args.step
    ENGINE["max_model_len"] = args.max_model_len
    ENGINE["limit_mm_per_prompt"]["image"]["count"] = args.max_images
    STOP_GIB = args.stop_gib
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    frozen = json.loads(Path(args.frozen).read_text(encoding="utf-8"))["batches"][plan["records_batch"]]
    if F.file_sha(args.records) != frozen["sha256"]["records"] or plan["records_sha256"] != frozen["sha256"]["records"]:
        raise SystemExit("records file is not the frozen version")
    records = rv.load(args.records)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    calls = plan["calls"][: args.limit or None]
    judge = Judge(args.thinking, args.effort, args.share_gib)
    judge.template = args.template
    write_json(out_dir / f"runtime_{int(time.time())}.json", runtime_record(judge, args))
    for n, call in enumerate(calls, 1):
        result = run_call(judge, call, records[call["item"]], out_dir)
        if result is None:
            print(json.dumps({"n": n, "call": call["call_id"], "skipped": True}), flush=True)
            continue
        print(json.dumps({"n": n, "call": call["call_id"], "status": result["status"],
                          "prompt_tokens": result["attempts"][-1].get("prompt_tokens"),
                          "output_tokens": result["attempts"][-1].get("output_tokens"),
                          "seconds": result["seconds"], "free_gib": result["gpu_free_gib"]}), flush=True)


if __name__ == "__main__":
    main()
