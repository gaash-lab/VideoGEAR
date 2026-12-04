#!/usr/bin/env python3
"""Rule records, schema version 2 (D246 section 2.2 item 8 and section 7; scores of D248).

A rule record tells the judge what to check in one item. It is written from the input-only
packet (prompt, `expected_success`, source and reference media), before any output is read,
and it is bound to the prompt by its SHA-256.

Version 2 keeps the state machine of version 1 and adds the D248 scores:

  item_id, task, law, prompt_sha256
  slots       [{id, question, values, count}]   states the law constrains (Law score)
              values: two or more real values plus "something else"; a count slot
              (count: true) lists counts only ("none", "one", "two or more")
  start       {slot: value}
  paths       {"single": P} or {"path_a": P, "path_b": P}
              P = {events: [{id, text, sets, details: [{id, text}]}], final: {slot: value}}
              events in the asked order; details are stated details of the event
  statements  [{id, kind, text, weight, ref?, paths?}]   yes/no statements about the video
  relation    paired laws: {kind: "equal" | "differ", slots: [...]}; else null
  review      {drafted_by, inventory_by, reviewed_by, owner_review, notes}

The D248 score of every question follows from its kind, so a record cannot put a question in
two scores (D248 section 2):

  start / final slot value          Law        core (Identity: Operation, the stated
                                               states kept; D248 sections 1.2 and 2)
  order (Inverse, Last-write-wins, paired laws)  Law  core
  statement kind "no_change"        Law        (Identity: nothing changes over time)
  event seen                        Operation  core
  event detail                      Operation  detail
  statement kind "keep"             Operation in Identity items, else Scene
  statement kind "insertion"        Operation  (RVE Identity: the asked insertion)
  statement kinds "scene", "camera", "reference", "cutout", "source",
                  "nothing_extra"   Scene
  visual (three fixed questions)    Visual     (severity answer; not in the record)

`validate` returns errors (the record cannot be used). `lint` adds warnings for a reviewer.
`questions` turns a record into the exact questions that the judge and the raters answer.
"""

import hashlib
import json
import re
from pathlib import Path

TASKS = ("T2V", "SRVG", "MRVG", "TVE", "RVE", "TAE")
LAWS = ("Identity", "Idempotence", "Inverse", "Commutativity", "Non-commutativity",
        "Last-write-wins")
PAIRED_LAWS = {"Commutativity", "Non-commutativity"}
ORDER_LAWS = {"Inverse", "Last-write-wins", "Commutativity", "Non-commutativity"}
SOURCE_TASKS = {"TVE", "RVE", "TAE"}
REFERENCE_TASKS = {"SRVG", "MRVG", "RVE"}
LAW_FROM_ID = {"Identity": "Identity", "Idempotence": "Idempotence", "Inverse": "Inverse",
               "Commutativity": "Commutativity", "NonCommutativity": "Non-commutativity",
               "Noncommutativity": "Non-commutativity", "LWW": "Last-write-wins"}
ELSE = "something else"
CANNOT_TELL = "cannot tell"
YES, NO = "yes", "no"
COUNT = re.compile(r"^(none|one|two|three|four|five|six|seven|eight|nine|ten)( or (more|fewer))?$")
WHEN = {"start": "At the start of the video", "end": "At the end of the video",
        "whole": "For the whole video", "visible": "Whenever it can be seen in the video"}


def scope(st):
    """Time scope of a statement; a reference statement is about its object only while that is
    in view (the object can appear part way through)."""
    return st.get("when", "visible" if st["kind"] == "reference" else "whole")
WEIGHTS = ("core", "detail")
STATEMENT_KINDS = ("no_change", "keep", "insertion", "scene", "camera", "reference", "cutout",
                   "source", "nothing_extra", "prep")
SEVERITY = ("none", "minor", "clear", "severe", "broken")
VISUAL = (
    ("distortion", "How bad is the worst warping or melting of hands, bodies, faces or objects?"),
    ("broken_frames", "How bad are the worst noisy, blank, corrupted or torn frames?"),
    ("morph", "How bad is the worst case of an object that changes its shape or turns into "
              "another object without a visible action that causes it?"),
)
RECORD_KEYS = {"schema_version", "item_id", "task", "law", "prompt_sha256", "slots", "start",
               "paths", "statements", "relation", "review"}
