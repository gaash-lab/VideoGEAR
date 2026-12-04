#!/usr/bin/env python3
"""D290 ablation analysis; the rules are in docs/evaluation/ablation_plan_d290.md section 4a, fixed before any judge answer.

Judge numbers, no human labels, never in the scores of record. Baseline: seed 0 of the same paths judged on the ablation
judge lane (seed0_lane, added 2026-11-01 before any ablation answer); for LTX-2.5 the seed0_repeat arm (its seed 0 ran
on another host). Both against the seed 0 answers of record are reported as host change. Paired, item-clustered
bootstrap, Holm across the arms an outcome applies to; per model only intervals. Writes
artifacts/judge_v2/analysis/ablation_d290.json. From the project root:

    python -B -X utf8 pipeline/judge/ablation_analysis.py            # needs the results
    python -B -X utf8 pipeline/judge/ablation_analysis.py --check    # self-check, no results needed
"""
import collections
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline/judge'))
import failure_analyses as fa  # noqa: E402
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

CALLS = ROOT / 'pipeline/configs/judge_v2/calls'
VARIANT = ''
RESULTS = ROOT / ('artifacts/judge_v2/results/ablation_d290_g896_20261103' if VARIANT == 'g896' else 'artifacts/judge_v2/results/ablation_d290')
OUT = ROOT / f"artifacts/judge_v2/analysis/ablation_d290{'_g896' if VARIANT == 'g896' else ''}.json"
SCORES = ROOT / ('judge_results_g896' if VARIANT == 'g896' else 'judge_results')
BOOT, SEED = 10000, 247
ARMS = ('first_step', 'temporal', 'chain_second')
REFERENCE_KINDS = ('reference', 'cutout')


def marks(record, key, answers):
    """{qid: question with ok}, by the rule of report_results.py and stage2_v2."""
    out = {}
    for q in rv.questions(record, key):
        a = answers[q['qid']]
        q['answer'] = a
        q['ok'] = a == 'none' if q['type'] == 'severity' else s2.order_ok(q, answers) if q['type'] == 'order' else a == q['expected']
        out[q['qid']] = q
    return out


def seen(event, qs):
    """True or False; None when the question is not asked (no-op step, repeat)."""
    q = qs.get(f"event:{event['id']}")
    return q['ok'] if q else None


def scene_ok(record, qs, drop_reference=False, drop_start_source=False):
    """Scene at least 3 of 5. A text-interface step has no reference; a chain call starts from the first step's result."""
    drop = set()
    for st in record['statements']:
        if (drop_reference and st['kind'] in REFERENCE_KINDS) or (drop_start_source and st['kind'] == 'source' and rv.scope(st) == 'start'):
            drop.add(f"stmt:{st['id']}")
    return s2.grade([q for q in qs.values() if q['score'] == 'scene' and q['qid'] not in drop]) >= 3


def first_step_reading(record, key, alone, two, final_only=False):
    """first_step output `alone` against the seed 0 two-step output `two` (plan 4a). Non-commutativity records state no
    value for a step alone (`sets` empty), so there the step question stands in for the end state (plan 4a, added
    2026-10-31 before any judge answer). A final-only path: the final answer must have left the start value."""
    path = record['paths'][key]
    event = path['events'][0]
    sets = event['sets']
    step_alone, step_two = seen(event, alone), seen(event, two)
    if final_only:
        end = all(alone[f"final:{s['id']}"]['answer'] not in (record['start'][s['id']], rv.CANNOT_TELL, rv.ELSE) for s in record['slots'])
    elif sets:
        end = all(alone[f'final:{s}']['answer'] == v for s, v in sets.items())
    else:
        end = step_alone
    if end is None:  # no-op first step on a Non-commutativity path: nothing to read
        return None
    kept = step_two is True or (bool(sets) and all(path['final'][s] == v and two[f'final:{s}']['answer'] == v for s, v in sets.items()))
    kind = 'base skill missing' if not end else 'kept' if kept else 'static' if step_alone is False else 'composition failure'
    second = next((seen(e, alone) for e in path['events'][1:]), None)
    return {'end_state': end, 'step_seen': None if final_only else step_alone, 'two_step_kept': kept, 'kind': kind, 'leak': second, 'value_from_record': bool(sets)}


