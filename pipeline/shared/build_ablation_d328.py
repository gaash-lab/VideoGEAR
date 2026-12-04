#!/usr/bin/env python3
"""D328 supplement arms: generation plans of run `ablation_d328` (design: docs/evaluation/supplement_arms_d328.md).

D1 enhancer arm (T2V): the 84 T2V paths of the D290 draw for LTX-2.5, Wan2.1-VACE-1.3B and Cosmos3-Edge; `enh_off`
rows (the prompt of record) and `enh_on` rows (the official enhancer's saved text for that path). In-pipeline
enhancement stays off (`prompt_enhancement` false): the prompt of an `enh_on` row IS the enhancer's output, read from
`pipeline/configs/ablation_d328/enhanced_<stem>.json` ({"<item>|<path>": {"text": ..., "enhancer": {...}}}); a model
without that file gets no `enh_on` rows yet. LTX-2.5's file is made from the D296 outputs (`--ltx-texts`).
D2 scale arm: the S2 subset (rank <= 2 of the closed-model plan) for Wan2.1-VACE-14B (T2V, SRVG, MRVG) and
Phantom-Wan-14B (SRVG, MRVG); rows copy the 1.3B sibling's frozen row, only the model (and Phantom's task) change.
Repeat checks (enhancer-off baseline, plan section 3): `repeat_check.json`, seeded picks.

Rows copy the model's frozen main plan row (later corrections win, as D290); only MAY_DIFFER fields change.

    python -I pipeline/shared/build_ablation_d328.py              # checks, writes nothing
    python -I pipeline/shared/build_ablation_d328.py --ltx-texts  # writes enhanced_ltx.json from the D296 outputs
    python -I pipeline/shared/build_ablation_d328.py --write      # pipeline/configs/ablation_d328/
"""
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / 'pipeline/configs'
OUT = CONFIGS / 'ablation_d328'
RUN = 'ablation_d328'
SEED = 328
D1 = {'ltx_2_5': 'ltx', 'wan2_1_vace_1_3b': 'vace', 'cosmos3_edge': 'cosmos'}
REPEATS = {'ltx_2_5': 3, 'wan2_1_vace_1_3b': 5, 'cosmos3_edge': 5}
D2 = {  # new system -> (1.3B stem, tasks, model fields, extra row fields)
    'wan2_1_vace_14b': ('vace', ('T2V', 'SRVG', 'MRVG'),
                        {'id': 'Wan-AI/Wan2.1-VACE-14B', 'license': 'apache-2.0',
                         'revision': '539c162b1387eac9dc4c20bd3f74671309e76a4c'}, {}),
    'phantom_wan_14b': ('phantom', ('SRVG', 'MRVG'),
                        {'id': 'bytedance-research/Phantom', 'file': 'Phantom_Wan_14B.safetensors.index.json',
                         'revision': '926cb19b8273d3841edcf905ca4ddb57f8e43207'}, {'task': 's2v-14B'}),
}
MAY_DIFFER = {'run', 'job_id', 'seed', 'prompt', 'prompt_sha256', 'ablation_arm', 'enhancer', 'model', 'task'}
D296_OUT = ROOT / 'artifacts/judge_v2/analysis/enhancer_d290/out'
D296_JOBS = CONFIGS / 'ablation_d290/enhancer_jobs.jsonl'


