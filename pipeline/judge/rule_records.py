#!/usr/bin/env python3
"""Rule records: the answer key the judge checks each output against (D145).

A prompt tells the video model what to do. A rule record tells the judge what to check.
One record exists for each benchmark item. It is written from the prompt text alone,
before any output exists, and it is tied to that prompt by its SHA-256, so an edited
prompt makes its record invalid.

Record shape (schema_version 1):

  item_id        "TVE-Commutativity-01"
  task, law      canonical names; the law is never shown to the judge
  prompt_sha256  hash of the item prompt exactly as delivered (both paths for a pair)
  slots          [{id, question, values}]  things the judge reports at the start and end
  start          {slot: value}             expected opening state
  paths          {"single": {...}} or {"path_a": {...}, "path_b": {...}}
                 each: {events: [{id, text, sets}], final: {slot: value}}
                 events are listed in the required order; `sets` is {slot: value} or {}
  keep           [text]                    what must stay unchanged
  references     [{asset_slug, text}]      what each reference image must look like
  relation       paired laws only: {kind: "equal" | "differ", slots: [...]}
  unclear_ok     [slot]                    slots where "unclear" is not a failure
  review         {drafted_by, second_pass, human, notes}

Checks, by law (the checks the validator enforces):

  Identity           no events; final == start
  Idempotence        one event; it changes the state; final == state after the event
  Inverse            two events; final == start; the first event changes the state
  Last-write-wins    two events that set the same slot to different values; the later wins
  Commutativity      the same two events in opposite orders; equal finals on the relation slots
  Non-commutativity  the same two events in opposite orders; finals differ on the relation slots

Where every event states what it sets, the validator replays the events from `start` and
requires the declared final state. Non-commutativity events may leave `sets` empty,
because their outcome depends on order; their finals are then declared per path.
"""

import hashlib
import json
from pathlib import Path

TASKS = ("T2V", "SRVG", "MRVG", "TVE", "RVE", "TAE")
LAWS = ("Identity", "Idempotence", "Inverse", "Commutativity", "Non-commutativity",
        "Last-write-wins")
PAIRED_LAWS = {"Commutativity", "Non-commutativity"}
SOURCE_TASKS = {"TVE", "RVE", "TAE"}
REFERENCE_TASKS = {"SRVG", "MRVG", "RVE"}
LAW_FROM_ID = {"Identity": "Identity", "Idempotence": "Idempotence", "Inverse": "Inverse",
               "Commutativity": "Commutativity", "Noncommutativity": "Non-commutativity",
               "NonCommutativity": "Non-commutativity", "Non-commutativity": "Non-commutativity",
               "LWW": "Last-write-wins", "Last-write-wins": "Last-write-wins"}
UNCLEAR = "unclear"
RECORD_KEYS = {"schema_version", "item_id", "task", "law", "prompt_sha256", "slots", "start",
               "paths", "keep", "references", "relation", "unclear_ok", "review"}


def prompt_sha256(prompt):
    """Hash of the delivered prompt. Only surrounding whitespace is ignored."""
    return hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()


def parse_item_id(item_id):
    """`TVE-Commutativity-01` -> ("TVE", "Commutativity")."""
    parts = item_id.split("-")
    if len(parts) < 3 or parts[0] not in TASKS:
        raise ValueError(f"unknown item id shape: {item_id}")
    law_token = "-".join(parts[1:-1])
    if law_token not in LAW_FROM_ID:
        raise ValueError(f"unknown law in item id: {item_id}")
    return parts[0], LAW_FROM_ID[law_token]


def path_keys(record):
    return ["path_a", "path_b"] if record["law"] in PAIRED_LAWS else ["single"]


def replay(start, events):
    """Apply each event's `sets` in order. Returns None if any event has no `sets` entry."""
    state = dict(start)
    for event in events:
        if "sets" not in event:
            return None
        state.update(event["sets"])
    return state