def start_final(record, key, qs):
    """Start and final right on the same changed element; None for Inverse and any path with no changed element, since a
    video in which nothing happens would pass (the second reading of D290 leaves Inverse out for the same reason)."""
    path = record['paths'][key]
    changed = [s['id'] for s in record['slots'] if record['start'][s['id']] != path['final'][s['id']]]
    if record['law'] == 'Inverse' or not changed:
        return None
    return all(qs[f'start:{s}']['ok'] and qs[f'final:{s}']['ok'] for s in changed)


def finals_ok(qs):
    return all(q['ok'] for q in qs.values() if q['qid'].startswith('final:'))


def events_ok(qs):
    ev = [q['ok'] for q in qs.values() if q['qid'].startswith('event:')]
    return all(ev) if ev else None


def compare(rows):
    """rows: (model, item, arm value, base value), both not None. Pooled diff by item, and per model an interval."""
    rows = [r for r in rows if r[2] is not None and r[3] is not None]
    if not rows:
        return None

    def pairs(subset):
        out = collections.defaultdict(list)
        for _, item, a, b in subset:
            out[item].append((a, b))
        return out

    res = {'paths': len(rows), 'arm': round(sum(r[2] for r in rows) / len(rows), 4), 'base': round(sum(r[3] for r in rows) / len(rows), 4),
           **fa.boot_diff(pairs(rows), BOOT, SEED), 'per_model': {}}
    for model in sorted({r[0] for r in rows}):
        one = fa.boot_diff(pairs([r for r in rows if r[0] == model]), BOOT, SEED)
        one.pop('p_two_sided')
        res['per_model'][model] = one
    return res


def analyse(records, answers, variants, base_of):
    """answers = {(arm, model, item, key): {qid: answer}}; base_of(model) names the baseline arm of a model."""
    marked = {k: marks(records[k[2]], k[3], v) for k, v in answers.items()}
    rows = collections.defaultdict(list)
    kinds = collections.defaultdict(collections.Counter)
    left_out = collections.Counter()
    verdicts = collections.defaultdict(list)
    for (arm, model, item, key), qs in marked.items():
        base = marked.get((base_of(model), model, item, key))
        if arm not in ARMS or base is None:
            continue
        record, v = records[item], variants[(item, key)]
        law = record['law']
        if arm == 'first_step':
            r = first_step_reading(record, key, qs, base, v['analysis_reads_final_only'])
            if r is None:
                left_out['first_step no-op first step'] += 1
                continue
            drop = v['first_step_uses_reference'] is False
            rows['first_step|end_state'].append((model, item, r['end_state'], r['two_step_kept']))
            rows['first_step|step_seen'].append((model, item, r['step_seen'], seen(record['paths'][key]['events'][0], base)))
            rows['first_step|scene'].append((model, item, scene_ok(record, qs, drop), scene_ok(record, base, drop)))
            for group in ('all', f'model:{model}', f'law:{law}'):
                kinds[group][r['kind']] += 1
                if r['leak'] is not None:
                    kinds[group]['second step leaked'] += r['leak']
                    kinds[group]['second step asked'] += 1
            verdicts[arm].append((model, item, key, r['end_state'], r['two_step_kept']))
        elif arm == 'temporal':
            sf, bf = start_final(record, key, qs), start_final(record, key, base)
            if sf is None:
                left_out['temporal Inverse or no changed element'] += 1
            rows['temporal|start_final'].append((model, item, sf, bf))
            rows['temporal|end_state'].append((model, item, finals_ok(qs), finals_ok(base)))
            rows['temporal|step_seen'].append((model, item, events_ok(qs), events_ok(base)))
            verdicts[arm].append((model, item, key, sf, bf))
        else:
            drop = v['second_step_uses_reference'] is False
            first = marked.get(('first_step', model, item, key))
            read = first and first_step_reading(record, key, first, base, v['analysis_reads_final_only'])
            first_ok = bool(read and read['end_state'])
            ok = finals_ok(qs) and scene_ok(record, qs, drop, True)
            if law == 'Inverse':  # counts only if the first call changed it, else nothing happened
                kinds['chain Inverse'][f'first call changed: {ok}' if first_ok else 'first call did not change: not counted'] += 1
                continue
            rows['chain_second|end_state'].append((model, item, ok, finals_ok(base) and scene_ok(record, base, drop, True)))
            kinds['chain, first call right' if first_ok else 'chain, first call wrong'][f'second reading {ok}'] += 1
            verdicts[arm].append((model, item, key, ok, finals_ok(base)))
    res = {'status': 'judge numbers, no human labels; never in the scores of record', 'left_out': dict(left_out), 'kinds': {k: dict(v) for k, v in kinds.items()}, 'tests': {}}
    for outcome in ('end_state', 'step_seen', 'start_final', 'scene'):
        family = {a: compare(rows[f'{a}|{outcome}']) for a in ARMS if rows.get(f'{a}|{outcome}')}
        family = {a: c for a, c in family.items() if c}
        fa.holm(list(family.values()))
        for a, c in family.items():
            res['tests'][f'{a}|{outcome}'] = c
    res['seeds'] = seed_reading(records, answers, marked, base_of)
    rng = random.Random(SEED)
    res['changed_verdict_sample'] = {a: rng.sample(c, min(20, len(c))) for a, c in ((a, [v for v in vs if v[3] != v[4]]) for a, vs in sorted(verdicts.items()))}
    return res


