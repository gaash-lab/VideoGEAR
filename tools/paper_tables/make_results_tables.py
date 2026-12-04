#!/usr/bin/env python3
"""Results tables of the paper from judge_results/<model>/scores.json (scores of record, D287).

Writes paper/01_overleaf/tables/results_by_task.tex, human_by_task.tex, results_by_law.tex, supp_law_floor.tex (D323; run
pipeline/judge/law_floor_d323.py first) and second_reading.tex. Run from the project root:

    python -B -X utf8 paper/05_tools/make_results_tables.py

Second reading (D290.3): every final answer yes on every path and Scene Fidelity at least 3 of 5; Inverse left out,
Identity not applicable. Same rule as outcome_only.py of run videogear-results-ablations-350853.
"""
import glob
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from table_file import write_table  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reproduced_tables'
# Reads the judge run of record: judge_results/, analysis/human_check_d273/, ablation_d290.json.
VARIANT = ''
SUFFIX = '_' + VARIANT if VARIANT else ''
JUDGE_RESULTS = ROOT / ('judge_results' + SUFFIX)
HUMAN = ROOT / ('artifacts/judge_v2/analysis/human_check_d273' + SUFFIX)
ABLATION = ROOT / f'artifacts/judge_v2/analysis/ablation_d290{SUFFIX}.json'
# D323: written by pipeline/judge/law_floor_d323.py (same JUDGE_VARIANT)
FLOOR = json.loads((ROOT / f'artifacts/judge_v2/analysis/law_floor_d323{SUFFIX}.json').read_text(encoding='utf8'))
NAMES = {'bernini_r_1_3b': 'Bernini-R-1.3B', 'loomvideo': 'LoomVideo', 'wan2_1_vace_1_3b': 'Wan2.1-VACE-1.3B', 'lance_3b': 'Lance-3B',
         'joyai_video_edit': 'JoyAI-Video-Edit', 'phantom_wan_1_3b': 'Phantom-Wan-1.3B', 'sana_streaming': 'SANA-Streaming',
         'ltx_2_5': 'LTX-2.5', 'cosmos3_edge': 'Cosmos3-Edge', 'sana_video_2b': 'SANA-Video2B'}
TASKS = ['T2V', 'SRVG', 'MRVG', 'TVE', 'RVE', 'TAE']
LAWS = ['Identity', 'Idempotence', 'Inverse', 'Last-write-wins', 'Commutativity', 'Non-commutativity']
READ_LAWS = {'Idempotence', 'Last-write-wins', 'Commutativity', 'Non-commutativity'}


def f3(x):
    s = f'{x:.3f}'
    return s[1:] if s.startswith('0') else s


def load():
    data = {}
    for f in sorted(glob.glob(str(JUDGE_RESULTS / '*/scores.json'))):
        d = json.loads(Path(f).read_text(encoding='utf8'))
        questions = {}
        for q in d['questions']:
            questions.setdefault(q['item'], []).append(q)
        data[d['model']] = (d['items'], questions)
        TABLES[d['model']] = d['tables']['benchmark']['by_task']
    return data


TABLES = {}


def mean(items, key):
    return sum(key(i) for i in items) / len(items)


def second(item, questions):
    finals = [q for q in questions[item['item']] if q['qid'].startswith('final:')]
    return bool(finals) and all(q['yes'] for q in finals) and item['scores']['scene'] >= 3


FULL = {'T2V': 'Text-to-Video Generation', 'SRVG': 'Single-Reference Video Generation', 'MRVG': 'Multi-Reference Video Generation',
        'TVE': 'Text-Guided Video Editing', 'RVE': 'Reference-Guided Video Editing', 'TAE': 'Temporal Action Editing'}
HUMAN_N = {'T2V': 48, 'SRVG': 36, 'MRVG': 36, 'TVE': 36, 'RVE': 36, 'TAE': 36}  # D273/D275 draw: 6 per task-law cell, 8 per T2V cell
KEYS = ('law', 'operation', 'scene', 'visual', 'overall', 'success')
CHECKS = json.loads((HUMAN / 'model_checks.json').read_text(encoding='utf8'))  # D299, D300, D301


