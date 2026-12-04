#!/usr/bin/env python3
"""D328 readout, as fixed before any output (docs/evaluation/supplement_arms_d328.md section 5).

D1 (enhancer, T2V), per model, enh_off against enh_on on the same paths:
  path level: start-state pass (all start questions of the path right), first-step pass (the first event seen);
  exact McNemar (two-sided) on the paired paths.
  item level (stage2_v2.score when an arm holds all paths of the item): Success (exact McNemar by item), Law and
  Operation (paired bootstrap of the mean difference, 2,000 draws, seed 0, by item).
D2 (scale), per task: the 14B model against its 1.3B sibling of record (judge_results) on the same items: Success
  (McNemar), Law, Operation, Scene, Visual (bootstrap); Gemini Omni 1.2 Flash (native arm of S2) beside them, no test.
  Reported apart (eighth and ninth addenda to D328): S2 (the plan, rank <= 2; whole model complete) and S5 (S2 plus the
  rank 3-5 plans, per task; a task block counts only with all its paths; Gemini beside S2 only).
D1 extension (sixth addendum to D328): Cosmos3-Edge on all 240 T2V paths, the core (enh_off/enh_on) pooled with the
  extension (ext_off/ext_on) under the same reads and tests; reported beside the 84-path core only when complete.
Also carried for the tables: the enhancer-text counts with the D296 questions (enhanced_read_d296.json) and the VACE
  repeatability record (vace_repeat_all84.json). D3 was dropped before any output (seventh addendum).
Judge results: round ablation_d328 (judge of record v6, grid 896, whole H100). Every result passes the checks of
report_results.py. Only complete blocks are reported (no generation hard stop since the tenth addendum; blocks not done at the wrap-up are not reported);
an incomplete block says so.

    python -B -X utf8 pipeline/judge/d328_analysis.py      # -> artifacts/judge_v2/analysis/d328/readout.json
"""
import collections
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline/judge'))
import ablation_analysis as aa  # noqa: E402  (marks: the rule of report_results.py)
import failure_analyses as fa  # noqa: E402
import records_v2 as rv  # noqa: E402
import stage2_v2 as s2  # noqa: E402

CALLS = ROOT / 'pipeline/configs/judge_v2/calls'
RES = ROOT / 'artifacts/judge_v2/results'
OUT = ROOT / 'artifacts/judge_v2/analysis/d328/readout.json'
BOOT, SEED = 2000, 0
D1 = ('ltx_2_5', 'wan2_1_vace_1_3b', 'cosmos3_edge')
D2 = {'wan2_1_vace_14b': 'wan2_1_vace_1_3b', 'phantom_wan_14b': 'phantom_wan_1_3b'}
PLAN_PATHS = {'ltx_2_5': 84, 'wan2_1_vace_1_3b': 84, 'cosmos3_edge': 84, 'wan2_1_vace_14b': 48, 'phantom_wan_14b': 32}
D2_PLANS = {'wan2_1_vace_14b': (['wan2_1_vace_14b_scale'], ['wan2_1_vace_14b_scale5', 'wan2_1_vace_14b_scale5_t2v']),
            'phantom_wan_14b': (['phantom_wan_14b_scale'], ['phantom_wan_14b_scale5'])}
PATH_KEY = {'A': 'path_a', 'B': 'path_b', None: 'single'}
EXT_PATHS = 240
EXT_ARMS = {'ext_on': 'enh_on', 'ext_off': 'enh_off'}


def mcnemar(pairs):
    """Exact two-sided McNemar on [(a, b)] booleans: binomial test of the discordant pairs."""
    b = sum(1 for x, y in pairs if x and not y)
    c = sum(1 for x, y in pairs if y and not x)
    n = b + c
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)
    return {'pairs': len(pairs), 'a_rate': round(sum(x for x, _ in pairs) / len(pairs), 4) if pairs else None,
            'b_rate': round(sum(y for _, y in pairs) / len(pairs), 4) if pairs else None,
            'a_only': b, 'b_only': c, 'p_exact': round(p, 4)}