def item_scores(records, answers, arm):
    """(model, item) -> stage 2 score of an item when the arm holds all its paths."""
    group = collections.defaultdict(dict)
    for (a, model, item, key), v in answers.items():
        if a == arm:
            group[(model, item)][key] = v
    return {k: s2.score(records[k[1]], v) for k, v in group.items() if set(v) == set(rv.path_keys(records[k[1]]['law']))}


def seed_reading(records, answers, marked, base_of):
    outcomes = {'final_right': finals_ok, 'steps_seen': events_ok}
    arms = sorted({k[0] for k in answers})
    res = {'rate': {}, 'agreement': {}, 'floor': {}, 'by_model_task': {}, 'order_shared_items': {}, 'host_change': {}}
    for arm in arms:
        scores = item_scores(records, answers, arm)
        if scores and arm not in ARMS:
            table = collections.defaultdict(list)
            by_task = collections.defaultdict(lambda: collections.defaultdict(dict))
            for (model, item), s in scores.items():
                table[f"{model}|{records[item]['task']}"].append(s)
                by_task[records[item]['task']][model][item] = s['overall']
            res['by_model_task'][arm] = {k: {'items': len(v), 'success': round(sum(s['success'] for s in v) / len(v), 4), 'overall': round(sum(s['overall'] for s in v) / len(v), 4)}
                                         for k, v in sorted(table.items())}
            for task, models in by_task.items():  # models take nested item lists (plan section 2), so the smallest list is shared
                shared = set.intersection(*(set(v) for v in models.values()))
                if len(models) > 1 and shared:
                    res['order_shared_items'][f'{arm}|{task}'] = {'items': len(shared), 'overall': {m: round(sum(v[i] for i in shared) / len(shared), 4) for m, v in sorted(models.items())}}
    for name, get in outcomes.items():
        floor = []
        for (arm, model, item, key), qs in marked.items():
            if arm in ('seed1', 'seed2'):
                base = marked.get((base_of(model), model, item, key))
                if base:
                    floor.append((model, item, get(qs), get(base)))
        res['floor'][name] = compare(floor)
        for a, b in (('seed0', 'seed1'), ('seed0', 'seed2'), ('seed1', 'seed2')):
            same = []
            for (arm, model, item, key), qs in marked.items():
                other = marked.get((b, model, item, key))
                if arm == (base_of(model) if a == 'seed0' else a) and other and get(qs) is not None and get(other) is not None:
                    same.append(get(qs) == get(other))
            if same:
                res['agreement'][f'{name}|{a}|{b}'] = {'paths': len(same), 'agree': round(sum(same) / len(same), 4)}
        for lane in ('seed0_repeat', 'seed0_lane'):  # same seed and video settings, judged or generated on the ablation lane
            host = [(model, item, get(qs), get(marked[('seed0', model, item, key)])) for (arm, model, item, key), qs in marked.items()
                    if arm == lane and ('seed0', model, item, key) in marked]
            if host:
                res['host_change'][f'{name}|{lane}'] = compare(host)
    return res


