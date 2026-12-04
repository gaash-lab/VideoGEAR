"""Freeze D224's SANA T2V paths from the unchanged Tier A cohort."""
import copy
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from pipeline.models.sana_video_2b.build_plan import CODE_COMMIT, MODEL, REVISION, SETTINGS, validate_job, official_settings, official_usage

ROOT = Path(__file__).resolve().parents[3]


def compile_main(folder, official=False):
    jobs = []
    for line in (folder/'bernini.jsonl').read_text(encoding='utf8').splitlines():
        job = json.loads(line)
        if job['family'] != 'T2V':
            continue
        job.pop('task_type', None)
        job.pop('guidance_mode', None)
        job.update(model={'id': MODEL, 'revision': REVISION}, code_commit=CODE_COMMIT,
                   settings=copy.deepcopy(official_settings() if official else SETTINGS), status='planned_not_run')
        if official:
            job['job_id'] = job['job_id'].replace('tier_a_20261010_', 'tier_a_20261013_sana_official_usage_motion30_', 1)
        validate_job(job)
        jobs.append(job)
    if len(jobs) != 80 or len({j['job_id'] for j in jobs}) != 80:
        raise ValueError('expected80 unique Tier A T2V calls')
    if Counter(j['batch'] for j in jobs) != Counter({b: 8 for b in json.loads((folder / 'freeze.json').read_text(encoding='utf8'))['batches']}):
        raise ValueError('expected eight calls per batch')
    return jobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--official-usage', action='store_true')
    args = parser.parse_args()
    original = ROOT/'pipeline/configs/tier_a_20261010'
    folder = ROOT/'pipeline/configs/tier_a_20261013_sana_official_usage_motion30' if args.official_usage else original
    folder.mkdir(exist_ok=True)
    if args.official_usage:
        for name in ('cohort.jsonl', 'bernini.jsonl', 'freeze.json'):
            with (folder/name).open('xb') as out:
                out.write((original/name).read_bytes())
    target = folder/'sana_video.jsonl'
    with target.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(''.join(json.dumps(j, sort_keys=True)+'\n' for j in compile_main(folder, args.official_usage)))
    manifest = json.loads((folder/'freeze.json').read_text(encoding='utf8'))
    manifest.update(decision='D224', calls=80, model_calls={'sana_video_2b': 80},
                    execution_condition='secondary-l4-sana-sw-thermal',
                    smoke_exposed_programs=['T2V-Inverse-04'],
                    gpu_uuid='GPU-bad77684-f9f4-5b63-2233-3549b2579fb1')
    if args.official_usage:
        score, negative, sources = official_usage()
        manifest.update(run=folder.name, decision='D226', motion_score=score,
                        negative_prompt=negative, official_usage_sources=sources,
                        validation_run='validation_official_usage_motion30_20261013',
                        validation_plan=f'pipeline/configs/{folder.name}/validation.jsonl')
        selected = [j for j in compile_main(folder, True) if (j['program_id'],j['path']) in
                    {('T2V-Inverse-01',None), ('T2V-NonCommutativity-02','A')}]
        assert len(selected) == 2
        for j in selected:
            j['batch'] = 0
        with (folder/'validation.jsonl').open('x',encoding='utf8',newline='\n') as out:
            out.write(''.join(json.dumps(j,sort_keys=True)+'\n' for j in selected))
        manifest['file_sha256']['validation.jsonl'] = hashlib.sha256((folder/'validation.jsonl').read_bytes()).hexdigest()
    for name in ('sana_video.jsonl', 'freeze.json'):
        manifest['file_sha256'][name] = hashlib.sha256((folder/name).read_bytes()).hexdigest()
    with (folder/'sana_video_freeze.json').open('x', encoding='utf8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2)+'\n')


if __name__ == '__main__':
    main()
