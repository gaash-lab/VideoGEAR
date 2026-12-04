#!/usr/bin/env python3
"""Freeze the approved three generation tasks from the existing Tier A cohort."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from build_plan import CODE_COMMIT, LICENSE, MODEL, REVISION, SETTINGS

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder):
    jobs = []
    for line in (folder / 'bernini.jsonl').read_text(encoding='utf-8').splitlines():
        job = json.loads(line)
        if job['family'] not in ('T2V', 'SRVG', 'MRVG'):
            continue
        if job['seed'] != 0 or job['source_video'] or job['mask'] or job['prompt_enhancement']:
            raise ValueError('VACE main requires the approved generation inputs and seed 0')
        if hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']:
            raise ValueError('frozen prompt hash mismatch')
        count = len(job['reference_images'])
        if not (count == 0 if job['family'] == 'T2V' else count == 1 if job['family'] == 'SRVG' else count >= 2):
            raise ValueError('reference count differs from the task definition')
        if [ref['asset_slug'] for ref in job['reference_images']] != job['reference_order']:
            raise ValueError('reference order changed')
        job.pop('task_type', None)
        job.pop('guidance_mode', None)
        job.update(model={'id': MODEL, 'revision': REVISION, 'license': LICENSE},
                   code_commit=CODE_COMMIT, settings=copy.deepcopy(SETTINGS), status='planned_not_run')
        jobs.append(job)
    if len(jobs) != 240 or len({j['job_id'] for j in jobs}) != 240:
        raise ValueError('expected 240 unique Tier A generation calls')
    if Counter(j['batch'] for j in jobs) != Counter({b: 24 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']}):
        raise ValueError('expected 24 calls per batch')
    if Counter(j['family'] for j in jobs) != Counter({'T2V': 80, 'SRVG': 80, 'MRVG': 80}):
        raise ValueError('task coverage changed')
    return jobs


def main():
    folder = ROOT / 'pipeline/configs/tier_a_20261010'
    jobs = compile_main(folder)
    target = folder / 'vace.jsonl'
    with target.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(''.join(json.dumps(j, sort_keys=True) + '\n' for j in jobs))
    manifest = json.loads((folder / 'freeze.json').read_text(encoding='utf-8'))
    manifest.update(decision='D212', calls=240, model_calls={'wan2_1_vace_1_3b': 240},
                    execution_condition='parallel-bernini-vace',
                    smoke_exposed_programs=['T2V-Inverse-04', 'SRVG-Identity-03', 'MRVG-Commutativity-03'])
    manifest['file_sha256']['vace.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder / 'freeze.json').read_bytes()).hexdigest()
    with (folder / 'vace_freeze.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2) + '\n')
    print('Frozen 240 VACE calls; validation, runtime and concurrency still gate execution.')


if __name__ == '__main__':
    main()