def by_task(data, tables):
    """Main table (layout after ImagenWorld Table 3): the judge's ranking within a task (design 4.8): census order on Overall,
    bootstrap rank interval, scores with +/- half the 95% item-bootstrap interval (scores.json tables.benchmark.by_task),
    bold maximum per task. The human check is its own table (human_by_task, curator_B, 2026-11-08)."""
    # no @{} at the edges: colortbl tints include the outer \tabcolsep, so rules and tints then end at the same place
    rows = [r'\begin{tabular}{lc' + 'c' * 6 + '}', r'\toprule',
            r' & & \multicolumn{4}{c}{Judge scores} & \multicolumn{2}{c}{Summary} \\',
            r'\cmidrule(lr){3-6}\cmidrule(lr){7-8}',
            r'Model & Rank & Law $\uparrow$ & Operation $\uparrow$ & \textcolor{rvmuted}{Scene $\uparrow$} & \textcolor{rvmuted}{Visual $\uparrow$} & Overall $\uparrow$ & Success $\uparrow$ \\']
    for task in TASKS:
        cell = [(m, [i for i in its if i['task'] == task]) for m, (its, _) in data.items()]
        cell = sorted(((m, c) for m, c in cell if c), key=lambda x: -mean(x[1], lambda i: i['overall']))
        assert all(len(c) == 180 for _, c in cell), task
        vals = {}
        for m, c in cell:
            t = tables[m][task]
            v = [mean(c, lambda i, s=s: i['reported'][s]) for s in KEYS[:4]] + [mean(c, lambda i: i['overall']), mean(c, lambda i: bool(i['success']))]
            for s, x in zip(KEYS, v):
                assert abs(t[s] - x) < 6e-5, (m, task, s, t[s], x)  # stored table = item means
            vals[m] = [(x, (t[s + '_ci'][1] - t[s + '_ci'][0]) / 2) for s, x in zip(KEYS, v)]
        best = [max(round(vals[m][j][0], 3) for m, _ in cell) for j in range(6)]
        rank = CHECKS['rankings'][task]
        by_rank = {r['model']: r for r in rank['scores']['overall']}
        assert [r['model'] for r in rank['scores']['overall']] == [m for m, _ in cell], task
        for m, _ in cell:
            assert abs(by_rank[m]['value'] - vals[m][4][0]) < 6e-5, (task, m)
        # D303 tints: task row rvnavybg, the judge's first place on Overall rvcream
        rows += [r'\midrule', r'\rowcolor{rvnavybg}' + rf'\multicolumn{{8}}{{c}}{{\textit{{{FULL[task]} ({task})}}}} \\', r'\midrule']
        for n, (m, _) in enumerate(cell):
            if n == 0:
                rows.append(r'\rowcolor{rvcream}')
            cells = []
            for j, (x, h) in enumerate(vals[m]):
                s = f3(x)
                if j in (2, 3):  # D323 Fix 4: Scene and Visual are human-primary (G5): grey, never bold
                    cells.append(rf'{{\color{{rvmuted}}{s}{{\tiny$\pm${f3(h)}}}}}')
                    continue
                cells.append((rf'\textbf{{{s}}}' if round(x, 3) == best[j] else s) + rf'{{\tiny$\pm${f3(h)}}}')
            lo, hi = by_rank[m]['rank_ci']
            line_ = f'{NAMES[m]} & ' + (str(lo) if lo == hi else f'{lo}--{hi}') + ' & ' + ' & '.join(cells) + r' \\'
            if n == 0:
                rows[-1] += line_
            else:
                rows.append(line_)
    rows += [r'\bottomrule', r'\end{tabular}']
    return '\n'.join(rows) + '\n'


def human_by_task():
    """Human check, one line per task (D290.2: no per-model agreement); its own table since 2026-11-08 (curator_B).
    Tints as in the main table (curator_B, 2026-11-09; D303): task band rvnavybg, human-check values rvmint; no @{} (see by_task)."""
    rows = [r'\begin{tabular}{lcccc}', r'\toprule',
            r'Task & Units & $\bar{O}_{\mathrm{Human}}$ & $\bar{O}_{\mathrm{Judge}}$ & $\rho_s$ \\', r'\midrule']
    for task in TASKS:
        line = CHECKS['rankings'][task]['human_line']
        assert line['units'] == HUMAN_N[task], task
        mint = r'\cellcolor{rvmint}'
        rows.append(r'\rowcolor{rvnavybg}' + f"{task} & {line['units']} & {mint}{f3(line['human_overall'])} & {mint}{f3(line['judge_overall'])} & {mint}{f3(line['rho']['value'])}" + r' \\')
    rows += [r'\bottomrule', r'\end{tabular}']
    return '\n'.join(rows) + '\n'


