#!/usr/bin/env python3
"""Chained calls scored strictly (reviewer request, 2026-11-16; a reading added after the D290 results, not in plan 4a).

The D290 chained test (ablation_analysis.py) reads only the second reading of the second call. Here the two calls of a
chain are scored as one path with the rules of record (stage2_v2.score): call 1 is the first-step call, call 2 the
chained call on its output. Each question is read from the call where its content happens:
  start values and the first step (with its details)       -> call 1
  the later step (with its details) and the final values   -> call 2
  statements: scope "start" -> call 1, "end" -> call 2, "whole" and "visible" -> yes only when both calls say yes
  order -> the expected step, which the two calls fix by construction; order_ok still needs both steps seen
  visual -> call 2 (not part of Success or Law)
Paired laws need both paths of an item. Paths whose first-step call cannot be read (`analysis_reads_final_only`) are
left out. Baseline: the one-call seed 0 answers of the same model, items and paths (ablation lane), the same rules.
Judge numbers only. Writes artifacts/judge_v2/analysis/chain_strict[_g896].json. From the project root:

    python -B -X utf8 pipeline/judge/chain_strict.py
    python -B -X utf8 pipeline/judge/chain_strict.py --check
"""
import collections
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline/judge'))
import ablation_analysis as aa  # noqa: E402
import failure_analyses as fa  # noqa: E402
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

VARIANT = ''
OUT = ROOT / f"artifacts/judge_v2/analysis/chain_strict{'_g896' if VARIANT == 'g896' else ''}.json"
BASE = 'seed0_lane'  # the chained models (three editors) all use the ablation-lane seed 0


def compose(record, key, a1, a2):
    """One answer set for path `key` from call 1 (`a1`) and call 2 (`a2`)."""
    events = record['paths'][key]['events']
    first = events[0]['id']
    stmts = {f"stmt:{st['id']}": rv.scope(st) for st in record['statements']}
    out = {}
    for q in rv.questions(record, key):
        qid = q['qid']
        if qid.startswith('start:'):
            out[qid] = a1[qid]
        elif qid.startswith('final:') or qid.startswith('visual:'):
            out[qid] = a2[qid]
        elif qid.startswith(('event:', 'detail:')):
            out[qid] = a1[qid] if qid.split(':')[1] == first else a2[qid]
        elif qid == 'order':
            out[qid] = q['expected']
        elif qid.startswith('stmt:'):
            sc = stmts[qid]
            if sc == 'start':
                out[qid] = a1[qid]
            elif sc == 'end':
                out[qid] = a2[qid]
            else:
                out[qid] = rv.YES if a1[qid] == rv.YES and a2[qid] == rv.YES else (a1[qid] if a1[qid] != rv.YES else a2[qid])
        else:
            raise ValueError(f'unhandled question {qid}')
    return out


