#!/usr/bin/env python3
"""D328 D2 extension (eighth addendum to D328, curator_A 2026-11-21): the scale arm from S2 to S5 (rank <= 5 of the
closed-model plan), as plan section 1 lists it ("only if time allows"). Only the new paths (rank 3, 4, 5) are made;
the S2 paths are already run. Rows are made exactly as the D2 rows of build_ablation_d328.py (the 1.3B sibling's frozen
main plan row, checked against the index prompt; seed 0; only the model and Phantom's task change); arm `scale`.
Plans, in run order:
  phantom_wan_14b_scale5      Phantom-Wan-14B SRVG + MRVG, 48 calls
  wan2_1_vace_14b_scale5      Wan2.1-VACE-14B SRVG + MRVG, 48 calls
  wan2_1_vace_14b_scale5_t2v  Wan2.1-VACE-14B T2V, 24 calls (last; reported only if complete)
Adds them to freeze.json.

    python -I pipeline/shared/build_scale5_d328.py [--write]
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_ablation_d328 as b  # noqa: E402

index = {r['id']: r for r in map(json.loads, (b.ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines())}
gem = [json.loads(line) for line in (b.CONFIGS / 'closed_20261107/gemini.jsonl').read_text(encoding='utf8').splitlines() if line]
s2 = {(r['family'], r['program_id'], b.norm(r['path'])) for r in gem if int(r['rank']) <= 2}
new = sorted({(r['family'], r['program_id'], b.norm(r['path'])) for r in gem if 3 <= int(r['rank']) <= 5})
assert not set(new) & s2
PLANS = {'phantom_wan_14b_scale5': ('phantom_wan_14b', ('SRVG', 'MRVG')),
         'wan2_1_vace_14b_scale5': ('wan2_1_vace_14b', ('SRVG', 'MRVG')),
         'wan2_1_vace_14b_scale5_t2v': ('wan2_1_vace_14b', ('T2V',))}
done = {json.loads(line)['job_id'] for p in ('phantom_wan_14b_scale', 'wan2_1_vace_14b_scale')
        for line in (b.OUT / f'{p}.jsonl').read_text(encoding='utf8').splitlines() if line}
plans = {}
for name, (model, tasks) in PLANS.items():
    stem, _, mfields, extra = b.D2[model]
    base = b.base_rows(stem)
    rows = plans[name] = []
    for fam, item, path in new:
        if fam in tasks:
            r = base[(item, path)]
            assert r['prompt'] == b.path_prompts(index[item])[path], (model, item)
            rows.append(b.new_row(r, 'scale', r['prompt'], {'model': mfields, **extra}))
    assert not {r['job_id'] for r in rows} & done, name
counts = {k: len(v) for k, v in plans.items()}
assert counts == {'phantom_wan_14b_scale5': 48, 'wan2_1_vace_14b_scale5': 48, 'wan2_1_vace_14b_scale5_t2v': 24}, counts
print(json.dumps(counts))
if '--write' in sys.argv:
    fz = json.loads((b.OUT / 'freeze.json').read_text(encoding='utf8'))
    for name, rows in plans.items():
        p = b.OUT / f'{name}.jsonl'
        p.write_text(''.join(json.dumps(r, sort_keys=True, ensure_ascii=False) + '\n' for r in rows), encoding='utf8', newline='\n')
        fz['file_sha256'][p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        fz['calls'][f'{name}|scale'] = len(rows)
    fz['file_sha256'] = dict(sorted(fz['file_sha256'].items()))
    fz['calls'] = dict(sorted(fz['calls'].items()))
    (b.OUT / 'freeze.json').write_text(json.dumps(fz, indent=1) + '\n', encoding='utf8', newline='\n')
    print('written', ', '.join(plans), 'and freeze.json')
