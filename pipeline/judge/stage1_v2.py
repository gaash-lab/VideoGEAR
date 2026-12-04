#!/usr/bin/env python3
"""Stage 1 v2: the judge-facing text of one call and the check of its answer (D246 section 2.2).

The judge sees one video's frames (with the source frames and the references of the item) and
the questions of `records_v2.questions`. It never sees the law, the prompt, the expected
answers or the other path. Questions are numbered q01, q02, ... and options lettered A, B, ...,
so no record id reaches the judge. The answer is one JSON object {"q01": "B", ...}; the engine
constrains it with `schema()`, and `parse()` checks it again.
"""

import json
import string

VERSION = "stage1_template_v3"  # v2: reference statements "Whenever it can be seen"
# v3 (tuning round 2, half 1 errors of round 1): three general answer rules (witnessed action,
# every frame for whole-video statements, every frame and edge for listed-object statements)
# v4 (round 3: listed-object exclusions, "judge only what it says", "stops before its end") was
# worse on both halves and on the controls and is not kept (D257); this is v3 again.
# v5 (round 4: each detail question names its action question, plus one answer rule) raised
# decision agreement on both halves, but the controls fell 50 -> 49 of 54; not kept (D258); v3 again.
LETTERS = string.ascii_uppercase

INSTRUCTIONS = (
    "You are checking one short video. You see it as frames taken at the listed times, then its "
    "first and last frame in a larger size. Answer every question only from what you can see in "
    "these images. Do not guess what the video was meant to show. If the images do not show the "
    "answer, choose the \"cannot tell\" option. For each question, choose exactly one option by "
    "its letter.\n"
    "Rules:\n"
    "- An action happens only if you can see it take place: an earlier frame shows the state "
    "before it and a later frame shows the change. If its result is already there in the first "
    "frame, if nothing changes, or if only a part of the action happens, answer no.\n"
    "- A statement about the whole video is true only if it is true in every frame. If it is "
    "false in any frame, answer no.\n"
    "- When a statement lists what may appear, look at every frame, also at the edges and in the "
    "background. If anything that is not in the list can be seen in any frame, even if it is small "
    "or seen only for a short time, answer no."
)
# v6 (D283, after the freeze; trial on the development units and controls first): v3 plus one rule for a
# named object that is not there or has another kind of object in its place (answers are literal, D280).
INSTRUCTIONS_V6 = INSTRUCTIONS + (
    "\n- A question or statement that names an object is about that kind of object only. If that object "
    "is not in the video, or a different kind of object is in its place (for example a clock where a "
    "question names a barometer, or roses where it names tulips), the named object is missing: for "
    "where it is or what state it is in, choose \"something else\"; a statement or action about it is "
    "not true, so answer no (but a statement that begins \"Whenever it can be seen\" is \"cannot tell\" "
    "when the object never appears); and the other object is not one of the listed objects."
)
# v6_same (D306): v6 without the word "larger", true at grid 896 where the stills have the grid's size. Only for the
# wording check of the 896 run on the development units and controls.
SAME_SIZE = "stage1_template_v6_same"
TEMPLATES = {VERSION: INSTRUCTIONS, "stage1_template_v6": INSTRUCTIONS_V6,
             SAME_SIZE: INSTRUCTIONS_V6.replace("first and last frame in a larger size.", "first and last frame again.")}
assert TEMPLATES[SAME_SIZE] != INSTRUCTIONS_V6


def keys(qs):
    return [f"q{i + 1:02d}" for i in range(len(qs))]


def question_text(qs):
    lines = []
    for key, q in zip(keys(qs), qs):
        lines.append(f"{key}. {q['text']}")
        lines += [f"   {LETTERS[i]}) {option}" for i, option in enumerate(q["options"])]
    example = ", ".join(f'"{k}": "A"' for k in keys(qs)[:2])
    lines.append("")
    lines.append(f"Reply with one JSON object that gives a letter for every question, "
                 f"for example {{{example}, ...}}, and nothing else.")
    return "\n".join(lines)


