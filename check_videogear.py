"""Re-run the benchmark checks the paper states, on the shipped manifest (and on the media, once built).

  python check_videogear.py

Checks: 36 task-law cells x 30 items (1,080); every prompt matches its SHA-256; no two prompts share a content
5-gram and no pair is too similar (the curation pipeline's own rule, curation_pipeline/rules.py: overlaps); no
asset is used twice (provider id, file hash, file path); every licence is an allowed licence; both curators
confirmed every item, bound to the hashes of its prompt and media; every item has a frozen rule record bound to
its prompt hash. If get_videogear_report.json exists: every built file is exact or verified.
The provider-page check (licence unchanged, no AI-generated label) needs the network and is part of the curation
pipeline: validate.py --online, on the page facts read during curation (data/intake/online/pages.jsonl).
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "curation_pipeline"))
sys.path.insert(0, str(ROOT / "pipeline/judge"))
import rules  # noqa: E402
import records_v2 as rv  # noqa: E402
from rule_records import prompt_sha256  # noqa: E402

items = [json.loads(l) for l in open(ROOT / "data/intake/index.jsonl", encoding="utf-8") if l.strip()]
assets = [json.loads(l) for l in open(ROOT / "data/intake/assets.jsonl", encoding="utf-8") if l.strip()]
results = []


def check(name, problems):
    results.append((name, problems))
    print(f"{'PASS' if not problems else 'FAIL'}  {name}" + ("" if not problems else f": {problems[:5]}"))


cells = Counter((i["task"], i["law"]) for i in items)
check("1,080 items, 30 in each of the 36 task-law cells",
      [] if len(items) == 1080 and len(cells) == 36 and set(cells.values()) == {30} else [dict(cells)])
check("every prompt matches its SHA-256", [i["id"] for i in items if prompt_sha256(i["prompt"]) != i["prompt_sha256"]])
check("no shared content 5-gram and no near-duplicate prompt (rules.overlaps)",
      rules.overlaps({i["id"]: i["prompt"] for i in items}))
for key in ("file", "sha256"):
    dup = [k for k, n in Counter(a[key] for a in assets).items() if n > 1]
    check(f"no asset used twice ({key})", dup)
dup = [k for k, n in Counter(f"{a['provider']}:{a['provider_id']}" for a in assets).items() if n > 1]
check("no asset used twice (provider id)", dup)
check("every licence is allowed (rules.LICENCE_TIER)", sorted({a["license"] for a in assets} - set(rules.LICENCE_TIER)
                                                             - {l for l in {a["license"] for a in assets} if rules.PORTED.match(l)}))
by_item = {}
for a in assets:
    by_item.setdefault(a["item"], {})[a["slug"]] = a["sha256"]
bad = []
for i in items:
    confirmers = {c["curator"] for c in i["confirmations"]
                  if c["prompt_sha256"] == i["prompt_sha256"] and c["media_sha256"] == by_item.get(i["id"], {})}
    if confirmers != {"curator_A", "curator_B"}:
        bad.append(i["id"])
check("both curators confirmed every item, bound to its prompt and media hashes", bad)
frozen = json.loads((ROOT / "pipeline/configs/rule_records_v2/FROZEN.json").read_text(encoding="utf-8"))["batches"]
recs = {}
for batch in frozen:
    recs.update(rv.load(ROOT / f"pipeline/configs/rule_records_v2/{batch}.json"))
check("every item has a frozen rule record bound to its prompt hash",
      [i["id"] for i in items if recs.get(i["id"], {}).get("prompt_sha256") != i["prompt_sha256"]])
report = ROOT / "get_videogear_report.json"
if report.exists():
    files = json.loads(report.read_text(encoding="utf-8"))["files"]
    check(f"built media: {len(files)} files exact or verified",
          [f["file"] for f in files if f["result"] not in ("exact", "verified")])
else:
    print("SKIP  built media (run get_videogear.py first)")
sys.exit(1 if any(p for _, p in results) else 0)
