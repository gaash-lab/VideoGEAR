#!/usr/bin/env python3
"""Split a paired workbook prompt into one instruction for each path.

A Commutativity or Non-commutativity item is written as ONE prompt that states the shared
start, then `Path A.` and `Path B.`. A model must never see that combined text, because it
would reveal both orders in one call. The benchmark runs one independent call for each path,
so this function compiles the shared prefix plus that path's body into a single-path
instruction.

A single-path instruction must not mention the pairing at all (D146). The model sees one
path; words such as "for both paths" tell it that another path exists. So the shared prefix
is rewritten by fixed sentence rules:

- a dual-path opening ("Render one video for each path.") becomes its single-path form;
- a sentence that only asks for one video per path is removed;
- "... for both paths" is removed from a starting-scene sentence, and "the same" there
  becomes "this" or "the"; a leading "For both paths, " is removed.

After the rewrite, any remaining mention of the pairing ("both paths", "each path", "Path A",
"the other path", ...) is an error, never a silent trim. A path body that names a path,
for example an outcome sentence such as "Path A shows ...", is also an error: it tells the
model the expected result, and it must be fixed in the source prompt.
"""

import re

PATH_A = " Path A. "
PATH_B = " Path B. "
DUAL_LAWS = {"Commutativity", "Non-commutativity"}
# Each known dual-path opening and the single-path sentence that replaces it.
DUAL_OPENINGS = {
    "Render one video for each path.": "Render a video.",
    "Edit the source video once for each path, creating one output video per path.":
        "Edit the source video.",
    "Render a video, producing one video for each path.": "Render a video.",
    "Edit the source video, producing one video for each path.": "Edit the source video.",
}
# Sentences that only say "one output per path". They carry no scene content.
PER_PATH_SENTENCES = {
    "Produce one video for each path.",
    "Create one output video for each path.",
    "Produce one output video for each path.",
}
PAIRING_WORDS = re.compile(
    r"\b(both paths|each path|per path|two paths|either path|the other path|"
    r"path A|path B|paths A and B)\b", re.IGNORECASE)


def _sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def _single_path_sentence(sentence):
    """Rewrite one prefix sentence for a single-path call. Returns None to drop it."""
    if sentence in PER_PATH_SENTENCES:
        return None
    if sentence.startswith("For both paths, "):
        rest = sentence[len("For both paths, "):]
        return rest[:1].upper() + rest[1:]
    if " for both paths" not in sentence:
        return sentence
    rewritten = sentence.replace(" for both paths", "")
    rewritten = rewritten.replace("the same starting", "this starting")
    rewritten = rewritten.replace("that same starting", "that starting")
    rewritten = re.sub(r"\bthe same\b", "the", rewritten, count=1)
    return rewritten


def single_path_prefix(prefix):
    """The shared prefix with every pairing mention rewritten or removed."""
    for dual_opening, single_opening in DUAL_OPENINGS.items():
        if prefix.startswith(dual_opening):
            prefix = single_opening + prefix[len(dual_opening):]
            break
    else:
        raise ValueError("a paired prompt must start with a known dual-path opening: "
                         + " or ".join(repr(value) for value in DUAL_OPENINGS))
    kept = [s for s in (_single_path_sentence(s) for s in _sentences(prefix)) if s]
    return " ".join(kept)


def split_paths(prompt):
    """Return {"path_a": ..., "path_b": ...} for one paired prompt."""
    if prompt.count(PATH_A) != 1 or prompt.count(PATH_B) != 1:
        raise ValueError("a paired prompt must contain one 'Path A.' and one 'Path B.'")
    if prompt.index(PATH_A) > prompt.index(PATH_B):
        raise ValueError("a paired prompt must place Path A before Path B")
    shared, remainder = prompt.split(PATH_A, 1)
    path_a, path_b = remainder.split(PATH_B, 1)
    prefix, path_a, path_b = shared.strip(), path_a.strip(), path_b.strip()
    empty = [name for name, value in (("shared prefix", prefix), ("Path A body", path_a),
                                      ("Path B body", path_b)) if not value]
    if empty:
        raise ValueError(f"paired prompt has empty parts: {', '.join(empty)}")
    for name, body in (("Path A", path_a), ("Path B", path_b)):
        found = PAIRING_WORDS.search(body)
        if found:
            raise ValueError(f"the {name} body mentions the pairing ({found.group(0)!r}); a "
                             "path body must describe only its own operations")
    prefix = single_path_prefix(prefix)
    compiled = {"path_a": f"{prefix} {path_a}", "path_b": f"{prefix} {path_b}"}
    for key, text in compiled.items():
        check_single_path_prompt(text, key)
    return compiled


def check_single_path_prompt(prompt, job_id=""):
    """A compiled prompt must never mention the pairing to a model."""
    found = PAIRING_WORDS.search(prompt)
    if PATH_A in prompt or PATH_B in prompt or found:
        raise ValueError(f"compiled prompt still mentions the pairing "
                         f"({found.group(0) if found else 'Path A/B'!r}): {job_id}")
    return prompt
