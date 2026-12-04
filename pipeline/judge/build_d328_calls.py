#!/usr/bin/env python3
"""D328 judge plans (supplement arms), in the format of build_calls.py; pattern of build_ablation_calls.py (D290).

Reads the host manifests copied to artifacts/collected/ablation_d328/<model>/outputs_manifest.json (written on the host
by pipeline/shared/rollover/ablation_d328_collect.py) and writes pipeline/configs/judge_v2/calls/d328_<batch>.json, one
plan per records batch, every arm and model together. The call id carries the arm: enh_off / enh_on (D1) and scale (D2).
Source and references come from the index row (as D290). Judged with the judge of record (v6, grid 896, whole H100);
results go to their own round folder, so report_results.py never reads them.

    python pipeline/judge/build_d328_calls.py [--models a,b] [--dry-run] [--partial] [--index <index.jsonl>]
On the HPC (queued run, curators 2026-11-18) pass --collected <host manifests> and --index <copy of the local index of
dataset v2026-10-28>: the HPC's own data/intake/index.jsonl is older.
"""
import argparse
import collections
import json
from pathlib import Path

import build_calls as bc
import records_v2 as rv

ROOT = bc.ROOT
HOST = {'ltx_2_5': 'ltx-2.5', 'wan2_1_vace_1_3b': 'wan2.1-vace-1.3b', 'cosmos3_edge': 'cosmos3-edge',
        'wan2_1_vace_14b': 'wan2.1-vace-14b', 'phantom_wan_14b': 'phantom-wan-14b'}
KEY = {None: 'single', 'None': 'single', 'A': 'path_a', 'B': 'path_b'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', default=','.join(HOST))
    parser.add_argument('--collected', default=str(ROOT / 'artifacts/collected/ablation_d328'))
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--partial', action='store_true', help='allow missing calls in a manifest (test only)')
    parser.add_argument('--index', default=str(ROOT / 'data/intake/index.jsonl'))
    args = parser.parse_args()
    frozen = json.loads((bc.CONFIGS / 'rule_records_v2/FROZEN.json').read_text(encoding='utf-8'))
    where = {}
    for batch in frozen['batches']:
        if batch != 'C01_controls':
            for item, record in rv.load(bc.CONFIGS / 'rule_records_v2' / f'{batch}.json').items():
                where[item] = (batch, record)
    index = rv.load_index(Path(args.index))
    plans = collections.defaultdict(list)
    for model in args.models.split(','):
        path = Path(args.collected) / model / 'outputs_manifest.json'
        if not path.exists():
            print(model, 'no manifest, skipped')
            continue
        rows = json.loads(path.read_text(encoding='utf-8'))
        missing = [r for r in rows if r['status'] != 'accepted']
        if missing and not args.partial:
            raise SystemExit(f'{model}: {len(missing)} calls missing')
        for r in rows:
            if r['status'] != 'accepted':
                continue
            item, key = r['program'], KEY[r['path']]
            batch, record = where[item]
            row = index[item]
            if record['prompt_sha256'] != row['prompt_sha256']:
                raise SystemExit(f'{item}: record is stale for the prompt')
            if key not in rv.path_keys(record['law']):
                raise SystemExit(f'{item}: {key} is not a path of the record')
            source = row.get('source_video') if row['task'] in rv.SOURCE_TASKS else None
            refs = row.get('reference_images') or [] if row['task'] in rv.REFERENCE_TASKS else []
            plans[batch].append({
                'call_id': f"{r['arm']}__{model}__{item}__{key}", 'arm': r['arm'], 'model': model, 'item': item, 'path_key': key,
                'task': row['task'], 'video': f"/home/user/videogear-models/{HOST[model]}/outputs/{r['job_id']}.mp4",
                'video_sha256': r['sha256'],
                'source': {'path': f"{bc.HOST_DATA}/{source['file']}", 'sha256': source['sha256']} if source else None,
                'references': [{'slug': x['slug'], 'path': f"{bc.HOST_DATA}/{x['file']}", 'sha256': x['sha256'], 'label': f'reference image {i + 1}'}
                               for i, x in enumerate(refs)]})
    ids = [c['call_id'] for v in plans.values() for c in v]
    if len(ids) != len(set(ids)):
        raise SystemExit('a call id repeats')
    for batch, calls in sorted(plans.items()):
        calls.sort(key=lambda c: c['call_id'])
        if not args.dry_run:
            bc.write(f'd328_{batch}', batch, frozen, calls)
    print(len(plans), 'plans', len(ids), 'calls', dict(collections.Counter('__'.join(i.split('__')[:2]) for i in ids)))


if __name__ == '__main__':
    main()
