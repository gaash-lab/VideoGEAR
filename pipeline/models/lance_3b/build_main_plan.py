"""Prepare Lance's supported paths from the existing Tier A cohort."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from pipeline.models.lance_3b.build_plan import CODE_COMMIT, MODEL, REVISION, SETTINGS

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder):
    jobs = []
    for line in (folder / 'bernini.jsonl').read_text(encoding='utf8').splitlines():
        job = json.loads(line)
        if job['family'] not in ('T2V', 'TVE', 'TAE'):
            continue
        if (job['seed'] != 0 or bool(job['source_video']) != (job['family'] != 'T2V')
                or job['mask'] or job['prompt_enhancement'] or job['reference_images']
                or job['reference_order']
                or hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']):
            raise ValueError('Lance requires unchanged supported inputs, prompt and seed 0')
        job.pop('guidance_mode', None)
        job.update(task_type='t2v' if job['family'] == 'T2V' else 'video_edit',
                   model={'id': MODEL, 'revision': REVISION}, code_commit=CODE_COMMIT,
                   settings=copy.deepcopy(SETTINGS), status='planned_not_run')
        jobs.append(job)
    if (len(jobs) != 240 or len({j['job_id'] for j in jobs}) != 240
            or Counter(j['batch'] for j in jobs) != Counter({b: 24 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']})
            or Counter(j['family'] for j in jobs) != Counter({'T2V': 80, 'TVE': 80, 'TAE': 80})):
        raise ValueError('Lance requires 240 unique calls, 24 per batch')
    return jobs


def main():
    folder = ROOT / 'pipeline/configs/tier_a_20261010'
    jobs = compile_main(folder)
    target = folder / 'lance.jsonl'
    with target.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(''.join(json.dumps(j, sort_keys=True) + '\n' for j in jobs))
    manifest = json.loads((folder / 'freeze.json').read_text(encoding='utf8'))
    manifest.update(decision='D212', calls=240, model_calls={'lance_3b': 240},
                    execution_condition='pending-h100-native-and-concurrent-validation',
                    execution_status='prepared_not_approved',
                    smoke_exposed_programs=['T2V-Inverse-04', 'TVE-LWW-04', 'TAE-NonCommutativity-03'])
    manifest['file_sha256']['lance.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder / 'freeze.json').read_bytes()).hexdigest()
    with (folder / 'lance_freeze.json').open('x', encoding='utf8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
