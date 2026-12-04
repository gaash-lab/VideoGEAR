#!/usr/bin/env python3
"""Run one JoyAI-Video-Edit job through the official Diffusers pipeline.

It follows the example of the pipeline's own documentation (pinned Diffusers branch): MiMo-VL
as the text encoder, bf16, model CPU offload, 2 steps, a CPU generator for the seed. It runs
in the model's environment, so it imports nothing from the project.
"""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--text-encoder", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--reference")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if Path(args.output).exists():
        raise SystemExit("refuse output overwrite")
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    settings = job["settings"]

    import torch
    from diffusers import JoyVideoEditPipeline
    from diffusers.utils import export_to_video, load_image, load_video
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    processor = AutoProcessor.from_pretrained(args.text_encoder, local_files_only=True)
    text_encoder = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        args.text_encoder, dtype=torch.bfloat16, local_files_only=True)
    pipe = JoyVideoEditPipeline.from_pretrained(
        args.model, text_encoder=text_encoder, processor=processor,
        dtype=torch.bfloat16, local_files_only=True)
    pipe.enable_model_cpu_offload()

    video = load_video(args.source)
    if len(video) != settings["num_frames"]:
        raise SystemExit(f"the source has {len(video)} frames, the plan says {settings['num_frames']}")
    result = pipe(
        video=video,
        prompt=job["prompt"],
        ref_image=load_image(args.reference) if args.reference else None,
        height=settings["height"],
        width=settings["width"],
        num_inference_steps=settings["num_inference_steps"],
        max_sequence_length=settings["max_sequence_length"],
        generator=torch.Generator(device="cpu").manual_seed(job["seed"]),
        output_type="pil",
    )
    # macro_block_size=1: the default of 16 makes ffmpeg scale 840 up to 848.
    export_to_video(result.frames[0], args.output, fps=settings["fps"], macro_block_size=1)


if __name__ == "__main__":
    main()
