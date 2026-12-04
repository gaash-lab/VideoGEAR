"""Freeze JoyAI's editing paths from the existing Tier A cohort."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from pipeline.models.joyai_video_edit.build_plan import CODE_COMMIT, MODEL, REVISION, SETTINGS, TEXT_ENCODER

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder):
    jobs = []
    for line in (folder/'bernini.jsonl').read_text(encoding='utf8').splitlines():
        job = json.loads(line)
        if job['family'] not in ('TVE', 'RVE', 'TAE'):
            continue
        task = 'rv2v' if job['family'] == 'RVE' else 'v2v'
        if (job['seed'] != 0 or not job['source_video'] or job['mask'] or job['prompt_enhancement']
                or len(job['reference_images']) != (1 if task == 'rv2v' else 0)
                or [r['asset_slug'] for r in job['reference_images']] != job['reference_order']
                or hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']):
            raise ValueError('JoyAI requires the unchanged editing inputs, prompt and seed 0')
        job.pop('guidance_mode', None)
        job.update(task_type=task, model={'id':MODEL,'revision':REVISION,'text_encoder':TEXT_ENCODER},
                   code_commit=CODE_COMMIT, settings=copy.deepcopy(SETTINGS),status='planned_not_run')
        jobs.append(job)
    if (len(jobs) != 240 or len({j['job_id'] for j in jobs}) != 240
            or Counter(j['batch'] for j in jobs) != Counter({b:24 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']})
            or Counter(j['family'] for j in jobs) != Counter({'TVE':80,'RVE':80,'TAE':80})):
        raise ValueError('JoyAI requires 240 unique editing calls, 24 per batch')
    return jobs


def main():
    folder = ROOT/'pipeline/configs/tier_a_20261010'
    jobs = compile_main(folder)
    target = folder/'joyai.jsonl'
    with target.open('x',encoding='utf8',newline='\n') as stream:
        stream.write(''.join(json.dumps(j,sort_keys=True)+'\n' for j in jobs))
    manifest = json.loads((folder/'freeze.json').read_text(encoding='utf8'))
    manifest.update(decision='D225', calls=240, model_calls={'joyai_video_edit':240},
                    execution_condition='solo-joyai-h100',
                    validation_run='validation_joyai_20261013',
                    gpu_uuid='GPU-15e893c7-2586-a46f-d075-cf77592b5e82',
                    smoke_exposed_programs=['TVE-LWW-04','RVE-Idempotence-03','TAE-NonCommutativity-03'])
    manifest['file_sha256']['joyai.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder/'freeze.json').read_bytes()).hexdigest()
    with (folder/'joyai_freeze.json').open('x',encoding='utf8',newline='\n') as stream:
        stream.write(json.dumps(manifest,indent=2)+'\n')


if __name__ == '__main__':
    main()