def analyse(records, answers, variants):
    """answers = {(arm, model, item, key): {qid: answer}}."""
    groups = collections.defaultdict(dict)
    for (arm, model, item, key) in answers:
        if arm == 'chain_second':
            groups[(model, item)][key] = True
    rows, left_out = [], collections.Counter()
    for (model, item), have in sorted(groups.items()):
        record = records[item]
        keys = rv.path_keys(record['law'])
        if set(have) != set(keys):
            left_out['pair with one chained path'] += 1
            continue
        if any(variants[(item, k)]['analysis_reads_final_only'] for k in keys):
            left_out['first-step call cannot be read'] += 1
            continue
        need = [(a, model, item, k) for k in keys for a in ('first_step', 'chain_second', BASE)]
        if any(n not in answers for n in need):
            left_out['missing answers'] += 1
            continue
        chain = s2.score(record, {k: compose(record, k, answers[('first_step', model, item, k)], answers[('chain_second', model, item, k)]) for k in keys})
        base = s2.score(record, {k: answers[(BASE, model, item, k)] for k in keys})
        rows.append({'model': model, 'item': item, 'law': record['law'], 'task': record['task'],
                     'chain': {'success': chain['success'], 'law': chain['reported']['law'], 'operation': chain['reported']['operation']},
                     'base': {'success': base['success'], 'law': base['reported']['law'], 'operation': base['reported']['operation']}})
    res = {'status': 'judge numbers, no human labels; a reading added after the D290 results (reviewer request 2026-11-16)',
           'units': len(rows), 'left_out': dict(left_out), 'tests': {}, 'by_model': {}, 'by_law': {}}
    for outcome in ('success', 'law', 'operation'):
        pairs = collections.defaultdict(list)
        for r in rows:
            pairs[r['item']].append((float(r['chain'][outcome]), float(r['base'][outcome])))
        n = len(rows)
        res['tests'][outcome] = {'chain': round(sum(r['chain'][outcome] for r in rows) / n, 4),
                                 'one_call': round(sum(r['base'][outcome] for r in rows) / n, 4), **fa.boot_diff(pairs)}
    for name, key in (('by_model', 'model'), ('by_law', 'law')):
        for g in sorted({r[key] for r in rows}):
            sub = [r for r in rows if r[key] == g]
            res[name][g] = {'units': len(sub), **{f'{o}_{w}': round(sum(r[w][o] for r in sub) / len(sub), 4)
                                                  for o in ('success', 'law') for w in ('chain', 'base')}}
    res['rows'] = rows
    return res


def check():
    record = {'item_id': 'TVE-LWW-90', 'task': 'TVE', 'law': 'Last-write-wins', 'relation': None,
              'start': {'c': 'pink'},
              'slots': [{'id': 'c', 'question': 'What colour is the cup?', 'values': ['pink', 'blue', 'green']}],
              'paths': {'single': {'final': {'c': 'green'}, 'events': [
                  {'id': 'e1', 'text': 'The cup turns blue.', 'details': [], 'sets': {'c': 'blue'}},
                  {'id': 'e2', 'text': 'The cup turns green.', 'details': [], 'sets': {'c': 'green'}}]}},
              'statements': [{'id': 's1', 'kind': 'no_change', 'text': 'The table stays.', 'weight': 'core', 'when': 'whole'},
                             {'id': 's2', 'kind': 'scene', 'text': 'A cup on a table.', 'weight': 'core', 'when': 'start'}]}
    qs = rv.questions(record, 'single')
    base = {q['qid']: (q['expected'] if q['type'] in ('value', 'yesno', 'order') else 'none') for q in qs}
    a1 = dict(base, **{'final:c': 'blue', 'event:e2': rv.NO})       # call 1: first step only, ends blue
    a2 = dict(base, **{'start:c': 'blue', 'event:e1': rv.NO})       # call 2: from blue, second step only
    c = compose(record, 'single', a1, a2)
    assert c['start:c'] == 'pink' and c['final:c'] == 'green' and c['event:e1'] == rv.YES and c['event:e2'] == rv.YES, c
    assert s2.score(record, {'single': c})['success'] is True
    a2_bad = dict(a2, **{'stmt:s1': rv.NO})                         # the table changed in call 2: whole-video law statement fails
    assert s2.score(record, {'single': compose(record, 'single', a1, a2_bad)})['success'] is False
    a1_bad = dict(a1, **{'event:e1': rv.NO})                         # first step not seen in call 1: order and step fail
    assert s2.score(record, {'single': compose(record, 'single', a1_bad, a2)})['success'] is False
    print('check ok')


def main():
    if '--check' in sys.argv:
        return check()
    records, answers, variants, problems = aa.load_all()
    if problems:
        print(len(problems), 'problems, first:', problems[:5])
    res = analyse(records, answers, variants)
    res['problems'] = problems
    OUT.write_text(json.dumps(res, indent=1), encoding='utf8')
    print('units', res['units'], 'left out', res['left_out'])
    for k, v in res['tests'].items():
        print(k, 'chain', v['chain'], 'one call', v['one_call'], 'diff', v['diff'], v['ci'], 'p', v['p_two_sided'])
    for k in ('by_model', 'by_law'):
        for g, v in res[k].items():
            print(k, g, v)


if __name__ == '__main__':
    main()
