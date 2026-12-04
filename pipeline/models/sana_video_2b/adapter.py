"""Official SANA-Video pipeline, all GPU, BF16 with FP32 Wan VAE."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'shared'))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from adapter_util import geometry_from_settings, write_json
from pipeline.models.sana_video_2b.build_plan import validate_job

NAME = 'sana_video_2b'
MODEL_DIR = Path(__file__).resolve().parent

def prepare(job, ctx):
    validate_job(job)
    suffix = job['settings']['motion_prompt_suffix']
    model_prompt = job['prompt'] + (suffix if suffix else '')
    job = {**job, 'canonical_prompt': job['prompt'], 'model_prompt': model_prompt}
    return {'job_file': write_json(ctx['run_dir'] / 'job.json', job),
            'input_records': [], 'derived_inputs': [], 'mask_used': None,
            'canonical_prompt': job['prompt'], 'canonical_prompt_sha256': job['prompt_sha256'],
            'model_prompt': model_prompt,
            'condition': ('official_usage_motion30_D226' if suffix else 'official_diffusers_all_gpu_bf16_fp32_vae_D223')}

def command(job, ctx, prepared):
    return {'argv': [str(ctx['artifact_root'] / 'env/bin/python'), str(MODEL_DIR / 'runner.py'),
                     '--job', prepared['job_file'], '--model', str(ctx['artifact_root'] / 'model'),
                     '--output', str(ctx['output'])], 'cwd': str(ctx['run_dir']),
            'env': {'PYTHONUNBUFFERED': '1', 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'}}

def expected_output(job):
    return geometry_from_settings(job['settings'])
