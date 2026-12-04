"""Prepare SANA-Streaming's supported paths from the frozen Tier A cohort."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from pipeline.models.sana_streaming.build_plan import CODE_COMMIT, MODEL, REVISION, SETTINGS

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder, index=None):
    canonical = {row['id']: row for row in index} if index is not None else None
    jobs = []
    for line in (folder / 'bernini.jsonl').read_text(encoding='utf8').splitlines():
        job = json.loads(line)
        if job['family'] not in ('TVE', 'TAE'):
            continue
        if (job['seed'] != 0 or not job['source_video']
                or job['mask'] or job['prompt_enhancement'] or job['reference_images']
                or job['reference_order']
                or hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']):
            raise ValueError('SANA-Streaming requires unchanged editing inputs, prompt and seed 0')
        job.pop('guidance_mode', None)
        if canonical is not None:
            row = canonical[job['program_id']]
            if row['batch'] != job['batch'] or row['task'] != job['family'] or row['law'] != job['law']:
                raise ValueError('Canonical Tier A item identity changed')
            source = dict(row['source_video'], local=row['source_video']['file'])
            if source['sha256'] != job['source_video']['sha256'] or row['reference_images']:
                raise ValueError('Reinspect changed SANA source media before freezing')
            prompt = row['paths']['path_' + job['path'].lower()] if job['path'] else row['prompt']
            job.update(prompt=prompt, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                       item_prompt_sha256=row['prompt_sha256'], source_video=source,
                       dataset_version=row['dataset_version'])
        job.update(task_type='video_edit', model={'id': MODEL, 'revision': REVISION},
                   code_commit=CODE_COMMIT, settings=copy.deepcopy(SETTINGS),
                   status='planned_not_run')
        jobs.append(job)
    if (len(jobs) != 160 or len({j['job_id'] for j in jobs}) != 160
            or Counter(j['batch'] for j in jobs) != Counter({b: 16 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']})
            or Counter(j['family'] for j in jobs) != Counter({'TVE': 80, 'TAE': 80})):
        raise ValueError('SANA-Streaming requires 160 unique calls, 16 per batch')
    return jobs


def main():
    folder = ROOT / 'pipeline/configs/tier_a_20261010'
    jobs = compile_main(folder, [json.loads(line) for line in
                               (ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines()])
    target = folder / 'sana_streaming.jsonl'
    with target.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(''.join(json.dumps(j, sort_keys=True) + '\n' for j in jobs))
    manifest = json.loads((folder / 'freeze.json').read_text(encoding='utf8'))
    manifest.update(decision='D212', calls=160, model_calls={'sana_streaming': 160},
                    dataset_version=jobs[0]['dataset_version'],
                    index_sha256=hashlib.sha256((ROOT / 'data/intake/index.jsonl').read_bytes()).hexdigest(),
                    execution_condition='pending-h100-native-and-concurrent-validation',
                    execution_status='prepared_not_approved',
                    smoke_exposed_programs=['TVE-LWW-04', 'TAE-NonCommutativity-03'])
    manifest['file_sha256']['sana_streaming.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder / 'freeze.json').read_bytes()).hexdigest()
    with (folder / 'sana_streaming_freeze.json').open('x', encoding='utf8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