def boot(rows):
    """rows: [(item, a, b)] -> paired bootstrap of mean(a - b), resampled by item."""
    pairs = collections.defaultdict(list)
    for item, a, b in rows:
        pairs[item].append((a, b))
    return fa.boot_diff(pairs, BOOT, SEED) if pairs else None


def load_round(prefix, round_name, arm_filter=None):
    """{(arm, model, item, key): answers} from the plans `prefix*.json`, with the checks of report_results.py."""
    frozen = json.loads((ROOT / 'pipeline/configs/rule_records_v2/FROZEN.json').read_text(encoding='utf8'))
    records, answers, problems = {}, {}, []
    for p in sorted(CALLS.glob(prefix + '*.json')):
        plan = json.loads(p.read_text(encoding='utf8'))
        recs = rv.load(ROOT / f"pipeline/configs/rule_records_v2/{plan['records_batch']}.json")
        if plan['records_sha256'] != frozen['batches'][plan['records_batch']]['sha256']['records']:
            problems.append(f'{p.name}: built from other records')
        for c in plan['calls']:
            arm = c.get('arm') or c['call_id'].split('__')[0]
            if arm_filter and arm != arm_filter:
                continue
            records[c['item']] = recs[c['item']]
            f = RES / round_name / plan['records_batch'] / f"{c['call_id']}.json"
            if not f.exists():
                problems.append(f"{c['call_id']}: no result")
                continue
            r = json.loads(f.read_text(encoding='utf8'))
            want = {q['qid']: q for q in rv.questions(recs[c['item']], c['path_key'])}
            if r['status'] != 'complete' or r['call'].get('video_sha256') != c['video_sha256'] or r['template'] != 'stage1_template_v6' \
                    or r['thinking'] != {'enable_thinking': False} or set(r['answers']) != set(want) \
                    or any(a not in want[q]['options'] for q, a in r['answers'].items()):
                problems.append(f"{c['call_id']}: result fails the checks of report_results.py")
                continue
            answers[(arm, c['model'], c['item'], c['path_key'])] = r['answers']
    return records, answers, problems


def item_scores(records, answers, arm, model):
    group = collections.defaultdict(dict)
    for (a, m, item, key), v in answers.items():
        if a == arm and m == model:
            group[item][key] = v
    return {i: s2.score(records[i], v) for i, v in group.items() if set(v) == set(rv.path_keys(records[i]['law']))}


def path_reads(record, key, answers):
    qs = aa.marks(record, key, answers)
    starts = [q['ok'] for q in qs.values() if q['qid'].startswith('start:')]
    first = aa.seen(record['paths'][key]['events'][0], qs) if record['paths'][key]['events'] else None
    return {'start': all(starts) if starts else None, 'first_step': first}


def pool_ext(answers, model='cosmos3_edge'):
    """The model's core answers with the extension arms renamed to enh_on / enh_off (paths never overlap)."""
    out = {k: v for k, v in answers.items() if k[1] == model and k[0] in ('enh_on', 'enh_off')}
    for k, v in answers.items():
        if k[1] == model and k[0] in EXT_ARMS:
            new = (EXT_ARMS[k[0]],) + k[1:]
            assert new not in out, f'extension path also in the core: {k}'
            out[new] = v
    return out


def d1(records, answers):
    return {model: d1_one(records, answers, model, PLAN_PATHS[model]) for model in D1}


