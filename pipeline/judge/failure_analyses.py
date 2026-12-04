#!/usr/bin/env python3
"""D290.4 failure analyses A1-A6, A8, A11, A14-A16 and the pairwise tests within a task, on the scores of record.

Judge numbers, status from G5 (A13 waits for the rating). Nothing here changes a score. Writes
artifacts/judge_v2/analysis/failure_analyses_d290.json. Run from the project root:

    python -B -X utf8 pipeline/judge/failure_analyses.py
"""
import collections
import glob
import json
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import os
VARIANT = ""
OUT = ROOT / ('artifacts/judge_v2/analysis/failure_analyses_d290' + ('_' + VARIANT if VARIANT else '') + '.json')
TASKS = ['T2V', 'SRVG', 'MRVG', 'TVE', 'RVE', 'TAE']
EDIT = {'TVE', 'RVE', 'TAE'}
READ_LAWS = {'Idempotence', 'Last-write-wins', 'Commutativity', 'Non-commutativity'}
BOOT, SEED = 2000, 0


def load():
    data = {}
    for f in sorted(glob.glob(str(ROOT / ('judge_results_' + VARIANT if VARIANT else 'judge_results') / '*/scores.json'))):
        d = json.loads(Path(f).read_text(encoding='utf8'))
        qs = collections.defaultdict(lambda: collections.defaultdict(list))
        for q in d['questions']:
            qs[q['item']][q['path']].append(q)
        data[d['model']] = {'items': {i['item']: i for i in d['items']}, 'q': qs}
    return data


def steps(path_qs):
    """The two event questions of a path in the order the path asks for (the order question names the first)."""
    ev = [q for q in path_qs if q['qid'].startswith('event:')]
    order = [q for q in path_qs if q['qid'] == 'order']
    if len(ev) != 2 or not order:
        return None
    first = [q for q in ev if order[0]['expected'] in q['question']]
    if len(first) != 1:
        return None
    return first[0], next(q for q in ev if q is not first[0]), order[0]


def rate(values):
    values = list(values)
    return {'n': len(values), 'rate': round(sum(values) / len(values), 4) if values else None}


def boot_diff(pairs, boot=BOOT, seed=SEED):
    """Percentile interval of the mean paired difference; pairs = {item: [(a, b), ...]}, resampled by item."""
    rng = random.Random(seed)
    keys = sorted(pairs)
    per = [(sum(a for a, _ in pairs[k]), sum(b for _, b in pairs[k]), len(pairs[k])) for k in keys]
    point = sum(p[0] - p[1] for p in per) / sum(p[2] for p in per)
    draws = []
    for _ in range(boot):
        pick = rng.choices(per, k=len(per))
        draws.append(sum(p[0] - p[1] for p in pick) / sum(p[2] for p in pick))
    draws.sort()
    return {'items': len(keys), 'diff': round(point, 4), 'ci': [round(draws[int(.025 * boot)], 4), round(draws[int(.975 * boot) - 1], 4)],
            'p_two_sided': round(min(1, 2 * min(sum(d <= 0 for d in draws), sum(d >= 0 for d in draws)) / boot), 4)}


def a1_a2(data):
    chain = collections.defaultdict(collections.Counter)
    pairs = collections.defaultdict(lambda: collections.defaultdict(list))
    for m, d in data.items():
        for item, paths in d['q'].items():
            i = d['items'][item]
            for p, qs in paths.items():
                s = steps(qs)
                if not s:
                    continue
                one, two, order = s
                finals = [q for q in qs if q['qid'].startswith('final:')]
                starts = [q for q in qs if q['qid'].startswith('start:')]
                brk = ('start' if not all(q['yes'] for q in starts) else 'step 1' if not one['yes'] else 'step 2' if not two['yes']
                       else 'order' if not order['yes'] else 'final' if not all(q['yes'] for q in finals) else 'none')
                for key in ('all', f'model:{m}', f"law:{i['law']}", f"task:{i['task']}"):
                    chain[key][brk] += 1
                for key in ('all', f'model:{m}', f"task:{i['task']}"):
                    pairs[key][f'{m}|{item}'].append((one['yes'], two['yes']))
    return {k: {b: round(c / sum(v.values()), 4) for b, c in v.most_common()} | {'n': sum(v.values())} for k, v in chain.items()}, \
        {k: boot_diff(v) for k, v in pairs.items()}