def by_law(data):
    # law colour marks as in tab:laws and Fig. 1 (one colour per law); bold maximum per law
    marks = ['lawidentity', 'lawidempotence', 'lawinverse', 'lawlww', 'lawcomm', 'lawnoncomm']
    heads = [rf'\lawmark{{{c}}}\,{h}' for c, h in zip(marks, ['Id.', 'Idem.', 'Inv.', 'LWW', 'Comm.', 'N-comm.'])]
    rows = [r'\begin{tabular}{@{}l' + 'r' * len(LAWS) + '@{}}', r'\toprule', 'Model & ' + ' & '.join(heads) + r' \\', r'\midrule']
    table = {m: [mean([i for i in its if i['law'] == law], lambda i: i['reported']['law']) for law in LAWS]
             for m, (its, _) in data.items()}
    best = [max(round(v[j], 3) for v in table.values()) for j in range(len(LAWS))]
    for m, vals in table.items():
        rows.append(f'{NAMES[m]} & ' + ' & '.join(rf'\textbf{{{f3(v)}}}' if round(v, 3) == best[j] else f3(v)
                                                    for j, v in enumerate(vals)) + r' \\')
    means = {law: CHECKS['human_means'][f'law|{law}|law'] for law in LAWS}
    rows += [r'\midrule', 'Human sample & ' + ' & '.join(f3((means[law]['human'] - 1) / 4) for law in LAWS) + r' \\',
             'Judge, same units & ' + ' & '.join(f3((means[law]['judge_same_units'] - 1) / 4) for law in LAWS) + r' \\']
    # D323: the Law score of a video in which nothing happens, by the scoring rules (law_floor_d323.py)
    rows += [r'\midrule', 'Nothing happens & ' + ' & '.join(f3(FLOOR['do_nothing_rules'][law]['mean']) for law in LAWS) + r' \\']
    rows += [r'\bottomrule', r'\end{tabular}']
    return '\n'.join(rows) + '\n'


def pct(r):
    """'58.3 (49.4--67.3)' from a rate of law_floor_d323.json."""
    lo, hi = r['ci']
    return f"{100 * r['rate']:.1f} ({100 * lo:.1f}--{100 * hi:.1f})"


def law_floor():
    """D323 table: the Law score against a video in which nothing happens; the judge on paths that show every step."""
    laws, j, h = LAWS[1:], FLOOR['judge'], FLOOR['human_sample']['by_law']
    marks = ['lawidempotence', 'lawinverse', 'lawlww', 'lawcomm', 'lawnoncomm']
    heads = [rf'\lawmark{{{c}}}\,{x}' for c, x in zip(marks, ['Idem.', 'Inv.', 'LWW', 'Comm.', 'N-comm.'])]
    paired = lambda key, law: pct(j[key][law]) if law in j[key] else '--'  # noqa: E731
    rows = [r'\begin{tabular}{@{}l' + 'r' * len(laws) + '@{}}', r'\toprule', ' & ' + ' & '.join(heads) + r' \\', r'\midrule',
            'Law, nothing happens & ' + ' & '.join(f3(FLOOR['do_nothing_rules'][law]['mean']) for law in laws) + r' \\',
            r'Units with every step seen, \% & ' + ' & '.join(f"{100 * j['every_step_seen_share'][law]:.1f}" for law in laws) + r' \\',
            r'Law holds on them, \% & ' + ' & '.join(pct(j['law_holds_given_every_step_seen'][law]) for law in laws) + r' \\',
            r'A equals B, all pairs, \% & ' + ' & '.join(paired('a_equals_b_all_pairs', law) for law in laws) + r' \\',
            r'A equals B, every step seen, \% & ' + ' & '.join(paired('a_equals_b_every_step_seen', law) for law in laws) + r' \\',
            r'\midrule',
            r'Human: every step seen / judge / both & ' + ' & '.join(
                f"{h[law]['every_step_seen']} / {h[law]['judge_every_step_seen']} / {h[law]['both']}" for law in laws) + r' \\',
            r'\bottomrule', r'\end{tabular}']
    return '\n'.join(rows) + '\n'


def second_reading(data):
    rows = [r'\begin{tabular}{@{}lrrr@{}}', r'\toprule', r'Task & Units & Success & Second reading \\', r'\midrule']
    groups = [(t, [t]) for t in TASKS] + [('Generation', TASKS[:3]), ('Editing', TASKS[3:])]
    for name, tasks in groups:
        if name == 'Generation':
            rows.append(r'\midrule')
        c = [(i, q) for its, q in data.values() for i in its if i['task'] in tasks and i['law'] in READ_LAWS]
        strict = sum(bool(i['success']) for i, _ in c) / len(c)
        read = sum(second(i, q) for i, q in c) / len(c)
        rows.append(f'{name} & {len(c):,} & {f3(strict)} & {f3(read)}' + r' \\')
    rows += [r'\bottomrule', r'\end{tabular}']
    return '\n'.join(rows) + '\n'