def validate(record, prompt=None, references=None):
    """Return a list of problems. An empty list means the record is usable.

    `prompt` is the delivered prompt; when given, its hash must match. `references` is the
    ordered list of reference asset slugs the plan uses; when given, the record must name
    each one exactly once.
    """
    problems = []

    def problem(message):
        problems.append(f"{record.get('item_id', '?')}: {message}")

    missing = RECORD_KEYS - set(record)
    extra = set(record) - RECORD_KEYS
    if missing:
        problem(f"missing keys {sorted(missing)}")
        return problems
    if extra:
        problem(f"unknown keys {sorted(extra)}")
    if record["schema_version"] != 1:
        problem("schema_version must be 1")
    try:
        task, law = parse_item_id(record["item_id"])
    except ValueError as error:
        problem(str(error))
        return problems
    if (record["task"], record["law"]) != (task, law):
        problem(f"task/law {record['task']}/{record['law']} differ from the id ({task}/{law})")
        return problems
    if prompt is not None and prompt_sha256(prompt) != record["prompt_sha256"]:
        problem("prompt_sha256 does not match the delivered prompt; redraft the record")

    # slots
    slots = {}
    for slot in record["slots"]:
        if set(slot) != {"id", "question", "values"}:
            problem(f"slot keys differ: {sorted(slot)}")
            continue
        if slot["id"] in slots:
            problem(f"duplicate slot {slot['id']}")
        values = slot["values"]
        if len(values) < 2 or len(set(values)) != len(values) or UNCLEAR in values:
            problem(f"slot {slot['id']} needs two or more distinct values, and not '{UNCLEAR}'")
        if not slot["question"].strip().endswith("?"):
            problem(f"slot {slot['id']} question must be a question")
        slots[slot["id"]] = values
    if not slots:
        problem("a record needs at least one slot")
        return problems

    def check_state(name, state):
        if set(state) != set(slots):
            problem(f"{name} must give a value for every slot; differs on "
                    f"{sorted(set(state) ^ set(slots))}")
            return False
        bad = [key for key, value in state.items() if value not in slots[key]]
        if bad:
            problem(f"{name} uses values outside the allowed set for {bad}")
            return False
        return True

    start_ok = check_state("start", record["start"])

    # paths and events
    keys = path_keys(record)
    if sorted(record["paths"]) != sorted(keys):
        problem(f"paths must be {keys} for {law}")
        return problems
    finals = {}
    for key in keys:
        path = record["paths"][key]
        if set(path) != {"events", "final"}:
            problem(f"{key} keys differ: {sorted(path)}")
            continue
        event_ids = [event.get("id") for event in path["events"]]
        if len(set(event_ids)) != len(event_ids):
            problem(f"{key} repeats an event id")
        for event in path["events"]:
            if not {"id", "text"} <= set(event) or set(event) - {"id", "text", "sets"}:
                problem(f"{key} event keys differ: {sorted(event)}")
                continue
            if not event["text"].strip():
                problem(f"{key} event {event['id']} has no text")
            for slot, value in (event.get("sets") or {}).items():
                if slot not in slots or value not in slots[slot]:
                    problem(f"{key} event {event['id']} sets an unknown slot or value: {slot}={value}")
        if check_state(f"{key} final", path["final"]) and start_ok:
            finals[key] = path["final"]
            replayed = replay(record["start"], path["events"])
            if replayed is not None and replayed != path["final"]:
                problem(f"{key}: replaying the events from start gives {replayed}, "
                        f"not the declared final {path['final']}")

    events = {key: record["paths"][key]["events"] for key in keys}
    counts = {key: len(value) for key, value in events.items()}
    if law == "Identity":
        if any(counts.values()):
            problem("Identity has no events")
        if finals.get("single") not in (None, record["start"]):
            problem("Identity final must equal start")
    elif law == "Idempotence":
        if counts["single"] != 1:
            problem("Idempotence has exactly one visible event; the repeat changes nothing")
        elif finals.get("single") == record["start"]:
            problem("Idempotence: the event must change the state, or a no-op output passes")
    elif law == "Inverse":
        if counts["single"] != 2:
            problem("Inverse has two events: the change and its undo")
        elif finals.get("single") not in (None, record["start"]):
            problem("Inverse final must equal start")
        else:
            first = replay(record["start"], events["single"][:1])
            if first is not None and first == record["start"]:
                problem("Inverse: the first event must change the state")
    elif law == "Last-write-wins":
        if counts["single"] != 2:
            problem("Last-write-wins has two conflicting writes")
        else:
            first, second = (event.get("sets") or {} for event in events["single"])
            shared = set(first) & set(second)
            if not shared:
                problem("Last-write-wins writes must target the same slot")
            elif all(first[s] == second[s] for s in shared):
                problem("Last-write-wins writes must set different values")
            if finals.get("single") == record["start"]:
                problem("Last-write-wins final must differ from start")
    else:  # paired laws
        a_ids = [event["id"] for event in events["path_a"]]
        b_ids = [event["id"] for event in events["path_b"]]
        if len(a_ids) != 2 or b_ids != list(reversed(a_ids)):
            problem("a paired law needs the same two events, in opposite orders")
        else:
            texts_a = {e["id"]: (e["text"], e.get("sets")) for e in events["path_a"]}
            texts_b = {e["id"]: (e["text"], e.get("sets")) for e in events["path_b"]}
            if texts_a != texts_b:
                problem("a shared event id must have the same text and effect on both paths")
        relation = record["relation"]
        if not isinstance(relation, dict) or set(relation) != {"kind", "slots"}:
            problem("a paired law needs relation {kind, slots}")
        else:
            expected_kind = "equal" if law == "Commutativity" else "differ"
            if relation["kind"] != expected_kind:
                problem(f"{law} relation kind must be '{expected_kind}'")
            if not relation["slots"] or set(relation["slots"]) - set(slots):
                problem("relation slots must be known slots")
            elif len(finals) == 2:
                same = all(finals["path_a"][s] == finals["path_b"][s] for s in relation["slots"])
                if expected_kind == "equal" and not same:
                    problem("Commutativity finals must match on the relation slots")
                if expected_kind == "differ" and same:
                    problem("Non-commutativity finals must differ on a relation slot")
            if finals.get("path_a") == record["start"] or finals.get("path_b") == record["start"]:
                problem("a paired law must end away from the start, or a no-op output passes")
    if law not in PAIRED_LAWS and record["relation"] is not None:
        problem("only paired laws have a relation")

    # keep, references, unclear_ok, review
    if not isinstance(record["keep"], list) or not all(isinstance(t, str) and t.strip()
                                                       for t in record["keep"]):
        problem("keep must be a list of non-empty strings")
    refs = record["references"]
    if task in REFERENCE_TASKS and not refs:
        problem(f"{task} needs reference checks")
    if task not in REFERENCE_TASKS and refs:
        problem(f"{task} has no references")
    ref_slugs = [ref.get("asset_slug") for ref in refs]
    if references is not None and sorted(ref_slugs) != sorted(references):
        problem(f"reference checks {ref_slugs} differ from the plan's references {references}")
    for ref in refs:
        if set(ref) != {"asset_slug", "text"} or not ref["text"].strip():
            problem(f"reference check keys differ: {sorted(ref)}")
    if set(record["unclear_ok"]) - set(slots):
        problem("unclear_ok names an unknown slot")
    review = record["review"]
    if not isinstance(review, dict) or not {"drafted_by", "second_pass", "human", "notes"} <= set(review):
        problem("review needs drafted_by, second_pass, human, and notes")
    return problems


def load(path):
    """Load a record file: {"schema_version": 1, "batch": ..., "records": [...]}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    records = {}
    for record in data["records"]:
        if record["item_id"] in records:
            raise ValueError(f"duplicate record {record['item_id']} in {path}")
        records[record["item_id"]] = record
    return records


def load_all(directory):
    records = {}
    for path in sorted(Path(directory).glob("*.json")):
        for item_id, record in load(path).items():
            if item_id in records:
                raise ValueError(f"record {item_id} appears in more than one file")
            records[item_id] = record
    return records
