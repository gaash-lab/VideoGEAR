"""Item records and the fix log (D193).

`data/batches/batch_NNN/items.jsonl` holds one item a line and is the truth for the texts
and the review record of an item (addendum 3). `assets_needed.txt` and the metadata files
are checked against it. Every change of a record or a metadata field goes through `change()`
or `change_meta()`: the old value must match, the file is written atomically, and one line
(id, field, old, new, reason, date) goes to `data/intake/fixes/<log>.jsonl`.
"""

import datetime
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ITEM_KEYS = ("id", "batch", "task", "law", "owner", "prompt", "expected_success", "review")


def items_path(batch, data=DATA):
    return data / f"batches/batch_{batch:03d}/items.jsonl"


def load_items(batch, data=DATA):
    path = items_path(batch, data)
    if not path.is_file():
        return None
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {i["id"]: i for i in items}


def write_atomic(path, text, newline="\n"):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline=newline)
    for attempt in range(20):  # a sync client or a scanner can hold the file on Windows for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.25)


def save_items(batch, items, data=DATA):
    for i in items.values():
        if tuple(i) != ITEM_KEYS:
            raise ValueError(f"{i.get('id')}: keys {list(i)} are not {list(ITEM_KEYS)}")
    write_atomic(items_path(batch, data),
                 "".join(json.dumps(items[k], ensure_ascii=False) + "\n" for k in sorted(items)))