REVIEW_KEYS = {"drafted_by", "inventory_by", "reviewed_by", "owner_review", "notes"}
# Paired paths whose correct final is the start state (D269): the prompt undoes its own step
# (draw a circle, then wipe it off). Only the listed path may end at the start; its event and
# order questions still fail a video in which nothing happens.
RETURNS_TO_START = {"T2V-NonCommutativity-24": "path_a"}
# Idempotence items whose prompt puts the first change in place from the first frame (D270), so
# the start state already shows it. Only the listed item may skip the "first event must change"
# check; its start and final questions still fail a video without the change.
CHANGED_AT_START = {"RVE-Idempotence-27"}
# Paired paths whose first asked step changes nothing by the prompt's own design (D284): "recolour
# everything yellow" when nothing is yellow yet. A perfect video shows no such step, so on that path
# its "Does this happen?" question and the order question are not asked; the start and end values
# still check the path. The record keeps both events (same pair structure).
NO_OP_STEPS = {"TVE-NonCommutativity-01": ("path_b", "b"), "TVE-NonCommutativity-24": ("path_b", "red"),
               "TVE-NonCommutativity-29": ("path_b", "purple"), "RVE-NonCommutativity-26": ("path_b", "purple"),
               "TVE-NonCommutativity-14": ("path_b", "recolour"), "TVE-NonCommutativity-16": ("path_b", "swap"),
               "TVE-NonCommutativity-18": ("path_b", "swap"), "TVE-NonCommutativity-26": ("path_b", "copy"),
               "TAE-NonCommutativity-27": ("path_b", "copy")}
# Judge-facing text never names the law, the pairing or the expected answer.
LEAK = re.compile(r"identity|idempot|inverse|commut|last[- ]write|\blww\b|\blaw\b|\bpath\b|"
                  r"expected|\bshould\b|undo|overwrite|\bprompt\b", re.I)
# Event texts never state their place in the order.
ORDER_WORDS = re.compile(r"\b(first|firstly|then|next|finally|before|after|afterwards|later|"
                         r"second|last|earlier)\b", re.I)


def prompt_sha256(prompt):
    """Hash of the delivered prompt, as in `data/intake/index.jsonl`."""
    return hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()


def parse_item_id(item_id):
    """`TVE-LWW-02` -> ("TVE", "Last-write-wins")."""
    parts = item_id.split("-")
    if len(parts) != 3 or parts[0] not in TASKS or parts[1] not in LAW_FROM_ID:
        raise ValueError(f"unknown item id shape: {item_id}")
    return parts[0], LAW_FROM_ID[parts[1]]


def path_keys(law):
    return ["path_a", "path_b"] if law in PAIRED_LAWS else ["single"]


def statement_score(kind, law):
    if kind == "no_change":
        return "law"
    if kind in ("insertion", "prep") or (kind == "keep" and law == "Identity"):
        return "operation"
    return "scene"


def replay(start, events):
    state = dict(start)
    for event in events:
        state.update(event.get("sets") or {})
    return state