def schema(qs):
    props = {k: {"type": "string", "enum": list(LETTERS[:len(q["options"])])} for k, q in zip(keys(qs), qs)}
    return {"type": "object", "properties": props, "required": keys(qs), "additionalProperties": False}


def parse(text, qs):
    """{qid: option text} from the judge's reply; ValueError when the reply is not valid."""
    data = json.loads(text.strip())
    if not isinstance(data, dict):
        raise ValueError("the reply is not a JSON object")
    expected = keys(qs)
    if sorted(data) != sorted(expected):
        raise ValueError(f"the reply has keys {sorted(data)}, expected {expected[0]}..{expected[-1]}")
    out = {}
    for key, q in zip(expected, qs):
        letter = data[key]
        if not isinstance(letter, str) or len(letter) != 1 or letter not in LETTERS[:len(q["options"])]:
            raise ValueError(f"{key}: {letter!r} is not one of the letters A-{LETTERS[len(q['options']) - 1]}")
        out[q["qid"]] = q["options"][LETTERS.index(letter)]
    return out


def content(qs, refs, source_times, output_times, repair_error=None, template=VERSION):
    """The chat content list: text parts and {"type": "image"} placeholders, in the order of the
    image list built by the runner (references, source frames, output frames, two stills)."""
    parts = [{"type": "text", "text": TEMPLATES[template]}]
    for label in refs:
        parts += [{"type": "text", "text": f"{label[0].upper()}{label[1:]}:"}, {"type": "image"}]
    if source_times is not None:
        parts.append({"type": "text", "text": "The source video, before it was edited, at these times:"})
        for t in source_times:
            parts += [{"type": "text", "text": f"[source {t:.2f} s]"}, {"type": "image"}]
        parts.append({"type": "text", "text": "The video to check (the edited video), at these times:"})
    else:
        parts.append({"type": "text", "text": "The video to check, at these times:"})
    for t in output_times:
        parts += [{"type": "text", "text": f"[{t:.2f} s]"}, {"type": "image"}]
    larger = "" if template == SAME_SIZE else ", larger"
    parts += [{"type": "text", "text": f"First frame of the video to check{larger}:"}, {"type": "image"},
              {"type": "text", "text": f"Last frame of the video to check{larger}:"}, {"type": "image"},
              {"type": "text", "text": "Questions about the video to check:\n" + question_text(qs)}]
    if repair_error:
        parts.append({"type": "text", "text": f"Your previous reply was not valid ({repair_error}). "
                                              "Reply again with only the JSON object."})
    return parts


if __name__ == "__main__":
    qs = [{"qid": "event:a", "text": "Does this happen in the video? x", "options": ["yes", "no", "cannot tell"]},
          {"qid": "visual:morph", "text": "How bad?", "options": ["none", "minor", "cannot tell"]}]
    assert parse('{"q01": "A", "q02": "C"}', qs) == {"event:a": "yes", "visual:morph": "cannot tell"}
    for bad in ('{"q01": "D", "q02": "A"}', '{"q01": "A"}', '[1]', '{"q01": "A", "q02": "A", "q03": "A"}'):
        try:
            parse(bad, qs)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert schema(qs)["properties"]["q01"]["enum"] == ["A", "B", "C"]
    images = sum(p["type"] == "image" for p in content(qs, ["reference image 1"], [0, 0.25], [0, 0.25, 0.5]))
    assert images == 1 + 2 + 3 + 2
    v6 = content(qs, [], None, [0], template="stage1_template_v6")[0]["text"]
    assert v6.startswith(INSTRUCTIONS) and "barometer" in v6 and "barometer" not in INSTRUCTIONS
    same = " ".join(p.get("text", "") for p in content(qs, [], None, [0], template=SAME_SIZE))
    assert "larger" not in same and "barometer" in same and "first and last frame again." in same
    print("stage1_v2 self-check passed")