def log_fix(log, item, field, old, new, reason, data=DATA):
    if not str(reason or "").strip():
        raise ValueError("a fix needs a reason")  # FIX1
    entry = {"id": item, "field": field, "old": old, "new": new, "reason": reason,
             "date": datetime.date.today().isoformat()}
    with open(data / f"intake/fixes/{log}.jsonl", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _dig(record, field):
    """Parent dict and key of a dotted field such as review.status."""
    *path, key = field.split(".")
    for part in path:
        record = record[part]
    return record, key


def change(batch, item, field, old, new, reason, log, data=DATA):
    """Set one field of an item record (dotted for review.*) after an old-value check."""
    items = load_items(batch, data)
    parent, key = _dig(items[item], field)
    if parent.get(key) != old:
        raise ValueError(f"{item} {field}: current value is not the recorded old value")
    parent[key] = new
    save_items(batch, items, data)
    log_fix(log, item, field, old, new, reason, data)


def _write_meta(path, raw, meta):
    """Write a metadata.json in the form of the file it replaces (indent 2, ASCII escapes, line ends)."""
    text = json.dumps(meta, indent=2, ensure_ascii=raw.isascii()) + ("\n" if raw.endswith(b"\n") else "")
    write_atomic(path, text, "\r\n" if b"\r\n" in raw else "\n")


def change_meta(meta_path, field, old, new, reason, log, data=DATA):
    """Set one field of a metadata.json (dotted for nested keys); the log names the file."""
    meta_path = Path(meta_path)
    raw = meta_path.read_bytes()
    meta = json.loads(raw)
    parent, key = _dig(meta, field)
    if parent.get(key) != old:
        raise ValueError(f"{meta_path}: {field} is not the recorded old value")
    parent[key] = new
    _write_meta(meta_path, raw, meta)
    rel = meta_path.resolve().relative_to(Path(data).resolve().parent).as_posix()
    log_fix(log, meta_path.parent.parent.name, f"{rel}:{field}", old, new, reason, data)


def change_text(path, old_line, new_line, reason, log, data=DATA):
    """Replace one exact line of a text file such as assets_needed.txt (line ends kept)."""
    path = Path(path)
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    lines = text.splitlines()
    if lines.count(old_line) != 1:
        raise ValueError(f"{path}: the old line is there {lines.count(old_line)} times")
    eol = "\r\n" if b"\r\n" in raw else "\n"
    lines[lines.index(old_line)] = new_line
    write_atomic(path, "\n".join(lines) + ("\n" if text.endswith(("\n", "\r")) else ""), eol)
    rel = path.resolve().relative_to(Path(data).resolve().parent).as_posix()
    log_fix(log, path.parent.name, rel, old_line, new_line, reason, data)


def move_meta_key(meta_path, key, new_key, reason, log, data=DATA):
    """Keep a stale block as history under a new key (for example identity_gate of a replaced asset)."""
    meta_path = Path(meta_path)
    raw = meta_path.read_bytes()
    meta = json.loads(raw)
    if key not in meta or new_key in meta:
        raise ValueError(f"{meta_path}: cannot move {key} to {new_key}")
    meta = {(new_key if k == key else k): v for k, v in meta.items()}
    _write_meta(meta_path, raw, meta)
    rel = meta_path.resolve().relative_to(Path(data).resolve().parent).as_posix()
    log_fix(log, meta_path.parent.parent.name, f"{rel}:{key}", "key " + key, "key " + new_key, reason, data)


def confirm(batch, item, person, note, data=DATA):
    """P3: a named person confirms the CURRENT prompt and media of an item. Run it only on that person's own
    statement that they reviewed this item; the record binds the prompt hash and every media hash."""
    import hashlib
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rules
    if person not in rules.REVIEWERS:
        raise ValueError(f"reviewer must be one of {rules.REVIEWERS}")
    if not str(note or "").strip():
        raise ValueError("a confirmation needs the person's statement (where and when they said it)")
    items = load_items(batch, data)
    rec = items[item]
    folder = data / f"batches/batch_{batch:03d}/input/{rec['task']}/{item}"
    media = {}
    for meta_path in sorted(folder.glob("*/metadata.json")):
        f = meta_path.parent / ("video.mp4" if json.loads(meta_path.read_text(encoding="utf-8"))["role"] == "source"
                                else "image.jpg")
        media[meta_path.parent.name] = hashlib.sha256(f.read_bytes()).hexdigest()
    entry = {"item_id": item, "by": person, "at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "prompt_sha256": hashlib.sha256(rec["prompt"].strip().encode("utf-8")).hexdigest(), "media_sha256": media,
             "note": note}
    old = list(rec["review"].get("confirmations") or [])
    rec["review"]["confirmations"] = old + [entry]
    save_items(batch, items, data)
    log_fix("confirmations", item, "review.confirmations", old, rec["review"]["confirmations"], note, data)
    return entry


def export(batches, data=DATA):
    """Generate internal licence records and reading workbooks from current files."""
    import csv
    import io
    import textwrap
    import openpyxl
    from openpyxl.styles import Alignment, Font

    dest = data / "intake/reading"
    dest.mkdir(parents=True, exist_ok=True)
    columns = ("batch", "sample_id", "task", "law", "role", "asset_slug", "asset_name",
               "media_kind", "provider", "provider_id", "creator", "license", "license_tier",
               "license_url", "source_page_url", "accessed_at_utc", "sha256")
    ledger, attribution = [], ["# Attribution", ""]
    for batch in sorted(set(batches)):
        items = load_items(batch, data)
        if items is None:
            raise ValueError(f"batch {batch}: no items.jsonl")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Items"
        ws.append(["id", "task", "law", "prompt", "expected_success", "status", "e_check", "notes"])
        for cell in ws[1]:
            cell.font = Font(size=16, bold=True)
        rows = {item: [item, rec["task"], rec["law"], rec["prompt"], rec["expected_success"], rec["review"]["status"],
                       rec["review"]["e_check"], rec["review"]["notes"]] for item, rec in sorted(items.items())}
        # ponytail: characters of average width; Excel autofit is the proof (all 720 rows fit on 2026-10-10)
        lines_of = lambda v, width: sum(len(textwrap.wrap(line, width - 3)) or 1 for line in str(v or "").split("\n"))
        widths = [30, 10, 24, 90, 90, 32, 60, 60]
        for col in range(len(widths)):  # a row is at most 409 pt high: widen a column until each cell fits 25 lines
            while widths[col] < 255 and any(lines_of(v[col], widths[col]) > 25 for v in rows.values()):
                widths[col] = min(255, widths[col] + 10)
        for col, width in enumerate(widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = width
        for item, rec in sorted(items.items()):
            values = rows[item]
            ws.append(values)
            row = ws.max_row
            lines = max(lines_of(v, width) for v, width in zip(values, widths))
            if lines > 25:
                raise ValueError(f"{item}: a cell is too long for one workbook row ({lines} lines at width 255)")
            ws.row_dimensions[row].height = max(30, lines * 16)
            for cell in ws[row]:
                cell.data_type = "s"  # item text must not become an Excel formula
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            folder = data / f"batches/batch_{batch:03d}/input/{rec['task']}/{item}"
            for path in sorted(folder.glob("*/metadata.json")):
                meta = json.loads(path.read_text(encoding="utf-8"))
                row = {k: meta.get(k, "") for k in columns}
                row.update(batch=batch, sample_id=item, task=rec["task"], law=rec["law"],
                           media_kind=meta.get("source_media_type", ""), sha256=(meta.get("output") or {}).get("sha256", ""))
                ledger.append(row)
                if meta.get("license_tier") == "B" and not meta.get("title"):
                    raise ValueError(f"{item}/{path.parent.name}: tier B title is missing")
                attribution.append(f"- {item}/{path.parent.name}: {meta.get('creator', '')}; "
                                   f"{meta.get('title') or meta.get('asset_name', '')}; "
                                   f"{meta.get('source_page_url', '')}; "
                                   f"{meta.get('license', '')} ({meta.get('license_url', '')}).")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        output = dest / f"batch_{batch:03d}.xlsx"
        tmp = output.with_name(output.stem + ".tmp.xlsx")
        wb.save(tmp)
        os.replace(tmp, output)
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=columns)
    writer.writeheader()
    writer.writerows(ledger)
    write_atomic(data / "intake/licenses.csv", text.getvalue())
    write_atomic(data / "intake/ATTRIBUTION.md", "\n".join(attribution) + "\n")
    return ledger


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Generate internal reading and licence records.")
    ap.add_argument("stage", choices=("export", "confirm"))
    ap.add_argument("batches", help="for example 1-20, or one item ID for confirm")
    ap.add_argument("--by", help="confirm: curator_A or curator_B")
    ap.add_argument("--note", help="confirm: the person's statement that they reviewed it")
    ap.add_argument("--data", type=Path, default=DATA)
    args = ap.parse_args()
    if args.stage == "confirm":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import rules
        if rules.parse_id(args.batches):
            ids = [(rules.parse_id(args.batches)[2], args.batches)]
        else:
            first, _, last = args.batches.partition("-")
            ids = [(b, i) for b in range(int(first), int(last or first) + 1) for i in sorted(load_items(b, args.data))]
        for b, i in ids:
            confirm(b, i, args.by, args.note, args.data)
        print(f"CONFIRMED {len(ids)} items by {args.by}")
        raise SystemExit(0)
    batches = []
    for part in args.batches.split(","):
        first, _, last = part.partition("-")
        batches.extend(range(int(first), int(last or first) + 1))
    export(batches, args.data)
