"""Pinned official SANA-Video 2B 480p T2V qualification contract."""
import argparse
import ast
import hashlib
import json
from pathlib import Path

MODEL = 'Efficient-Large-Model/SANA-Video_2B_480p_diffusers'
REVISION = 'db5f398b13ca086d09a50ce156c20527773841b1'
CODE_COMMIT = '9380e58821092ad05e618fa8a259030136ba43c0'
PIPELINE_SHA256 = 'b0013a3032e0666e719c0a3ecce5f66c9183c39bcf79f0af0bedb755affbbb96'
SETTINGS = {'width': 832, 'height': 480, 'num_frames': 81, 'fps': 16,
            'num_inference_steps': 50, 'guidance_scale': 6.0, 'precision': 'bf16',
            'vae_precision': 'float32', 'cpu_offload': False, 'vae_tiling': False,
            'max_sequence_length': 300, 'negative_prompt': '', 'clean_caption': False,
            'use_resolution_binning': True, 'complex_human_instruction': 'native_default',
            'motion_prompt_suffix': False}


def official_usage():
    folder = Path(__file__).resolve().parents[3] / 'docs/hpc/overnight_20261011/sana_video_preflight_sources_20261012'
    values = []
    sources = {}
    for name, score_key in [('checkpoint_README.md', 'model_score'), ('pipeline_sana_video.py', 'motion_score')]:
        source = folder / name
        found = {}
        for number, line in enumerate(source.read_text(encoding='utf8').splitlines(), 1):
            if name.endswith('.py') and not line.strip().startswith('>>> '):
                continue
            line = line.strip().removeprefix('>>> ').strip()
            for key in (score_key, 'negative_prompt'):
                if line.startswith(key + ' = '):
                    found[key] = ast.literal_eval(line.split(' = ', 1)[1])
                    sources[f'{name}:{key}'] = number
        values.append((found[score_key], found['negative_prompt']))
        sources[name + ':sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    if values[0] != values[1] or values[0][0] != 30:
        raise ValueError('official SANA examples disagree; owner decision required')
    return values[0][0], values[0][1], sources


def official_settings():
    score, negative, _ = official_usage()
    return {**SETTINGS, 'motion_prompt_suffix': f' motion score: {score}.', 'negative_prompt': negative}

def validate_job(job):
    if (job['family'] != 'T2V' or job['seed'] != 0 or job.get('source_video')
            or job.get('reference_images') or job.get('reference_order')
            or job.get('mask') or job.get('prompt_enhancement')):
        raise ValueError('SANA-Video 2B accepts benchmark T2V text only, seed 0')
    if (job['model'] != {'id': MODEL, 'revision': REVISION}
            or job['code_commit'] != CODE_COMMIT
            or job['settings'] not in (SETTINGS, official_settings())):
        raise ValueError('SANA-Video frozen runtime mismatch')
    if hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']:
        raise ValueError('SANA-Video prompt hash mismatch')

def build(source):
    rows = [json.loads(line) for line in Path(source).read_text(encoding='utf8').splitlines() if line]
    jobs = [{'schema_version': 1, 'job_id': r['job_id'], 'family': 'T2V',
             'program_id': r['parent_id'], 'path': r['path'], 'seed': 0,
             'prompt': r['prompt'], 'prompt_sha256': hashlib.sha256(r['prompt'].encode()).hexdigest(),
             'source_video': None, 'reference_images': [], 'reference_order': [],
             'mask': None, 'prompt_enhancement': False,
             'model': {'id': MODEL, 'revision': REVISION}, 'code_commit': CODE_COMMIT,
             'settings': SETTINGS, 'status': 'planned_not_run'}
            for r in rows if r['parent_id'] == 'T2V-Inverse-04' and r['seed'] == 0]
    assert len(jobs) == 1, 'D161 T2V smoke requires exactly one independent call'
    for job in jobs:
        validate_job(job)
    return jobs

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    Path(args.output).write_text(''.join(json.dumps(job, sort_keys=True) + '\n' for job in build(args.source)), encoding='utf8')