def load_all():
    frozen = json.loads((ROOT / 'pipeline/configs/rule_records_v2/FROZEN.json').read_text(encoding='utf8'))
    variants = {(v['item'], v['path']): v for v in json.loads((ROOT / 'pipeline/configs/ablation_d290/variants.json').read_text(encoding='utf8'))}
    records, answers, problems = {}, {}, []
    plans = sorted(CALLS.glob('abl_d290_*.json'))
    for p in plans:
        plan = json.loads(p.read_text(encoding='utf8'))
        recs = rv.load(ROOT / f"pipeline/configs/rule_records_v2/{plan['records_batch']}.json")
        if plan['records_sha256'] != frozen['batches'][plan['records_batch']]['sha256']['records']:
            problems.append(f'{p.name}: built from other records')
        for c in plan['calls']:
            records[c['item']] = recs[c['item']]
            f = RESULTS / plan['records_batch'] / f"{c['call_id']}.json"
            if not f.exists():
                problems.append(f"{c['call_id']}: no result")
                continue
            r = json.loads(f.read_text(encoding='utf8'))
            want = {q['qid']: q for q in rv.questions(recs[c['item']], c['path_key'])}
            bad = r['status'] != 'complete' or r['call'].get('video_sha256') != c['video_sha256'] or r['template'] != 'stage1_template_v6' \
                or r['thinking'] != {'enable_thinking': False} or set(r['answers']) != set(want) or any(a not in want[q]['options'] for q, a in r['answers'].items())
            if bad:
                problems.append(f"{c['call_id']}: result fails the checks of report_results.py")
                continue
            answers[(c['arm'], c['model'], c['item'], c['path_key'])] = r['answers']
    have = {k[1:] for k in answers}  # a model's seed 0 only on its own ablation paths, or seed tables mix item sets
    for model in {k[1] for k in answers}:
        d = json.loads((SCORES / model / 'scores.json').read_text(encoding='utf8'))
        for q in d['questions']:
            if (model, q['item'], q['path']) in have:
                answers.setdefault(('seed0', model, q['item'], q['path']), {})[q['qid']] = q['judge_answer']
    return records, answers, variants, problems


