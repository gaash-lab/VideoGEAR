"""One independent SANA-Video call with the frozen official conditioning."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from pipeline.models.sana_video_2b.build_plan import PIPELINE_SHA256, validate_job

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--job', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    if Path(args.output).exists():
        raise SystemExit('refuse output overwrite')
    job = json.loads(Path(args.job).read_text(encoding='utf8'))
    validate_job(job)
    s = job['settings']
    suffix = s['motion_prompt_suffix'] or ''
    model_prompt = job['prompt'] + suffix
    assert job['canonical_prompt'] == job['prompt'] and job['model_prompt'] == model_prompt
    import torch
    import diffusers
    from diffusers import SanaVideoPipeline
    from diffusers.utils import export_to_video
    assert diffusers.__version__ == '0.36.0'
    source = Path(diffusers.__file__).parent / 'pipelines/sana_video/pipeline_sana_video.py'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == PIPELINE_SHA256
    pipe = SanaVideoPipeline.from_pretrained(args.model, torch_dtype=torch.bfloat16, local_files_only=True)
    pipe.vae.to(torch.float32)
    pipe.text_encoder.to(torch.bfloat16)
    pipe.to('cuda')
    assert pipe.transformer.dtype == torch.bfloat16 and pipe.vae.dtype == torch.float32
    assert pipe.scheduler.config.flow_shift == 8.0 and pipe.scheduler.config.solver_order == 2
    assert not pipe.vae.use_tiling
    prefix = inspect.signature(SanaVideoPipeline.__call__).parameters['complex_human_instruction'].default
    text = '\n'.join(prefix) + model_prompt.lower().strip()
    prefix_tokens = len(pipe.tokenizer.encode('\n'.join(prefix)))
    token_count = len(pipe.tokenizer(text, add_special_tokens=True, truncation=False).input_ids)
    limit = prefix_tokens + s['max_sequence_length'] - 2
    print(json.dumps({'phase': 'model_loaded', 'prompt_sha256': job['prompt_sha256'],
                      'text_condition_sha256': hashlib.sha256(text.encode()).hexdigest(),
                      'prompt_tokens_with_native_prefix': token_count, 'native_total_limit': limit,
                      'native_truncation': token_count > limit, 'native_prefix': prefix,
                      'native_lowercase_strip': True, 'motion_prompt_suffix': suffix,
                      'canonical_prompt': job['prompt'], 'model_prompt': model_prompt,
                      'cpu_offload': False, 'vae_tiling': False, 'seed': job['seed']}), flush=True)
    video = pipe(prompt=model_prompt, negative_prompt=s['negative_prompt'],
                 height=s['height'], width=s['width'], frames=s['num_frames'],
                 num_videos_per_prompt=1, num_inference_steps=s['num_inference_steps'],
                 guidance_scale=s['guidance_scale'], clean_caption=s['clean_caption'],
                 use_resolution_binning=s['use_resolution_binning'],
                 max_sequence_length=s['max_sequence_length'],
                 generator=torch.Generator(device='cuda').manual_seed(job['seed'])).frames[0]
    export_to_video(video, args.output, fps=s['fps'])

if __name__ == '__main__':
    main()
