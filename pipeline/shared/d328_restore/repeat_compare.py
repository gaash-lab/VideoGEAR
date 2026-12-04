"""D328 repeat check (plan section 3): for each pick, the SHA-256 of the new enh_off video against the output of record.
    python3 repeat_compare.py <artifact root> <repeat_check.json> <model> [<reference root>] [<reference id prefix>]
Reference: accepted records in <reference root>/manifests/* (default: the same root) whose job_id ends with
<program>_<path>_seed0000 and that are not D328 rows; with several (a later correction), the newest record wins.
LTX-2.5: pass the prefix ablation_d290_seed0_repeat_ (other D290 arms end with the same name but have other prompts)."""
import json
import sys
from pathlib import Path

root, picks_file, model = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
ref_root = Path(sys.argv[4]) if len(sys.argv) > 4 else root
prefix = sys.argv[5] if len(sys.argv) > 5 else ''
picks = json.loads(picks_file.read_text())[model]['paths']
inv = {'path_a': 'A', 'path_b': 'B', 'single': 'None'}


def accepted(folder):
    out = []
    for rec in folder.glob('attempt_*/record.json'):
        r = json.loads(rec.read_text())
        if r.get('status') == 'accepted':
            out.append((rec.stat().st_mtime, r))
    return out


equal = 0
for p in picks:
    item, path = p.split('|')
    tail = f'{item}_{inv[path]}_seed0000'
    new = accepted(root / 'manifests' / f'ablation_d328_enh_off_{tail}')
    tails = {tail, tail.replace('_None_', '_single_')}  # main-run ids name a single path 'single', D328 ids 'None'
    refs = sorted((r for d in (ref_root / 'manifests').iterdir() if 'ablation_d328' not in d.name and d.name.startswith(prefix)
                   and any(d.name.endswith('_' + t) for t in tails) for r in accepted(d)), key=lambda x: x[0])
    if not new or not refs:
        print(p, 'MISSING', len(new), len(refs))
        continue
    a, b = new[-1][1]['output_sha256'], refs[-1][1]['output_sha256']
    cond = refs[-1][1].get('execution_condition')
    equal += a == b
    print(p, 'EQUAL' if a == b else 'DIFFERENT', a[:12], b[:12], refs[-1][1].get('job_id'), cond)
print(f'{equal} of {len(picks)} byte-equal')