def validate(record, item=None):
    """Errors that make the record unusable. `item` is the index row of the item (optional)."""
    errors = []

    def err(message):
        errors.append(f"{record.get('item_id', '?')}: {message}")

    if set(record) != RECORD_KEYS:
        err(f"keys differ: missing {sorted(RECORD_KEYS - set(record))}, "
            f"unknown {sorted(set(record) - RECORD_KEYS)}")
        return errors
    if record["schema_version"] != 2:
        err("schema_version must be 2")
    try:
        task, law = parse_item_id(record["item_id"])
    except ValueError as error:
        err(str(error))
        return errors
    if (record["task"], record["law"]) != (task, law):
        err(f"task/law {record['task']}/{record['law']} differ from the id")
        return errors
    if item is not None:
        if item["id"] != record["item_id"]:
            err("item row belongs to another item")
        if prompt_sha256(item["prompt"]) != record["prompt_sha256"]:
            err("prompt_sha256 does not match the current prompt; redraft the record")

    # slots
    slots = {}
    for slot in record["slots"]:
        if set(slot) != {"id", "question", "values", "count"}:
            err(f"slot keys differ: {sorted(slot)}")
            continue
        values = slot["values"]
        if slot["id"] in slots:
            err(f"duplicate slot {slot['id']}")
        if len(set(values)) != len(values) or CANNOT_TELL in values:
            err(f"slot {slot['id']}: values must be distinct and never '{CANNOT_TELL}'")
        if slot["count"]:
            if not all(COUNT.match(v) for v in values) or len(values) < 3:
                err(f"slot {slot['id']}: a count slot lists three or more counts only")
        else:
            real = [v for v in values if v != ELSE]
            if ELSE not in values or len(real) < 2:
                err(f"slot {slot['id']}: needs two or more real values and '{ELSE}'")
            if set(real) <= {YES, NO}:
                err(f"slot {slot['id']}: a yes/no slot is not neutral; name the states")
        if not slot["question"].strip().endswith("?"):
            err(f"slot {slot['id']}: question must end with '?'")
        slots[slot["id"]] = values
    if not slots:
        err("a record needs at least one slot (the Law score needs states)")
        return errors

    def state_ok(name, state):
        if set(state) != set(slots):
            err(f"{name} must set every slot; differs on {sorted(set(state) ^ set(slots))}")
            return False
        bad = sorted(k for k, v in state.items() if v not in slots[k] or v == ELSE)
        if bad:
            err(f"{name} uses a value outside the slot (or '{ELSE}') for {bad}")
            return False
        return True

    start_ok = state_ok("start", record["start"])

    # paths and events
    keys = path_keys(law)
    if sorted(record["paths"]) != sorted(keys):
        err(f"paths must be {keys}")
        return errors
    finals, events = {}, {}
    for key in keys:
        path = record["paths"][key]
        if set(path) != {"events", "final"}:
            err(f"{key} keys differ: {sorted(path)}")
            continue
        events[key] = path["events"]
        ids = [e.get("id") for e in path["events"]]
        if len(set(ids)) != len(ids):
            err(f"{key} repeats an event id")
        for event in path["events"]:
            if set(event) != {"id", "text", "sets", "details"}:
                err(f"{key} event keys differ: {sorted(event)}")
                continue
            if not event["text"].strip():
                err(f"{key} event {event['id']} has no text")
            if ORDER_WORDS.search(event["text"]):
                err(f"{key} event {event['id']} states its order: {event['text']!r}")
            for slot, value in event["sets"].items():
                if slot not in slots or value not in slots[slot] or value == ELSE:
                    err(f"{key} event {event['id']} sets an unknown slot or value {slot}={value}")
            for detail in event["details"]:
                if set(detail) != {"id", "text"} or not detail["text"].strip():
                    err(f"{key} event {event['id']}: detail needs id and text")
        if state_ok(f"{key} final", path["final"]) and start_ok:
            finals[key] = path["final"]
            if law != "Non-commutativity" and replay(record["start"], path["events"]) != path["final"]:
                err(f"{key}: replaying the events from start does not give the declared final")
    if set(events) != set(keys):
        return errors

    counts = {key: len(value) for key, value in events.items()}
    start = record["start"]
    if law == "Identity":
        if counts["single"]:
            err("Identity has no events")
        if finals.get("single") not in (None, start):
            err("Identity final must equal start")
    elif law == "Idempotence":
        evs = events["single"]
        if counts["single"] not in (1, 2):
            err("Idempotence has the change and at most one repeat")
        elif replay(start, evs[:1]) == start and record["item_id"] not in CHANGED_AT_START:
            err("Idempotence: the first event must change the state")
        elif counts["single"] == 2 and replay(start, evs) != replay(start, evs[:1]):
            err("Idempotence: the repeat must not change the state")
    elif law == "Inverse":
        evs = events["single"]
        if counts["single"] != 2:
            err("Inverse has two events: the change and its reversal")
        elif finals.get("single") not in (None, start) or replay(start, evs[:1]) == start:
            err("Inverse: the first event changes the state and the final equals start")
    elif law == "Last-write-wins":
        evs = events["single"]
        if counts["single"] != 2:
            err("Last-write-wins has two writes")
        else:
            first, second = evs[0]["sets"], evs[1]["sets"]
            shared = set(first) & set(second)
            if not shared or all(first[s] == second[s] for s in shared):
                err("Last-write-wins writes must set the same slot to different values")
    else:
        a_ids = [e["id"] for e in events["path_a"]]
        b_ids = [e["id"] for e in events["path_b"]]
        if len(a_ids) != 2 or b_ids != a_ids[::-1]:
            err("a paired law needs the same two events in opposite orders")
        else:
            a = {e["id"]: (e["text"], e["sets"], e["details"]) for e in events["path_a"]}
            b = {e["id"]: (e["text"], e["sets"], e["details"]) for e in events["path_b"]}
            if a != b:
                err("a shared event must have the same text, sets and details on both paths")
        relation = record["relation"]
        if not isinstance(relation, dict) or set(relation) != {"kind", "slots"}:
            err("a paired law needs relation {kind, slots}")
        else:
            want = "equal" if law == "Commutativity" else "differ"
            if relation["kind"] != want:
                err(f"relation kind must be '{want}'")
            if not relation["slots"] or set(relation["slots"]) - set(slots):
                err("relation slots must be known slots")
            elif len(finals) == 2:
                same = all(finals["path_a"][s] == finals["path_b"][s] for s in relation["slots"])
                if same != (want == "equal"):
                    err(f"{law}: the declared finals break the relation")
            allowed = RETURNS_TO_START.get(record["item_id"])
            if any(finals.get(k) == start for k in ("path_a", "path_b") if k != allowed):
                err("a paired path must end away from the start")
    if law not in PAIRED_LAWS and record["relation"] is not None:
        err("only paired laws have a relation")

    # statements
    ids = set()
    kinds = {}
    for st in record["statements"]:
        if not {"id", "kind", "text", "weight"} <= set(st) or set(st) - {
                "id", "kind", "text", "weight", "ref", "paths", "when"}:
            err(f"statement keys differ: {sorted(st)}")
            continue
        if st["id"] in ids:
            err(f"duplicate statement {st['id']}")
        ids.add(st["id"])
        if st["kind"] not in STATEMENT_KINDS or st["weight"] not in WEIGHTS:
            err(f"statement {st['id']}: unknown kind or weight")
            continue
        if not st["text"].strip() or st["text"].strip().endswith("?"):
            err(f"statement {st['id']}: a statement is a non-empty sentence, not a question")
        if set(st.get("paths", keys)) - set(keys):
            err(f"statement {st['id']}: unknown path")
        if (st["kind"] == "reference") != ("ref" in st):
            err(f"statement {st['id']}: a reference statement (only) names its ref")
        if st["kind"] == "reference" and "{image}" not in st["text"]:
            err(f"statement {st['id']}: a reference statement names its image as {{image}}")
        if st["kind"] == "prep" and ("when" in st or task != "TAE"):
            err(f"statement {st['id']}: a prep statement (TAE only) is an action, with no time window")
        if st.get("when", "whole") not in WHEN:
            err(f"statement {st['id']}: when must be one of {sorted(WHEN)}")
        kinds.setdefault(st["kind"], []).append(st)
    if len(kinds.get("nothing_extra", [])) != 1 or kinds["nothing_extra"][0]["weight"] != "core":
        err("one core nothing_extra statement is required")
    if law == "Identity" and not any(s["weight"] == "core" for s in kinds.get("no_change", [])):
        err("Identity needs a core no_change statement (its Law outcome)")
    if law != "Identity" and kinds.get("no_change"):
        err("no_change statements belong to Identity only")
    if kinds.get("insertion") and (task, law) != ("RVE", "Identity") and record["item_id"] not in CHANGED_AT_START:
        err("insertion statements belong to RVE Identity (and CHANGED_AT_START items) only")
    if record["item_id"] in CHANGED_AT_START and not kinds.get("insertion"):
        err("a CHANGED_AT_START item needs an insertion statement for its first change (D284)")
    if (task, law) == ("RVE", "Identity") and not kinds.get("insertion"):
        err("RVE Identity needs its insertion statement")
    if task in SOURCE_TASKS and not kinds.get("source"):
        err(f"{task} needs a source statement")
    if task not in SOURCE_TASKS and kinds.get("source"):
        err(f"{task} has no source video")
    refs = sorted({s["ref"] for s in kinds.get("reference", [])})
    if task in REFERENCE_TASKS and not refs:
        err(f"{task} needs reference statements")
    if task not in REFERENCE_TASKS and refs:
        err(f"{task} has no references")
    if item is not None and task in REFERENCE_TASKS:
        slugs = sorted(r["slug"] for r in item["reference_images"] if r["role"] == "reference")
        if refs != slugs:
            err(f"reference statements name {refs}; the item has {slugs}")
    # every score needs a core question
    ops = any(events.values()) or any(statement_score(s["kind"], law) == "operation"
                                      and s["weight"] == "core" for s in record["statements"])
    if not ops:
        err("the Operation score has no core question")
    if not any(statement_score(s["kind"], law) == "scene" and s["weight"] == "core"
               for s in record["statements"]):
        err("the Scene score has no core question")

    # leakage in judge-facing text
    texts = [s["question"] for s in record["slots"]] + [v for s in record["slots"]
                                                         for v in s["values"]]
    texts += [st["text"] for st in record["statements"]]
    for key in keys:
        for event in events[key]:
            texts += [event["text"]] + [d["text"] for d in event["details"]]
    for text in texts:
        if LEAK.search(text):
            err(f"judge-facing text leaks the law, the pairing or the answer: {text!r}")

    review = record["review"]
    if not isinstance(review, dict) or set(review) != REVIEW_KEYS:
        err(f"review keys must be {sorted(REVIEW_KEYS)}")
    return errors