def signed(x):
    return ('$-$' if x < 0 else '+' if x > 0 else '') + f3(abs(x))


def ablations():
    """D290 ablation table from artifacts/judge_v2/analysis/ablation_d290.json (judge numbers, D247)."""
    a = json.loads(ABLATION.read_text(encoding='utf8'))
    t, floor = a['tests'], a['seeds']['floor']['final_right']
    rows = [r'\begin{tabular}{@{}llrrrlr@{}}', r'\toprule',
            r'Change & Outcome & Paths & Abl. & Base & Diff.\ (95\% CI) & $p_{\mathrm{Holm}}$ \\', r'\midrule']
    spec = [('Seeds', 'finals right', floor, False), ('Step 1', 'end state', t['first_step|end_state'], True),
            ('', 'step seen', t['first_step|step_seen'], True), ('Temporal', 'end state', t['temporal|end_state'], True),
            ('', 'step seen', t['temporal|step_seen'], True), ('', 'start+final', t['temporal|start_final'], True),
            ('Chain', '2nd reading', t['chain_second|end_state'], True)]
    ci = lambda x: ('$-$' if x < 0 else '') + f3(abs(x))
    for arm, outcome, r, holm in spec:
        if arm and arm != 'Seeds':
            rows.append(r'\addlinespace')
        p = ('$<$.001' if r['p_holm'] < .001 else f3(r['p_holm'])) if holm else '--'
        rows.append(f"{arm} & {outcome} & {r['paths']} & {f3(r['arm'])} & {f3(r['base'])} & "
                    f"{signed(r['diff'])} ({ci(r['ci'][0])}, {ci(r['ci'][1])}) & {p}" + r' \\')
    rows += [r'\bottomrule', r'\end{tabular}']
    return '\n'.join(rows) + '\n'


INPUTS = {'T2V': 'Text', 'SRVG': 'Text + 1 reference image', 'MRVG': 'Text + 2--3 ordered reference images',
          'TVE': 'Source video + text', 'RVE': 'Source video + text + 1 reference image', 'TAE': 'Source video + text'}


def tasks_table(data):
    """Table 2 (D303): what differs between the tasks. Items (180) and paths (240) are the same for every task and
    go in the caption; numbers from data/intake/index.jsonl, models from the scores of record."""
    rows_in = [json.loads(line) for line in open(ROOT / 'data/intake/index.jsonl', encoding='utf8')]
    rows, tot = [], {'v': 0, 'i': 0, 'w': [], 'm': set()}
    for t in TASKS:
        it = [r for r in rows_in if r['task'] == t]
        assert len(it) == 180 and sum(len(r['paths']) if r['paths'] else 1 for r in it) == 240, t
        v = sum(1 for r in it if r['source_video'])
        i = sum(len(r['reference_images'] or []) for r in it)
        calls = [p for r in it for p in (list(r['paths'].values()) if r['paths'] else [r['prompt']])]
        w = [len(p.split()) for p in calls]
        models = {m for m, (its, _) in data.items() if any(x['task'] == t for x in its)}
        tot['v'] += v; tot['i'] += i; tot['w'] += w; tot['m'] |= models
        rows.append(rf'{FULL[t]} ({t}) & {INPUTS[t]} & {v or "--"} & {i or "--"} & {sum(w) / len(w):.1f} & {len(models)} \\')
    rows += [r'\midrule', rf'All tasks & & {tot["v"]} & {tot["i"]:,} & {sum(tot["w"]) / len(tot["w"]):.1f} & {len(tot["m"])} \\']
    return '\n'.join([r'\begin{tabular}{@{}llrrrr@{}}', r'\toprule',
                      r'Task & Inputs & Source videos & Reference images & Words per call & Models \\', r'\midrule',
                      *rows, r'\bottomrule', r'\end{tabular}']) + '\n'


def write(name, text):
    # the file holds the whole float; only its marked body is generated (table_file.py, 2026-11-16)
    write_table(OUT / name, text)


def main():
    data = load()
    assert sum(len(i) for i, _ in data.values()) == 4860
    OUT.mkdir(exist_ok=True)
    write('results_by_task.tex', by_task(data, TABLES))
    write('human_by_task.tex', human_by_task())
    write('results_by_law.tex', by_law(data))
    write('supp_law_floor.tex', law_floor())
    write('second_reading.tex', second_reading(data))
    write('ablations.tex', ablations())
    write('tasks.tex', tasks_table(data))
    print(tasks_table(data))
    print(second_reading(data))
    print(by_task(data, TABLES))
    print(by_law(data))
    print(ablations())


if __name__ == '__main__':
    main()