def check():
    record = {'item_id': 'TVE-LWW-90', 'task': 'TVE', 'law': 'Last-write-wins', 'relation': None, 'start': {'c': 'pink'},
              'slots': [{'id': 'c', 'question': 'Colour?', 'values': ['pink', 'blue', 'green', rv.ELSE], 'count': False}],
              'paths': {'single': {'events': [{'id': 'a', 'text': 'To blue.', 'sets': {'c': 'blue'}, 'details': []}, {'id': 'b', 'text': 'To green.', 'sets': {'c': 'green'}, 'details': []}], 'final': {'c': 'green'}}},
              'statements': [{'id': 'src', 'kind': 'source', 'text': 'Pink sign.', 'weight': 'core', 'when': 'start'}, {'id': 'extra', 'kind': 'nothing_extra', 'text': 'Nothing else.', 'weight': 'core'}]}

    def ans(final='green', a='yes', b='yes', start='pink', src='yes', extra='yes', order='To blue.'):
        return {'start:c': start, 'final:c': final, 'event:a': a, 'event:b': b, 'order': order, 'stmt:src': src, 'stmt:extra': extra, 'visual:distortion': 'none', 'visual:broken_frames': 'none', 'visual:morph': 'none'}

    def read(alone, two):
        return first_step_reading(record, 'single', marks(record, 'single', alone), marks(record, 'single', two))

    # 1 alone right and shown, two-step never showed it: composition failure, not base skill
    r = read(ans('blue', b='no'), ans('pink', 'no', 'no'))
    assert r['kind'] == 'composition failure' and r['end_state'] and not r['two_step_kept'] and r['leak'] is False, r
    # 2 alone wrong: base skill missing, whatever the two-step video did
    assert read(ans('pink', 'no', 'no'), ans('pink', 'no', 'no'))['kind'] == 'base skill missing'
    # 3 end state right, no step seen, in both: static, not composition
    assert read(ans('blue', 'no', 'no'), ans('pink', 'no', 'no'))['kind'] == 'static'
    # 4 two-step showed the step: kept. The second step in the first_step output is a leak
    r = read(ans('blue'), ans('green'))
    assert r['kind'] == 'kept' and r['leak'] is True, r
    # 5 no value for a step alone (Non-commutativity): the step question stands in
    nc = json.loads(json.dumps(record))
    nc['paths']['single']['events'][0]['sets'] = {}
    r = first_step_reading(nc, 'single', marks(nc, 'single', ans('pink')), marks(nc, 'single', ans('pink', 'no', 'no')))
    assert r['end_state'] is True and not r['value_from_record'] and r['kind'] == 'composition failure', r
    # 6 final only: the final must leave the start value
    r = first_step_reading(record, 'single', marks(record, 'single', ans('pink')), marks(record, 'single', ans('pink')), True)
    assert r['end_state'] is False and r['step_seen'] is None, r
    # 7 start and final on the changed element; Inverse and no-change paths are out
    assert start_final(record, 'single', marks(record, 'single', ans('green'))) is True
    assert start_final(record, 'single', marks(record, 'single', ans('green', start='blue'))) is False
    inv = {**record, 'law': 'Inverse'}
    assert start_final(inv, 'single', marks(inv, 'single', ans('pink'))) is None
    # 8 chain scene: the start statement of the original source does not count, the rest does
    qs = marks(record, 'single', ans('green', src='no'))
    assert scene_ok(record, qs, drop_start_source=True) and s2.grade([q for q in qs.values() if q['score'] == 'scene']) == 3
    assert not scene_ok(record, marks(record, 'single', ans('green', extra='no')), drop_start_source=True)
    # 9 whole flow on a small fake set: arm wins over base, Holm is filled, sample holds the changed verdict
    variants = {('TVE-LWW-90', 'single'): {'analysis_reads_final_only': False, 'first_step_uses_reference': None, 'second_step_uses_reference': None}}
    answers = {('seed0', 'm', 'TVE-LWW-90', 'single'): ans('pink', 'no', 'no'), ('first_step', 'm', 'TVE-LWW-90', 'single'): ans('blue', b='no'),
               ('temporal', 'm', 'TVE-LWW-90', 'single'): ans('green'), ('chain_second', 'm', 'TVE-LWW-90', 'single'): ans('green', src='no'),
               ('seed1', 'm', 'TVE-LWW-90', 'single'): ans('pink', 'no', 'no')}
    res = analyse({'TVE-LWW-90': record}, answers, variants, lambda m: 'seed0')
    t = res['tests']
    assert t['first_step|end_state']['arm'] == 1 and t['first_step|end_state']['base'] == 0 and 'p_holm' in t['chain_second|end_state'], t
    assert res['kinds']['all']['composition failure'] == 1 and res['seeds']['floor']['final_right']['arm'] == 0
    assert res['changed_verdict_sample']['temporal'], res['changed_verdict_sample']
    print('check OK')


def main():
    if '--check' in sys.argv:
        return check()
    records, answers, variants, problems = load_all()
    if problems:
        print(len(problems), 'problems, first:', problems[:5])
    res = analyse(records, answers, variants, lambda m: 'seed0_repeat' if m == 'ltx_2_5' else 'seed0_lane')
    res['problems'] = problems
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1), encoding='utf8')
    for k, c in res['tests'].items():
        print(k, c['paths'], 'arm', c['arm'], 'base', c['base'], 'diff', c['diff'], c['ci'], 'holm', c.get('p_holm'))
    print(json.dumps(res['kinds'].get('all')), res['left_out'])


if __name__ == '__main__':
    main()
