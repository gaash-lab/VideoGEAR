#!/usr/bin/env python3
"""D328 D1, on the HPC after cosmos_enhance.sh: the Cosmos3-Edge reasoner texts -> enhanced_cosmos.json and the
cosmos_enh_on plan, and both files added to freeze.json, so the queue can generate them without a hand step (curators,
2026-11-18: everything queued). The rows equal what `build_ablation_d328.py --write` makes from enhanced_cosmos.json
(each enh_off row with arm enh_on, the reasoner text as prompt, and the enhancer record); run that builder locally
afterwards and check that it gives the same file hashes. No text is edited or dropped; Claude reads all 84 afterwards
(a lost step is a finding, never a reason to drop a text).

    python cosmos_texts.py <source root> <cosmos_enhance output dir> [ext]
With `ext` (D1 extension, sixth addendum to D328): the 156 other Cosmos3-Edge T2V paths (cosmos_ext_keys.json,
cosmos_ext_input.txt, cosmos_ext_off.jsonl -> enhanced_cosmos_ext.json, cosmos_ext_on.jsonl, arm ext_on).
"""
import hashlib
import json
import sys
from pathlib import Path

src, enh = Path(sys.argv[1]), Path(sys.argv[2])
EXT = sys.argv[3:] == ['ext']
KEYS, INPUT, OFF, TEXTS, ON, ARM, N = (
    ('cosmos_ext_keys.json', 'cosmos_ext_input.txt', 'cosmos_ext_off.jsonl', 'enhanced_cosmos_ext.json', 'cosmos_ext_on.jsonl', 'ext_on', 156)
    if EXT else
    ('cosmos_enhance_keys.json', 'cosmos_enhance_input.txt', 'cosmos_enh_off.jsonl', 'enhanced_cosmos.json', 'cosmos_enh_on.jsonl', 'enh_on', 84))
F = src / 'pipeline/configs/ablation_d328'
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
keys = json.loads((F / KEYS).read_text())
inputs = [l for l in (F / INPUT).read_text(encoding='utf8').splitlines() if l.strip()]
off = [json.loads(l) for l in (F / OFF).read_text(encoding='utf8').splitlines() if l]
norm = {'A': 'path_a', 'B': 'path_b', None: 'single', 'None': 'single'}
assert len(keys) == len(inputs) == len(off) == N
texts = {}
for i, (key, prompt, row) in enumerate(zip(keys, inputs, off)):
    assert key == f"{row['program_id']}|{norm.get(row['path'], row['path'])}" and prompt == row['prompt'], key
    out = json.loads((enh / 'json' / f'prompt_{i}.json').read_text(encoding='utf8'))
    text = out['prompt'].strip()
    assert text, key
    texts[key] = {'text': text, 'enhancer': {
        'name': 'Cosmos3-Edge reasoner (cosmos-framework 9f008ae prompt_upsampling, reasoner_t2v templates)',
        'llm': 'nvidia/Cosmos3-Edge (own Reasoner, vLLM 0.31.0, served as cosmos3-reasoner)', 'source_prompt_sha256': row['prompt_sha256'],
        'settings': {'mode': 'text2video', 'resolution': '480', 'aspect_ratio': '16,9', 'duration': '5s', 'fps': 24, 'server_seed': 0,
                     'temperature': 'client default (none)'},
        'output_file': f'{enh.name}/json/prompt_{i}.json'}}
(F / TEXTS).write_text(json.dumps(texts, indent=1, ensure_ascii=False) + '\n', encoding='utf8')
on = []
for row in off:
    t = texts[f"{row['program_id']}|{norm.get(row['path'], row['path'])}"]
    n = {**row, 'enhancer': t['enhancer'], 'prompt': t['text'], 'prompt_sha256': sha(t['text'].encode('utf8')), 'ablation_arm': ARM,
         'job_id': f"ablation_d328_{ARM}_{row['program_id']}_{row['path']}_seed0000"}
    on.append(n)
with (F / ON).open('w', encoding='utf8', newline='\n') as f:
    f.writelines(json.dumps(r, sort_keys=True, ensure_ascii=False) + '\n' for r in on)
fz = json.loads((F / 'freeze.json').read_text())
for name in (TEXTS, ON):
    fz['file_sha256'][name] = sha((F / name).read_bytes())
fz['file_sha256'] = dict(sorted(fz['file_sha256'].items()))
fz['calls'][f'cosmos|{ARM}'] = N
fz['calls'] = dict(sorted(fz['calls'].items()))
(F / 'freeze.json').write_text(json.dumps(fz, indent=1) + '\n', encoding='utf8', newline='\n')
print(f'cosmos {ARM}: {N} rows; texts', len(texts), 'mean chars', sum(len(t['text']) for t in texts.values()) // N)