def d1_one(records, answers, model, need):
    on_keys = {k[2:] for k in answers if k[0] == 'enh_on' and k[1] == model}
    off_keys = {k[2:] for k in answers if k[0] == 'enh_off' and k[1] == model}
    if len(on_keys) < need or len(off_keys) < need:
        return {'complete': False, 'on_paths': len(on_keys), 'off_paths': len(off_keys)}
    both = sorted(on_keys & off_keys)
    reads = {(arm, i, k): path_reads(records[i], k, answers[(arm, model, i, k)]) for arm in ('enh_on', 'enh_off') for i, k in both}
    res = {'complete': True, 'paths': len(both)}
    for name in ('start', 'first_step'):
        pairs = [(reads[('enh_on', i, k)][name], reads[('enh_off', i, k)][name]) for i, k in both]
        res[name] = mcnemar([p for p in pairs if None not in p])
    on, off = item_scores(records, answers, 'enh_on', model), item_scores(records, answers, 'enh_off', model)
    items = sorted(set(on) & set(off))
    res['items'] = len(items)
    res['success'] = mcnemar([(on[i]['success'], off[i]['success']) for i in items])
    for name in ('law', 'operation'):
        res[name] = {'on_mean': round(sum(on[i]['scores'][name] for i in items) / len(items), 4),
                     'off_mean': round(sum(off[i]['scores'][name] for i in items) / len(items), 4),
                     **boot([(i, on[i]['scores'][name], off[i]['scores'][name]) for i in items])}
    return res


def plan_paths(stems):
    """{(item, path_key)} of D328 plans (pipeline/configs/ablation_d328/<stem>.jsonl)."""
    out = set()
    for stem in stems:
        for line in (ROOT / 'pipeline/configs/ablation_d328' / f'{stem}.jsonl').read_text(encoding='utf8').splitlines():
            if line.strip():
                j = json.loads(line)
                out.add((j['program_id'], PATH_KEY[j['path']]))
    return out


def d2_row(mine, rec, gem, items, gemini):
    items = sorted(i for i in items if i in mine and i in rec and not rec[i].get('technical_error'))
    row = {'items': len(items), 'success': mcnemar([(mine[i]['success'], rec[i]['success']) for i in items])}
    for name in ('law', 'operation', 'scene', 'visual'):
        row[name] = {'big_mean': round(sum(mine[i]['scores'][name] for i in items) / len(items), 4),
                     'small_mean': round(sum(rec[i]['scores'][name] for i in items) / len(items), 4),
                     **boot([(i, mine[i]['scores'][name], rec[i]['scores'][name]) for i in items])}
    if gemini:  # Gemini Omni 1.2 Flash ran S2 only (D322)
        g = [gem[i] for i in items if i in gem and not gem[i].get('technical_error')]
        row['gemini_beside'] = {'items': len(g), 'success': round(sum(x['success'] for x in g) / len(g), 4) if g else None,
                                'law_mean': round(sum(x['scores']['law'] for x in g) / len(g), 4) if g else None}
    return row


def d2(records, answers, gem):
    """S2 (plan section 1: rank <= 2, the whole model complete) and S5 (eighth addendum: S2 plus rank 3-5, per task;
    an S5 task block counts only with all its paths, else it is reported as not run). Gemini beside S2 only."""
    out = {}
    for big, small in D2.items():
        s2p, new = plan_paths(D2_PLANS[big][0]), plan_paths(D2_PLANS[big][1])
        assert len(s2p) == PLAN_PATHS[big] and not s2p & new, big
        have = {k[2:] for k in answers if k[0] == 'scale' and k[1] == big}
        assert have <= s2p | new, f'{big}: scale answers outside the plans'
        mine = item_scores(records, answers, 'scale', big)
        rec = {r['item']: r for r in json.loads((ROOT / f'judge_results/{small}/scores.json').read_text(encoding='utf8'))['items']}
        res = {'against': small}
        if s2p <= have:
            res['S2'] = {'complete': True, **{t: d2_row(mine, rec, gem, {i for i, _ in s2p if i.split('-')[0] == t}, True)
                                              for t in sorted({i.split('-')[0] for i, _ in s2p})}}
        else:
            res['S2'] = {'complete': False, 'paths': len(have & s2p), 'of': len(s2p)}
        res['S5'] = {}
        for t in sorted({i.split('-')[0] for i, _ in new}):
            need = {p for p in s2p | new if p[0].split('-')[0] == t}
            res['S5'][t] = ({'complete': True, **d2_row(mine, rec, gem, {i for i, _ in need}, False)} if need <= have
                            else {'complete': False, 'paths': len(have & need), 'of': len(need)})
        out[big] = res
    return out