def lint(record, item):
    """Warnings for the reviewer: prompt clauses that often need a statement or a slot."""
    warnings = []
    prompt = item["prompt"].lower()
    kinds = {s["kind"] for s in record["statements"]}
    texts = " ".join(s["text"] for s in record["statements"]).lower()
    if re.search(r"\bcamera\b(?! *[,.]? *(its|the) seat)|framed|seen from|\bview\b|filmed", prompt) \
            and not re.search(r"camera|view|seen|framed|filmed|shot", texts):
        warnings.append("the prompt states the camera or view; no statement covers it")
    if record["task"] in REFERENCE_TASKS \
            and re.search(r"\bwithout\b|leave out|take only|\balone\b", prompt) \
            and "cutout" not in kinds:
        warnings.append("the prompt has a reference cut-out clause; no cutout statement")
    if re.search(r"\bkeep\b|unchanged", prompt) and "keep" not in kinds:
        warnings.append("the prompt has a keep clause; no keep statement")
    if re.search(r"\b(two|three|four|five|six)\b(?! (steps|paths|videos))", prompt) \
            and not any(s["count"] for s in record["slots"]):
        warnings.append("the prompt states a count; check whether a count slot decides")
    for key in path_keys(record["law"]):
        for event in record["paths"][key]["events"]:
            if not event["sets"] and record["law"] != "Non-commutativity":
                if not (record["law"] == "Idempotence" and event is record["paths"][key]["events"][-1]):
                    warnings.append(f"event {event['id']} names no state after it")
    return warnings


