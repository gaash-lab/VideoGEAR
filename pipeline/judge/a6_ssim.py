#!/usr/bin/env python3
"""D290.4 A6, CPU diagnostic: does an editor keep the source, or draw the video again? SSIM and PSNR of each output against
its source on TVE and TAE Identity, where the right output is the source itself. Both are read at 16 fps, first 81 frames,
640x360; a model that keeps the source closely scores near 1. Not a score of record. Writes
artifacts/judge_v2/analysis/a6_ssim.json (448 judge) or, with JUDGE_VARIANT=g896, a6_ssim_g896.json (judge of record,
the r of the supplement). From the project root:

    JUDGE_VARIANT=g896 python -B -X utf8 pipeline/judge/a6_ssim.py
"""
import collections
import glob
import hashlib
import json
import os
import re
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VARIANT = os.environ.get('JUDGE_VARIANT', '')  # D302, as failure_analyses.py: "g896" reads judge_results_g896 (record since D312) and writes a6_ssim_g896.json
JUDGE = ROOT / ('judge_results_' + VARIANT if VARIANT else 'judge_results')
OUT = ROOT / ('artifacts/judge_v2/analysis/a6_ssim' + ('_' + VARIANT if VARIANT else '') + '.json')
READ = 'fps=16,scale=640:360,trim=end_frame=81,setpts=PTS-STARTPTS'
MODELS = {'bernini_r_1_3b': 'bernini', 'loomvideo': 'loom', 'lance_3b': 'lance', 'joyai_video_edit': 'joy', 'sana_streaming': 'sanas'}


def measure(unit):
    model, item, task, video, source, scene = unit
    cmd = ['ffmpeg', '-hide_banner', '-nostats', '-i', str(video), '-i', str(source), '-lavfi', f'[0:v]{READ}[a];[1:v]{READ},split[b][c];[a]split[d][e];[d][b]ssim;[e][c]psnr', '-f', 'null', '-']
    log = subprocess.run(cmd, capture_output=True, text=True, encoding='utf8', errors='ignore').stderr
    ssim, psnr = re.search(r'SSIM .*All:([\d.]+)', log), re.search(r'PSNR .*average:([\d.]+|inf)', log)
    return {'model': model, 'item': item, 'task': task, 'ssim': float(ssim[1]) if ssim else None, 'psnr': float(psnr[1]) if psnr else None, 'scene': scene}


def main():
    index = {json.loads(l)['id']: json.loads(l) for l in (ROOT / 'data/intake/index.jsonl').read_text(encoding='utf8').splitlines() if l}
    names = collections.defaultdict(list)
    for root in glob.glob(str(ROOT / 'artifacts/collected/*/*/outputs')):
        for p in Path(root).glob('*.mp4'):
            names[p.name].append(p)
    for p in (ROOT / 'outputs/main').glob('*/*.mp4'):  # Hugging Face layout, named by call id
        names[p.stem].append(p)
    units, missing = [], []
    for model, tag in MODELS.items():
        scenes = {i['item']: i['reported']['scene'] for i in json.loads((JUDGE / model / 'scores.json').read_text(encoding='utf8'))['items']}
        for plan in glob.glob(str(ROOT / f'pipeline/configs/judge_v2/calls/[ABC]_{tag}_R*.json')) + [str(ROOT / 'pipeline/configs/judge_v2/calls/R01_development_all.json')]:
            for c in json.loads(Path(plan).read_text(encoding='utf8'))['calls']:
                if c['model'] != model or not re.match(r'(TVE|TAE)-Identity', c['item']):
                    continue
                hit = [p for p in names.get(Path(c['video']).name, []) + names.get(c['call_id'], []) if hashlib.sha256(p.read_bytes()).hexdigest() == c['video_sha256']]
                if not hit:
                    missing.append(c['call_id'])
                    continue
                units.append((model, c['item'], c['task'], hit[0], ROOT / index[c['item']]['source_video']['file'], scenes[c['item']]))
    units = list({(u[0], u[1]): u for u in units}.values())
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(measure, units))
    table = {}
    groups = collections.defaultdict(list)
    for r in rows:
        if r['ssim'] is not None:
            groups[f"{r['model']}|{r['task']}"].append(r)
    for k, v in sorted(groups.items()):
        table[k] = {'n': len(v), 'ssim_median': round(statistics.median(r['ssim'] for r in v), 3), 'ssim_mean': round(statistics.mean(r['ssim'] for r in v), 3),
                    'ssim_below_.5': sum(r['ssim'] < .5 for r in v), 'psnr_median': round(statistics.median(r['psnr'] for r in v), 1), 'scene_judge_mean': round(statistics.mean(r['scene'] for r in v), 3)}
    good = [r for r in rows if r['ssim'] is not None]
    res = {'status': 'CPU diagnostic, D290.4 A6; not a score', 'read': READ, 'units': len(rows), 'failed': len(rows) - len(good), 'missing': missing, 'by_model_task': table,
           'r_ssim_scene': round(statistics.correlation([r['ssim'] for r in good], [r['scene'] for r in good]), 3), 'rows': rows}
    OUT.write_text(json.dumps(res, indent=1), encoding='utf8')
    print(json.dumps({k: v for k, v in res.items() if k != 'rows'}, indent=1))


if __name__ == '__main__':
    main()
