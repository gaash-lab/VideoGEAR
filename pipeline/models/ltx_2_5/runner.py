#!/usr/bin/env python3
"""Run one frozen LTX-2.5 Diffusers T2V job."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from build_plan import execution_gate, verify_weights, build, DIFFUSERS_VERSION


def validate_job(job):
    folder = Path(__file__).resolve().parents[3] / "pipeline/configs"
    canonical = build(folder / "smoke_source_reviewed.jsonl")
    run = job.get("run")
    if run in ("tier_a_20261010", "tier_b_20261017", "tier_c_20261017"):
        from build_main_plan import compile_main
        import hashlib
        folder = folder / run
        freeze = json.loads((folder / "ltx_freeze.json").read_text(encoding="utf-8"))
        expected = ("D211", "secondary-l4") if run == "tier_a_20261010" else ("D245", "pending-execution-decision")
        if (freeze["decision"], freeze["execution_condition"]) != expected:
            raise ValueError("LTX main freeze is not the approved tier condition")
        for name, digest in freeze["file_sha256"].items():
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
                raise ValueError("Main frozen file changed: " + name)
        canonical = compile_main(folder)
    if run in ("ablation_d290", "ablation_d328"):  # D290, D328: the frozen ablation plans, hash-checked
        import hashlib
        folder = folder / run
        freeze = json.loads((folder / "freeze.json").read_text(encoding="utf-8"))
        canonical = []
        for name in sorted(n for n in freeze["file_sha256"] if n.startswith("ltx_")):
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != freeze["file_sha256"][name]:
                raise ValueError("Ablation frozen file changed: " + name)
            canonical += [json.loads(line) for line in (folder / name).read_text(encoding="utf-8").splitlines() if line]
    if job not in canonical:
        raise ValueError("Job differs from frozen smoke or main contract")


def load_pipeline(model):
    import torch
    from diffusers import LTX2Pipeline
    import diffusers
    if diffusers.__version__ != DIFFUSERS_VERSION:
        raise ValueError("Diffusers version mismatch")
    pipe = LTX2Pipeline.from_pretrained(model, local_files_only=True, torch_dtype=torch.bfloat16,
                                      processor=None, prompt_enhancer=None, duration_head=None)
    pipe.enable_sequential_cpu_offload(device="cuda")
    pipe.vae.enable_tiling()
    return pipe


def generate(job, pipe, output):
    import torch
    from diffusers.pipelines.ltx2.utils import DEFAULT_NEGATIVE_PROMPT, DISTILLED_SIGMA_VALUES
    from diffusers.utils import encode_video
    settings = job["settings"]
    generator = torch.Generator(device="cuda").manual_seed(job["seed"])
    video, audio = pipe(
        prompt=job["prompt"],
        negative_prompt=DEFAULT_NEGATIVE_PROMPT,
        width=settings["width"],
        height=settings["height"],
        num_frames=settings["num_frames"],
        frame_rate=float(settings["fps"]),
        sigmas=DISTILLED_SIGMA_VALUES,
        guidance_scale=settings["guidance_scale"],
        audio_guidance_scale=settings["audio_guidance_scale"],
        stg_scale=settings["stg_scale"],
        audio_stg_scale=settings["audio_stg_scale"],
        modality_scale=settings["modality_scale"],
        audio_modality_scale=settings["audio_modality_scale"],
        enable_prompt_enhancement=False,
        generator=generator,
        output_type="np",
        return_dict=False,
    )
    encode_video(video[0], fps=settings["fps"], audio=audio[0].float().cpu(),
                 audio_sample_rate=pipe.vocoder.config.output_sampling_rate, output_path=output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    execution_gate()
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    validate_job(job)
    verify_weights(args.model)
    if Path(args.output).exists():
        raise ValueError("Refuse output overwrite")
    generate(job, load_pipeline(args.model), args.output)


if __name__ == "__main__":
    main()

