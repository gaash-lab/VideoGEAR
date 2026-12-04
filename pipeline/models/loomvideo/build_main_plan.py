"""Freeze LoomVideo's five supported families from the existing Tier A cohort."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from pipeline.models.loomvideo.build_plan import CODE_COMMIT, MODEL, REVISION, TASKS, settings, validate_job

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder):
    jobs = []
    for line in (folder / 'bernini.jsonl').read_text(encoding='utf8').splitlines():
        job = json.loads(line)
        if job['family'] not in TASKS:
            continue
        job.pop('guidance_mode', None)
        job.update(task=TASKS[job['family']], model={'id': MODEL, 'revision': REVISION},
                   code_commit=CODE_COMMIT, settings=settings(job['family']), status='planned_not_run')
        validate_job(job)
        jobs.append(job)
    assert len(jobs) == len({j['job_id'] for j in jobs}) == 400
    assert Counter(j['batch'] for j in jobs) == Counter({b: 40 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']})
    assert Counter(j['family'] for j in jobs) == Counter({f: 80 for f in TASKS})
    return jobs


def main():
    folder = ROOT / 'pipeline/configs/tier_a_20261010'
    jobs = compile_main(folder)
    target = folder / 'loomvideo.jsonl'
    with target.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(''.join(json.dumps(j, sort_keys=True) + '\n' for j in jobs))
    manifest = json.loads((folder / 'freeze.json').read_text(encoding='utf8'))
    manifest.update(decision='D237', calls=400, model_calls={'loomvideo': 400},
                    execution_condition='pending-native-h100-qualification',
                    execution_status='prepared_not_approved',
                    smoke_exposed_programs=['T2V-Inverse-04', 'MRVG-Commutativity-03',
                                            'TVE-LWW-04', 'RVE-Idempotence-03',
                                            'TAE-NonCommutativity-03'])
    manifest['file_sha256']['loomvideo.jsonl'] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest['file_sha256']['freeze.json'] = hashlib.sha256((folder / 'freeze.json').read_bytes()).hexdigest()
    with (folder / 'loomvideo_freeze.json').open('x', encoding='utf8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
