#!/usr/bin/env python3
"""D328, on the host: for one model write runs/ablation_d328/outputs_manifest.json: every accepted call of each D328
plan with hash, wall time, peak memory and warnings (pattern of ablation_d290_collect.py). Run from the D328 source.

    python ablation_d328_collect.py --model wan2_1_vace_1_3b
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = Path('/home/user/videogear-models')
MODELS = {'ltx_2_5': ('ltx-2.5', ('ltx_enh_off', 'ltx_enh_on')),
          'wan2_1_vace_1_3b': ('wan2.1-vace-1.3b', ('vace_enh_off', 'vace_enh_on')),
          'cosmos3_edge': ('cosmos3-edge', ('cosmos_enh_off', 'cosmos_enh_on', 'cosmos_ext_off', 'cosmos_ext_on')),  # ext: D1 extension
          # scale5: D2 extension to S5 (eighth addendum to D328)
          'wan2_1_vace_14b': ('wan2.1-vace-14b', ('wan2_1_vace_14b_scale', 'wan2_1_vace_14b_scale5', 'wan2_1_vace_14b_scale5_t2v')),
          'phantom_wan_14b': ('phantom-wan-14b', ('phantom_wan_14b_scale', 'phantom_wan_14b_scale5'))}

parser = argparse.ArgumentParser()
parser.add_argument('--model', choices=tuple(MODELS), required=True)
args = parser.parse_args()
name, stems = MODELS[args.model]
root = BASE / name
rows = []
for stem in stems:
    plan = ROOT / f'pipeline/configs/ablation_d328/{stem}.jsonl'
    if not plan.exists():
        continue
    for line in plan.read_text(encoding='utf8').splitlines():
        j = json.loads(line)
        output = root / 'outputs' / (j['job_id'] + '.mp4')
        recs = [json.loads(p.read_text()) for p in (root / 'manifests' / j['job_id']).glob('attempt_*/record.json')]
        ok = [r for r in recs if r.get('status') == 'accepted']
        base = {'job_id': j['job_id'], 'plan': stem, 'arm': j['ablation_arm'], 'program': j['program_id'], 'path': j['path'],
                'task': j.get('family') or j.get('task_type')}
        if not ok or not output.exists():
            rows.append({**base, 'status': 'missing', 'attempts': len(recs)})
            continue
        digest = hashlib.sha256(output.read_bytes()).hexdigest()
        assert digest == ok[-1]['output_sha256'], j['job_id']
        rows.append({**base, 'status': 'accepted', 'sha256': digest, 'attempts': len(recs), 'wall': ok[-1].get('wall_seconds'),
                     'peak_mib': ok[-1].get('peak_gpu_memory_mib'), 'warnings': ok[-1].get('warnings', []),
                     'timing_valid': ok[-1].get('timing_valid'), 'execution_condition': ok[-1].get('execution_condition')})
out = root / 'runs/ablation_d328/outputs_manifest.json'
out.write_text(json.dumps(rows, indent=0))
done = [r for r in rows if r['status'] == 'accepted']
by = {}
for r in done:
    by[r['plan']] = by.get(r['plan'], 0) + 1
print(args.model, 'accepted', by, 'missing', len(rows) - len(done), 'retried', sum(r['attempts'] > 1 for r in done),
      'duplicate bytes', len(done) - len({r['sha256'] for r in done}))