def text_all240(cfg):
    """D296-question counts of the Cosmos3-Edge reasoner texts on all 240 paths: the 84-path core
    (enhanced_read_d296.json) plus the 156 extension texts (enhanced_cosmos_ext_read.json). Identity paths have no
    steps, so the D296 questions skip them (they are counted apart)."""
    core = json.loads((cfg / 'enhanced_read_d296.json').read_text(encoding='utf8'))['counts']['cosmos']
    ext = json.loads((cfg / 'enhanced_cosmos_ext_read.json').read_text(encoding='utf8'))['meta']
    e = ext['d296_counts_non_identity']
    out = {k: core.get(k, 0) + e.get(k, 0) for k in ('n', 'both_steps_in_order', 'order_lost', 'step_missing_or_changed')}
    out['identity_paths_without_steps'] = ext['identity_paths']
    assert out['n'] + out['identity_paths_without_steps'] == 240, out
    assert out['n'] == out['both_steps_in_order'] + out['order_lost'] + out['step_missing_or_changed'], out
    return out


def main():
    records, answers, problems = load_round('d328_', 'ablation_d328')
    grec, gans, gprob = load_round('gem_s2_', 'gemini_s2', arm_filter='native')
    records.update(grec)
    gem = item_scores(grec, gans, 'native', 'gemini_omni_1_2_flash')
    cfg = ROOT / 'pipeline/configs/ablation_d328'
    out = {'problems': problems + gprob, 'boot': BOOT, 'seed': SEED, 'd1': d1(records, answers),
           'd1_cosmos_all240': d1_one(records, pool_ext(answers), 'cosmos3_edge', EXT_PATHS),
           'd2': d2(records, answers, gem),
           'enhancer_text_d296': json.loads((cfg / 'enhanced_read_d296.json').read_text(encoding='utf8'))['counts'],
           'enhancer_text_d296_cosmos_all240': text_all240(cfg),
           'vace_repeat': json.loads((ROOT / 'artifacts/judge_v2/analysis/d328/vace_repeat_all84.json').read_text(encoding='utf8'))['counts']}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + '\n', encoding='utf8')
    print(json.dumps({'problems': len(out['problems']), 'd1': {m: v.get('complete') for m, v in out['d1'].items()},
                      'd1_cosmos_all240': out['d1_cosmos_all240'].get('complete'),
                      'd2': {m: {'S2': v['S2']['complete'], 'S5': {t: x['complete'] for t, x in v['S5'].items()}}
                             for m, v in out['d2'].items()}}))


def demo():
    """Self-check of the two tests."""
    assert mcnemar([(True, False)] * 5)['p_exact'] == 0.0625
    assert mcnemar([(True, True), (False, False)])['p_exact'] == 1.0
    assert boot([('a', 1, 0), ('b', 1, 0)])['diff'] == 1.0
    fake = {('enh_on', 'cosmos3_edge', 'i1', 'single'): 1, ('ext_off', 'cosmos3_edge', 'i2', 'single'): 2,
            ('ext_on', 'ltx_2_5', 'i3', 'single'): 3, ('scale', 'cosmos3_edge', 'i4', 'single'): 4}
    assert pool_ext(fake) == {('enh_on', 'cosmos3_edge', 'i1', 'single'): 1, ('enh_off', 'cosmos3_edge', 'i2', 'single'): 2}
    for big, (s2, s5) in D2_PLANS.items():  # S2 = the plan sizes; S5 adds 3 ranks per item group, no overlap
        a, b = plan_paths(s2), plan_paths(s5)
        assert len(a) == PLAN_PATHS[big] and len(b) == {'wan2_1_vace_14b': 72, 'phantom_wan_14b': 48}[big] and not a & b, big
    try:
        pool_ext({('enh_on', 'cosmos3_edge', 'i1', 'k'): 1, ('ext_on', 'cosmos3_edge', 'i1', 'k'): 2})
        raise SystemExit('pool_ext must refuse an overlap')
    except AssertionError:
        pass


if __name__ == '__main__':
    demo()
    main()
