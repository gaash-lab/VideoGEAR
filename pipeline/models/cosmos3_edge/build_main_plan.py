#!/usr/bin/env python3
"""Freeze unchanged Tier A T2V prompts for the approved L4 candidate."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from build_plan import CODE_COMMIT, MODEL, REVISION, SETTINGS

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder):
    jobs = []
    for line in (folder / 'bernini.jsonl').read_text(encoding='utf-8').splitlines():
        job = json.loads(line)
        if job['family'] != 'T2V':
            continue
        if job['seed'] != 0 or job['source_video'] or job['reference_images'] or job['mask'] or job['prompt_enhancement']:
            raise ValueError('Cosmos main requires unchanged prompt-only inputs and seed 0')
        if hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']:
            raise ValueError('frozen prompt hash mismatch')
        job.pop('task_type', None)
        job.pop('guidance_mode', None)
        job.update(model={'id': MODEL, 'revision': REVISION}, code_commit=CODE_COMMIT,
                   settings=copy.deepcopy(SETTINGS), status='planned_not_run')
        jobs.append(job)
    if len(jobs) != 80 or len({j['job_id'] for j in jobs}) != 80:
        raise ValueError('expected 80 unique Tier A T2V calls')
    if Counter(j['batch'] for j in jobs) != Counter({b: 8 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']}):
        raise ValueError('expected eight calls per batch')
    return jobs


def main():
    folder = ROOT / 'pipeline/configs/tier_a_20261010'
    target = folder / 'cosmos.jsonl'
    jobs = compile_main(folder)
    with target.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(''.join(json.dumps(j, sort_keys=True) + '\n' for j in jobs))
    manifest = json.loads((folder / 'freeze.json').read_text(encoding='utf-8'))
    manifest.update(decision='D212', calls=80, model_calls={'cosmos3_edge': 80},
                    execution_condition='secondary-l4', smoke_exposed_programs=['T2V-Inverse-04'],
                    gpu_uuid='GPU-bad77684-f9f4-5b63-2233-3549b2579fb1')
    manifest['file_sha256']['cosmos.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder / 'freeze.json').read_bytes()).hexdigest()
    with (folder / 'cosmos_freeze.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2) + '\n')
    print('Frozen 80 Cosmos calls; L4 runtime and validation still gate execution.')


if __name__ == '__main__':
    main()