def questions(record, key, ref_labels=None):
    """The questions about one video (path `key`), in a fixed order, with their keys.

    Each question: {qid, type, text, options, expected, score, weight}. `expected` is used by
    Stage 2 only and is never shown to the judge or the raters. `ref_labels` maps a
    reference slug to its neutral label ("reference image 1"); default: the slug order of
    the record's reference statements.
    """
    if ref_labels is None:
        slugs = list(dict.fromkeys(s["ref"] for s in record["statements"] if "ref" in s))
        ref_labels = {slug: f"reference image {i + 1}" for i, slug in enumerate(slugs)}
    law = record["law"]
    path = record["paths"][key]
    out = []
    slot_score = "operation" if law == "Identity" else "law"
    for slot in record["slots"]:
        for when, state, label in (("start", record["start"], "start"),
                                   ("final", path["final"], "end")):
            out.append({"qid": f"{when}:{slot['id']}", "type": "value",
                        "text": f"{WHEN[label]}: {slot['question']}",
                        "options": slot["values"] + [CANNOT_TELL],
                        "expected": state[slot["id"]], "score": slot_score, "weight": "core"})
    noop = NO_OP_STEPS.get(record["item_id"], (None, None))
    noop = noop[1] if noop[0] == key else None
    # D284: the repeat of an Idempotence step changes nothing by definition ("it is already there, so
    # nothing changes"), so a perfect video can show no action and a literal "Does this happen?" would
    # fail it; the repeat is not asked. The end values judge the law (a second cube, a deeper stake).
    repeat = path["events"][1]["id"] if law == "Idempotence" and len(path["events"]) == 2 else None
    # D284: a CHANGED_AT_START change is there from the first frame, so it cannot be seen to happen;
    # its insertion statement asks for it instead (Operation, like the RVE Identity insertion).
    at_start = path["events"][0]["id"] if record["item_id"] in CHANGED_AT_START else None
    # neutral order (by id): the order of the questions never shows the asked order
    for event in sorted(path["events"], key=lambda e: e["id"]):
        if event["id"] in (noop, repeat, at_start):
            continue
        out.append({"qid": f"event:{event['id']}", "type": "yesno",
                    "text": f"Does this happen in the video? {event['text']}",
                    "options": [YES, NO, CANNOT_TELL], "expected": YES,
                    "score": "operation", "weight": "core"})
        for detail in event["details"]:
            out.append({"qid": f"detail:{event['id']}:{detail['id']}", "type": "yesno",
                        "text": f"Is this true? {detail['text']}",
                        "options": [YES, NO, CANNOT_TELL], "expected": YES,
                        "score": "operation", "weight": "detail"})
    if law in ORDER_LAWS and len(path["events"]) == 2 and not noop:
        # neutral order of the options: by event id, the same on both paths
        listed = sorted(path["events"], key=lambda e: e["id"])
        out.append({"qid": "order", "type": "order",
                    "text": "Which of these happens earlier in the video?",
                    "options": [e["text"] for e in listed] + ["only one of them or neither",
                                                              CANNOT_TELL],
                    "expected": path["events"][0]["text"],
                    "events": [e["id"] for e in path["events"]],
                    "option_events": [e["id"] for e in listed],
                    "score": "law", "weight": "core"})
    for st in record["statements"]:
        if key in st.get("paths", path_keys(law)):
            text = st["text"].replace("{image}", ref_labels.get(st.get("ref"), "its reference image"))
            # D285: a prep step asked by the prompt before the two steps (no time window holds it)
            ask = ("Does this happen in the video?" if st["kind"] == "prep"
                   else f"{WHEN[scope(st)]}, is this true?")
            out.append({"qid": f"stmt:{st['id']}", "type": "yesno",
                        "text": f"{ask} {text}",
                        "options": [YES, NO, CANNOT_TELL], "expected": YES,
                        "score": statement_score(st["kind"], law), "weight": st["weight"],
                        **({"ref": st["ref"]} if "ref" in st else {})})
    for defect, text in VISUAL:
        out.append({"qid": f"visual:{defect}", "type": "severity", "text": text,
                    "options": list(SEVERITY) + [CANNOT_TELL], "expected": "none",
                    "score": "visual", "weight": "core"})
    return out


def load(path):
    """A record file: {"schema_version": 2, "batch": ..., "records": [...]}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema_version") != 2:
        raise ValueError(f"{path}: schema_version must be 2")
    records = {}
    for record in data["records"]:
        if record["item_id"] in records:
            raise ValueError(f"duplicate record {record['item_id']} in {path}")
        records[record["item_id"]] = record
    return records


def load_index(path="data/intake/index.jsonl"):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()]
    return {row["id"]: row for row in rows}


if __name__ == "__main__":
    import sys
    index = load_index()
    total = 0
    for name in sys.argv[1:]:
        for item_id, record in load(name).items():
            errors = validate(record, index.get(item_id))
            total += len(errors)
            for line in errors:
                print("ERROR", line)
            if item_id in index:
                for line in lint(record, index[item_id]):
                    print("WARN ", f"{item_id}: {line}")
    print(f"{total} errors")
    sys.exit(1 if total else 0)
