#!/usr/bin/env python3
"""D328 D1 extension (sixth addendum to D328, curator_A 2026-11-19 "sure"): Cosmos3-Edge enhancer off and on for the T2V
paths of the benchmark that are NOT in the 84-path D290 draw, so D1 covers every Cosmos3-Edge T2V path.

Rows are made exactly as the D1 rows of build_ablation_d328.py (the model's frozen main plan row, checked against the
index prompt; seed 0; only MAY_DIFFER fields change), with arm `ext_off` here and `ext_on` later on the HPC from the
reasoner texts (cosmos_texts.py ext). Writes cosmos_ext_off.jsonl, cosmos_ext_input.txt and cosmos_ext_keys.json (the
reasoner input, in plan order) and adds them to freeze.json.

    python -I pipeline/shared/build_ext_d328.py [--write]
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_ablation_d328 as b  # noqa: E402

STEM, ARM = 'cosmos', 'ext_off'
index = {r['id']: r for r in map(json.loads, (b.ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines())}
drawn = {(v['item'], v['path']) for v in json.loads((b.CONFIGS / 'ablation_d290/variants.json').read_text(encoding='utf8'))
         if v['task'] == 'T2V'}
assert len(drawn) == 84
base = b.base_rows(STEM)
t2v = sorted(k for k, r in base.items() if r.get('family') == 'T2V')
rows = []
for item, path in t2v:
    if (item, path) in drawn:
        continue
    r = base[(item, path)]
    assert r['prompt'] == b.path_prompts(index[item])[path], item
    rows.append(b.new_row(r, ARM, r['prompt']))
keys = [f"{r['program_id']}|{b.norm(r['path'])}" for r in rows]
assert len(set(keys)) == len(rows) and not set(keys) & {f'{i}|{p}' for i, p in drawn}
assert all('\n' not in r['prompt'] for r in rows)  # the reasoner input has one prompt per line
print('Cosmos3-Edge T2V paths', len(t2v), 'drawn', len(drawn & set(t2v)), 'extension', len(rows))
if '--write' in sys.argv:
    files = {f'{STEM}_ext_off.jsonl': ''.join(json.dumps(r, sort_keys=True, ensure_ascii=False) + '\n' for r in rows),
             f'{STEM}_ext_input.txt': ''.join(r['prompt'] + '\n' for r in rows),
             f'{STEM}_ext_keys.json': json.dumps(keys, indent=1) + '\n'}
    fz = json.loads((b.OUT / 'freeze.json').read_text(encoding='utf8'))
    for name, text in files.items():
        (b.OUT / name).write_text(text, encoding='utf8', newline='\n')
        fz['file_sha256'][name] = hashlib.sha256((b.OUT / name).read_bytes()).hexdigest()
    fz['calls'][f'{STEM}|{ARM}'] = len(rows)
    fz['file_sha256'] = dict(sorted(fz['file_sha256'].items()))
    fz['calls'] = dict(sorted(fz['calls'].items()))
    (b.OUT / 'freeze.json').write_text(json.dumps(fz, indent=1) + '\n', encoding='utf8', newline='\n')
    print('written', ', '.join(files), 'and freeze.json')