def sha(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()


def norm(path):
    return {'A': 'path_a', 'B': 'path_b', None: 'single', 'None': 'single'}.get(path, path)


def base_rows(stem):
    rows = {}
    for folder in ('tier_a_20261010', 'tier_b_20261017', 'tier_c_20261017', 'd239_corrections_20261016', 'regen_d286_20261028'):
        p = CONFIGS / folder / f'{stem}.jsonl'
        for line in p.read_text(encoding='utf8').splitlines() if p.exists() else []:
            if line:
                r = json.loads(line)
                rows[(r['program_id'], norm(r['path']))] = r
    return rows


def path_prompts(row):
    return row['paths'] if isinstance(row.get('paths'), dict) and row['paths'] else {'single': row['prompt']}


def new_row(r, arm, prompt, extra=None):
    n = {**r, **(extra or {}), 'run': RUN, 'seed': 0, 'prompt': prompt, 'prompt_sha256': sha(prompt), 'ablation_arm': arm,
         'job_id': f"{RUN}_{arm}_{r['program_id']}_{r['path']}_seed0000"}
    assert {k for k in set(n) | set(r) if n.get(k) != r.get(k)} <= MAY_DIFFER, arm
    assert str(n.get('prompt_enhancement')) == 'False' and n['seed'] == 0
    return n


def ltx_texts():
    """enhanced_ltx.json from the D296 outputs (LTX-2.5's own recipe, deterministic)."""
    jobs = {j['id']: j for j in map(json.loads, D296_JOBS.read_text(encoding='utf8').splitlines()) if j['id'].startswith('ltx_2_5__')}
    out = {}
    for jid, j in sorted(jobs.items()):
        o = json.loads((D296_OUT / f'{jid}.json').read_text(encoding='utf8'))
        assert str(o['finished']) == 'True' and o['output'].strip(), jid
        _, item, path = jid.split('__')
        out[f'{item}|{path}'] = {'text': o['output'].strip(), 'enhancer': {
            'name': 'LTX-2.5 own recipe (D296)', 'llm': o['llm'], 'revision': o['revision'], 'source_prompt_sha256': sha(j['prompt']),
            'settings': {k: j[k] for k in ('gen', 'seed') if k in j}, 'd296_output': f'{D296_OUT.relative_to(ROOT).as_posix()}/{jid}.json'}}
    assert len(out) == 84, len(out)
    return out


def main(argv):
    index = {r['id']: r for r in map(json.loads, (ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines())}
    variants = [v for v in json.loads((CONFIGS / 'ablation_d290/variants.json').read_text(encoding='utf8')) if v['task'] == 'T2V']
    assert len(variants) == 84
    if '--ltx-texts' in argv:
        OUT.mkdir(exist_ok=True)
        (OUT / 'enhanced_ltx.json').write_text(json.dumps(ltx_texts(), indent=1, ensure_ascii=False) + '\n', encoding='utf8')
        print('written enhanced_ltx.json')
    plans, repeat = {}, {}
    for model, stem in D1.items():
        base = base_rows(stem)
        texts_file = OUT / f'enhanced_{stem}.json'
        texts = json.loads(texts_file.read_text(encoding='utf8')) if texts_file.exists() else None
        for v in variants:
            r = base[(v['item'], v['path'])]
            assert r['prompt'] == v['prompt'] == path_prompts(index[v['item']])[v['path']], (model, v['item'])
            plans.setdefault((stem, 'enh_off'), []).append(new_row(r, 'enh_off', r['prompt']))
            if texts is not None:
                t = texts[f"{v['item']}|{v['path']}"]
                assert t['enhancer']['source_prompt_sha256'] == r['prompt_sha256'] == sha(r['prompt'])
                plans.setdefault((stem, 'enh_on'), []).append(new_row(r, 'enh_on', t['text'], {'enhancer': t['enhancer']}))
        if texts is not None:
            assert len(plans[(stem, 'enh_on')]) == 84
        # repeat check: seeded picks among paths that have a same-condition baseline
        cands = sorted(f"{v['item']}|{v['path']}" for v in variants)
        if model == 'ltx_2_5':  # only paths with a D290 seed0_repeat on highq
            rep = {(json.loads(l)['program_id'], norm(json.loads(l)['path'])) for l in (CONFIGS / 'ablation_d290/ltx_seed0_repeat.jsonl').read_text(encoding='utf8').splitlines() if l}
            cands = [c for c in cands if tuple(c.split('|')) in rep]
            assert len(cands) == 84, len(cands)  # all 84 (single-path rows have path None)
            ref = 'ablation_d290 seed0_repeat output (highq)'
        else:
            ref = 'main-run output of record (artifacts/collected/<tier run>/' + model + ')'
        pick = sorted(random.Random(f'{SEED}|repeat|{model}').sample(cands, REPEATS[model]))
        repeat[model] = {'paths': pick, 'compare_with': ref, 'baseline_paths_if_equal': len(cands),
                         'rule': 'all picks byte-equal (SHA-256 of the video) -> reuse the baseline for its paths; else run every enh_off row'}
    gem = [json.loads(l) for l in (CONFIGS / 'closed_20261107/gemini.jsonl').read_text(encoding='utf8').splitlines() if l]
    s2 = sorted({(r['family'], r['program_id'], norm(r['path'])) for r in gem if int(r['rank']) <= 2})
    for model, (stem, tasks, mfields, extra) in D2.items():
        base = base_rows(stem)
        for fam, item, path in s2:
            if fam in tasks:
                r = base[(item, path)]
                assert r['prompt'] == path_prompts(index[item])[path], (model, item)
                plans.setdefault((model, 'scale'), []).append(new_row(r, 'scale', r['prompt'], {'model': mfields, **extra}))
    counts = {f'{a}|{b}': len(v) for (a, b), v in sorted(plans.items())}
    assert counts['wan2_1_vace_14b|scale'] == 48 and counts['phantom_wan_14b|scale'] == 32, counts
    assert all(counts[f'{s}|enh_off'] == 84 for s in D1.values()), counts
    print(json.dumps(counts))
    print(json.dumps(repeat, indent=1))
    if '--write' in argv:
        OUT.mkdir(exist_ok=True)
        for (a, b), rows in plans.items():
            with (OUT / f'{a}_{b}.jsonl').open('w', encoding='utf8', newline='\n') as f:
                f.writelines(json.dumps(r, sort_keys=True, ensure_ascii=False) + '\n' for r in rows)
        (OUT / 'repeat_check.json').write_text(json.dumps(repeat, indent=1) + '\n', encoding='utf8')
        files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.glob('*.json*')) if p.name != 'freeze.json'}
        (OUT / 'freeze.json').write_text(json.dumps({'run': RUN, 'decision': 'D328', 'seed': SEED, 'dataset_version': 'v2026-10-28',
                                                     'index_sha256': hashlib.sha256((ROOT / 'data/intake/index.jsonl').read_bytes()).hexdigest(),
                                                     'calls': counts, 'file_sha256': files}, indent=1) + '\n', encoding='utf8')
        print('written', OUT)


if __name__ == '__main__':
    main(sys.argv[1:])
