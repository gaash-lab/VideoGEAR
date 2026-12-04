"""Freeze Phantom's reference-generation paths from the existing Tier A cohort."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from pipeline.models.phantom_wan_1_3b.build_plan import CODE_COMMIT, MODEL, REVISION, SETTINGS

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder):
    jobs = []
    for line in (folder/'bernini.jsonl').read_text(encoding='utf8').splitlines():
        job = json.loads(line)
        if job['family'] not in ('SRVG', 'MRVG'):
            continue
        if (job['seed'] != 0 or job['source_video'] or job['mask'] or job['prompt_enhancement']
                or not 1 <= len(job['reference_images']) <= 4
                or (job['family'] == 'SRVG' and len(job['reference_images']) != 1)
                or [r['asset_slug'] for r in job['reference_images']] != job['reference_order']
                or any(',' in r['local'] for r in job['reference_images'])
                or hashlib.sha256(job['prompt'].encode()).hexdigest() != job['prompt_sha256']):
            raise ValueError('Phantom requires unchanged ordered references, prompt and seed0')
        job.pop('task_type', None)
        job.pop('guidance_mode', None)
        job.update(task='s2v-1.3B', model={'id':MODEL,'revision':REVISION,'file':'Phantom-Wan-1.3B.pth'},
                   code_commit=CODE_COMMIT, settings=copy.deepcopy(SETTINGS),status='planned_not_run')
        jobs.append(job)
    if (len(jobs) != 160 or len({j['job_id'] for j in jobs}) != 160
            or Counter(j['batch'] for j in jobs) != Counter({b:16 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']})
            or Counter(j['family'] for j in jobs) != Counter({'SRVG':80,'MRVG':80})):
        raise ValueError('Phantom requires160 unique reference-generation calls,16 per batch')
    return jobs


def main():
    folder = ROOT/'pipeline/configs/tier_a_20261010'
    jobs = compile_main(folder)
    target = folder/'phantom.jsonl'
    with target.open('x',encoding='utf8',newline='\n') as stream:
        stream.write(''.join(json.dumps(j,sort_keys=True)+'\n' for j in jobs))
    manifest = json.loads((folder/'freeze.json').read_text(encoding='utf8'))
    manifest.update(decision='D225_section2c', calls=160, model_calls={'phantom_wan_1_3b':160},
                    execution_condition='parallel-joyai-phantom',
                    qualification_status='pending solo/concurrent validation and Claude review',
                    validation_run='validation_phantom_20261013',
                    gpu_uuid='GPU-15e893c7-2586-a46f-d075-cf77592b5e82',
                    smoke_exposed_programs=['SRVG-Identity-03','MRVG-Commutativity-03'])
    manifest['file_sha256']['phantom.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder/'freeze.json').read_bytes()).hexdigest()
    with (folder/'phantom_freeze.json').open('x',encoding='utf8',newline='\n') as stream:
        stream.write(json.dumps(manifest,indent=2)+'\n')


if __name__ == '__main__':
    main()