def a3(data):
    out = collections.defaultdict(collections.Counter)
    for m, d in data.items():
        for item, paths in d['q'].items():
            i = d['items'][item]
            if i['law'] not in ('Commutativity', 'Non-commutativity') or set(paths) != {'path_a', 'path_b'}:
                continue
            a, b = (next((q for q in paths[p] if q['qid'] == 'order'), None) for p in ('path_a', 'path_b'))
            if not a or not b:
                continue
            kind = ('both right' if a['judge_answer'] == a['expected'] and b['judge_answer'] == b['expected']
                    else 'neither step named in a path' if 'only one' in a['judge_answer'] or 'only one' in b['judge_answer']
                    else 'same step named first in both paths' if a['judge_answer'] == b['judge_answer'] else 'other')
            for key in ('all', f'model:{m}', f"law:{i['law']}"):
                out[key][kind] += 1
    return {k: {b: round(c / sum(v.values()), 4) for b, c in v.most_common()} | {'n': sum(v.values())} for k, v in out.items()}


def a4(data):
    out = collections.defaultdict(collections.Counter)
    for m, d in data.items():
        for item, paths in d['q'].items():
            i = d['items'][item]
            if i['law'] == 'Identity':
                continue
            for qs in paths.values():
                finals = [q for q in qs if q['qid'].startswith('final:')]
                events = [q for q in qs if q['qid'].startswith('event:')]
                if not finals or not events or not all(q['yes'] for q in finals):
                    continue
                kind = 'all events seen' if all(q['yes'] for q in events) else 'no event seen' if not any(q['yes'] for q in events) else 'some events seen'
                for key in ('all', f'model:{m}', f"law:{i['law']}", f"task:{i['task']}"):
                    out[key][kind] += 1
    return {k: {b: round(c / sum(v.values()), 4) for b, c in v.most_common()} | {'n_final_right': sum(v.values())} for k, v in out.items()}


def a5(data):
    pairs = collections.defaultdict(lambda: collections.defaultdict(list))
    for m, d in data.items():
        for item, paths in d['q'].items():
            if d['items'][item]['law'] != 'Last-write-wins':
                continue
            for qs in paths.values():
                s = steps(qs)
                if s:
                    for key in ('all', f'model:{m}'):
                        pairs[key][f'{m}|{item}'].append((s[0]['yes'], s[1]['yes']))
    return {k: {'first_write_seen': round(sum(a for v2 in v.values() for a, _ in v2) / sum(len(v2) for v2 in v.values()), 4),
                'last_write_seen': round(sum(b for v2 in v.values() for _, b in v2) / sum(len(v2) for v2 in v.values()), 4), **boot_diff(v)}
            for k, v in pairs.items()}


def a6(data):
    out = {}
    for m, d in data.items():
        for task in TASKS:
            rows = [q['yes'] for item, paths in d['q'].items() if d['items'][item]['task'] == task and task in EDIT
                    for qs in paths.values() for q in qs if q['score'] == 'scene']
            if rows:
                out[f'{m}|{task}'] = rate(rows)
    return out


