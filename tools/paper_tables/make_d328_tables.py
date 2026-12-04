#!/usr/bin/env python3
"""Supplementary tables of D328 (Sec. H, after Tab. S16; paper/README.md rule 8) from the readout of record; no number
is typed by hand. Reads artifacts/judge_v2/analysis/d328/readout.json (pipeline/judge/d328_analysis.py) and writes the
marked bodies of paper/01_overleaf/tables/supp_d328_enhancers.tex and supp_d328_scale.tex (each file must already hold
its whole float with the markers of table_file.py). A block that is not complete prints "--" in every cell.

    python -B -X utf8 paper/05_tools/make_d328_tables.py [--readout <json>] [--out <dir>] [--dry-run]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from table_file import write_table  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
NAMES = {'ltx_2_5': 'LTX-2.5', 'wan2_1_vace_1_3b': 'Wan2.1-VACE-1.3B', 'cosmos3_edge': 'Cosmos3-Edge',
         'wan2_1_vace_14b': 'Wan2.1-VACE-14B', 'phantom_wan_14b': 'Phantom-Wan-14B'}
TASKS = ['T2V', 'SRVG', 'MRVG', 'TVE', 'RVE', 'TAE']


def f3(x):  # as make_results_tables.py: three decimals, no leading zero (".501")
    s = f'{x:.3f}'
    return s[1:] if s.startswith('0') else s


def signed(x):  # as make_results_tables.py (the ablation table): "+.022", "$-$.017"
    return ('$-$' if x < 0 else '+' if x > 0 else '') + f3(abs(x))


def table(spec, head, rows):  # as make_supp_tables.py
    return '\n'.join([r'\begin{tabular}{@{}' + spec + '@{}}', r'\toprule', head + r' \\', r'\midrule', *rows,
                      r'\bottomrule', r'\end{tabular}']) + '\n'


def pct(x):  # a rate in [0, 1], printed as the paper's tables print rates
    return '--' if x is None else f3(x)


def pval(p):
    return '--' if p is None else ('$<$.001' if p < 0.001 else f3(p))  # as the ablation table


def rates(m):
    """McNemar block -> 'b / a (p)': D1 a = on, b = off; D2 a = 14B, b = 1.3B of record."""
    return f"{pct(m['b_rate'])} / {pct(m['a_rate'])} ({pval(m['p_exact'])})"


def diff(b):
    """Bootstrap block of a 1-5 score (stage2_v2.score) -> the paper's reported scale (S - 1) / 4 (Sec. 4): a difference
    of reported values is the raw difference / 4."""
    return f"{signed(b['diff'] / 4)} ({signed(b['ci'][0] / 4)}, {signed(b['ci'][1] / 4)})"


def enhancers(r):
    """D1: per model, enhancer off / on on the same paths; text check with the D296 questions."""
    text = r['enhancer_text_d296']
    rows = []
    for name, res, t in [(NAMES['ltx_2_5'], r['d1']['ltx_2_5'], text['ltx']),
                         (NAMES['wan2_1_vace_1_3b'], r['d1']['wan2_1_vace_1_3b'], text['vace']),
                         (NAMES['cosmos3_edge'], r['d1']['cosmos3_edge'], text['cosmos']),
                         (NAMES['cosmos3_edge'] + ', all 240 paths', r['d1_cosmos_all240'],
                          r.get('enhancer_text_d296_cosmos_all240'))]:  # n = 210: the 30 Identity paths have no steps
        if name.endswith('240 paths') and not res.get('complete'):
            continue  # the extension is reported only when complete (sixth addendum to D328)
        kept = f"{t['both_steps_in_order']}/{t['n']}" if t else '--'
        if not res.get('complete'):
            rows.append(f'{name} & {kept} & -- & -- & -- & -- & -- \\\\')
            continue
        rows.append(f"{name} & {kept} & {rates(res['success'])} & {diff(res['law'])} & {diff(res['operation'])} & "
                    f"{rates(res['start'])} & {rates(res['first_step'])} \\\\")
    return table('lllllll', 'Model & Text kept & Success, off / on ($p$) & Law, on$-$off & Operation, on$-$off & '
                            'Start state, off / on ($p$) & First step, off / on ($p$)', rows)


def scale(r):
    """D2: per model, task and subset (S2 = rank <= 2, S5 = rank <= 5; eighth addendum to D328), the 14B model against
    its 1.3B sibling of record; Gemini beside S2 only (it ran S2), no test. A block not complete prints "--"."""
    rows = []
    for big in ('wan2_1_vace_14b', 'phantom_wan_14b'):
        res, label = r['d2'][big], NAMES[big]
        for subset in ('S2', 'S5'):
            blocks = res[subset]
            if subset == 'S2' and not blocks['complete']:
                rows.append(f'{label}, S2 & -- & -- & -- & -- & -- \\\\')
                continue
            for task in sorted((k for k in blocks if k != 'complete'), key=TASKS.index):  # the paper's task order
                x = blocks[task]
                if not x.get('complete', True):
                    rows.append(f'{label}, {task}, {subset} & -- & -- & -- & -- & -- \\\\')
                    continue
                g = pct(x['gemini_beside']['success']) if subset == 'S2' else '--'
                rows.append(f"{label}, {task}, {subset} & {x['items']} & {rates(x['success'])} & {diff(x['law'])} & "
                            f"{diff(x['operation'])} & {g} \\\\")
    # No Visual Quality column: the main paper does not compare models on it (Sec. 4.4, human-primary, Sec. 4.3).
    return table('llllll', 'Model, task, subset & Items & Success, 1.3B / 14B ($p$) & Law, 14B$-$1.3B & '
                           'Operation, 14B$-$1.3B & Gemini Success', rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--readout', default=str(ROOT / 'artifacts/judge_v2/analysis/d328/readout.json'))
    ap.add_argument('--out', default=str(ROOT / 'reproduced_tables'))
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    r = json.loads(Path(a.readout).read_text(encoding='utf8'))
    if r['problems']:
        raise SystemExit(f"readout has {len(r['problems'])} problems; fix them first")
    for name, fn in (('supp_d328_enhancers.tex', enhancers), ('supp_d328_scale.tex', scale)):
        body = fn(r)
        print(f'== {name}\n{body}')
        if not a.dry_run:
            write_table(Path(a.out) / name, body)


if __name__ == '__main__':
    main()