def a7(data):
    """Reference questions by task and by number of references."""
    frozen = json.loads((ROOT / 'pipeline/configs/rule_records_v2/FROZEN.json').read_text(encoding='utf8'))['batches']
    kind = {}
    for batch in frozen:
        for r in json.loads((ROOT / f'pipeline/configs/rule_records_v2/{batch}.json').read_text(encoding='utf8'))['records']:
            kind[r['item_id']] = {f"stmt:{s['id']}" for s in r['statements'] if s['kind'] == 'reference'}
    index = {json.loads(l)['id']: json.loads(l) for l in (ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines() if l}
    out = collections.defaultdict(list)
    for m, d in data.items():
        for item, paths in d['q'].items():
            i = d['items'][item]
            if i['task'] not in ('SRVG', 'MRVG', 'RVE'):
                continue
            refs = sum(r['role'] == 'reference' for r in index[item]['reference_images'])
            for qs in paths.values():
                for q in qs:
                    if q['qid'] in kind[item]:
                        for key in (f"task:{i['task']}", f'references:{refs}', f"model:{m}|{i['task']}"):
                            out[key].append(q['yes'])
    return {k: rate(v) for k, v in sorted(out.items())}


def a10(data):
    """Prompt length against each score, within task, and the longest prompt in tokens of two tokenizers."""
    from transformers import AutoTokenizer  # only this analysis needs it
    index = [json.loads(l) for l in (ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines() if l]
    prompts = {(r['id'], k): p for r in index for k, p in (r['paths'] if isinstance(r.get('paths'), dict) and r['paths'] else {'single': r['prompt']}).items()}
    t5, gemma = AutoTokenizer.from_pretrained('google/umt5-xxl'), AutoTokenizer.from_pretrained('google/gemma-4-E2B-it')
    count = {k: len(t5(p).input_ids) for k, p in prompts.items()}
    long_g = max(len(gemma(p).input_ids) for p in prompts.values())
    per = collections.defaultdict(list)
    by_item = collections.defaultdict(list)
    for (item, _), v in count.items():
        by_item[item].append(v)
    for m, d in data.items():
        for item, i in d['items'].items():
            per[f"{i['task']}"].append((statistics.mean(by_item[item]), i['overall'], i['reported']['operation'], i['reported']['law']))
    cor = lambda a, b: round(statistics.correlation(a, b, method='ranked'), 3)
    return {'max_tokens_umt5': max(count.values()), 'max_tokens_gemma4': long_g, 'median_tokens_umt5': statistics.median(count.values()),
            'spearman_within_task': {t: {'n': len(v), 'overall': cor([x[0] for x in v], [x[1] for x in v]), 'operation': cor([x[0] for x in v], [x[2] for x in v]), 'law': cor([x[0] for x in v], [x[3] for x in v])} for t, v in sorted(per.items())}}


def a8(data):
    kinds = json.loads((ROOT / 'docs/evaluation/operation_kinds_20261024.json').read_text(encoding='utf8'))
    out = collections.defaultdict(list)
    model = collections.defaultdict(list)
    for r in kinds['rows']:  # k = 0, 1: first, second operation of Path A (or of the single path)
        for m, d in data.items():
            paths = d['q'].get(r['id'])
            qs = paths and (paths.get('path_a') or paths.get('single'))
            s = steps(qs) if qs else None  # Idempotence: the repeat is not asked (D284), so no pair of steps
            if s:
                out[r['kind']].append(s[r['k']]['yes'])
                model[f"{m}|{r['kind']}"].append(s[r['k']]['yes'])
    return {'by_kind': {k: rate(v) for k, v in sorted(out.items())}, 'by_model_kind': {k: rate(v) for k, v in sorted(model.items())}}


def a11(data):
    per = collections.defaultdict(list)
    for m, d in data.items():
        for item, i in d['items'].items():
            per[item].append(bool(i['success']))
    full = {k: v for k, v in per.items() if len(v) >= 3}
    return {'items': len(per), 'never_success': sorted(k for k, v in per.items() if not any(v)).__len__(),
            'never_success_by_law': collections.Counter(k.split('-')[1] for k, v in per.items() if not any(v)),
            'always_success_3plus_models': sorted(k for k, v in full.items() if all(v))}


def a14_a15(data):
    out = {}
    for m, d in data.items():
        for task in TASKS:
            its = [i for i in d['items'].values() if i['task'] == task]
            if not its:
                continue
            law, op, sc, vis = ([i['reported'][s] for i in its] for s in ('law', 'operation', 'scene', 'visual'))
            cor = lambda a, b: round(statistics.correlation(a, b), 3) if len(set(a)) > 1 and len(set(b)) > 1 else None
            out[f'{m}|{task}'] = {'operation': round(statistics.mean(op), 3), 'scene': round(statistics.mean(sc), 3), 'law': round(statistics.mean(law), 3),
                                  'visual': round(statistics.mean(vis), 3), 'r_op_scene': cor(op, sc), 'r_visual_law': cor(vis, law)}
    return out


def a16(data):
    """Second reading passes split into static (changed elements right from the first frame) and process (all events seen)."""
    out = collections.defaultdict(collections.Counter)
    for m, d in data.items():
        for item, paths in d['q'].items():
            i = d['items'][item]
            if i['law'] not in READ_LAWS:
                continue
            all_q = [q for qs in paths.values() for q in qs]
            finals = [q for q in all_q if q['qid'].startswith('final:')]
            if not finals or not all(q['yes'] for q in finals) or i['scores']['scene'] < 3:
                continue
            static = False
            for qs in paths.values():
                st = {q['qid'][6:]: q for q in qs if q['qid'].startswith('start:')}
                ch = [(st[q['qid'][6:]], q) for q in qs if q['qid'].startswith('final:') and q['qid'][6:] in st and st[q['qid'][6:]]['expected'] != q['expected']]
                static = static or (bool(ch) and all(s['judge_answer'] == e['expected'] for s, e in ch))
            events = all(q['yes'] for q in all_q if q['qid'].startswith('event:'))
            kind = 'static' if static else 'process' if events else 'partial'
            group = 'editing' if i['task'] in EDIT else 'generation'
            for key in ('all', f'group:{group}', f"task:{i['task']}", f'model:{m}'):
                out[key][kind] += 1
    return {k: dict(v) | {'n': sum(v.values())} for k, v in out.items()}


def holm(rows):
    order = sorted(rows, key=lambda r: r['p_two_sided'])
    worst = 0
    for n, r in enumerate(order):
        worst = max(worst, min(1, r['p_two_sided'] * (len(order) - n)))
        r['p_holm'] = round(worst, 4)


def pairwise(data):
    out = {}
    for task in TASKS:
        models = [m for m, d in data.items() if any(i['task'] == task for i in d['items'].values())]
        for score, get in (('overall', lambda i: i['overall']), ('success', lambda i: float(bool(i['success'])))):
            rows = []
            for n, a in enumerate(models):
                for b in models[n + 1:]:
                    its = [k for k, i in data[a]['items'].items() if i['task'] == task]
                    rows.append({'a': a, 'b': b, **boot_diff({k: [(get(data[a]['items'][k]), get(data[b]['items'][k]))] for k in its})})
            holm(rows)
            out[f'{task}|{score}'] = rows
    return out


def main():
    data = load()
    assert sum(len(d['items']) for d in data.values()) == 4860
    chain, step_gap = a1_a2(data)
    res = {'status': 'judge numbers; G5 status pending; provisional until the rating', 'a1_chain': chain, 'a2_step1_minus_step2': step_gap, 'a3_order': a3(data),
           'a4_final_right_by_events': a4(data), 'a5_last_write': a5(data), 'a6_scene_questions_editing': a6(data), 'a7_reference_questions': a7(data), 'a8_operation_kind': a8(data), 'a10_prompt_length': a10(data),
           'a11_items': a11(data), 'a14_a15': a14_a15(data), 'a16_second_reading_kind': a16(data), 'pairwise': pairwise(data)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1), encoding='utf8')
    for key in ('a1_chain', 'a2_step1_minus_step2', 'a3_order', 'a4_final_right_by_events', 'a5_last_write', 'a16_second_reading_kind'):
        print(key, json.dumps({k: v for k, v in res[key].items() if ':' not in k or k.startswith(('group', 'task'))})[:900])
    print('a8', json.dumps(res['a8_operation_kind'].get('by_kind', res['a8_operation_kind']))[:900])
    print('a11', json.dumps({k: v for k, v in res['a11_items'].items()})[:500])
    print('a7', json.dumps({k: v for k, v in res['a7_reference_questions'].items() if 'model' not in k}))
    print('a10', json.dumps(res['a10_prompt_length']))
    for k, rows in res['pairwise'].items():
        print(k, 'significant after Holm:', sum(r['p_holm'] < .05 for r in rows), 'of', len(rows))


if __name__ == '__main__':
    main()
