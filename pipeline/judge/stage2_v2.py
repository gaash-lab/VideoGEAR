#!/usr/bin/env python3
"""Stage 2 v2: answers to the four D248 scores, Overall and Success (`stage2_truth_table_v5`, D285).

Code only; the same answers always give the same scores. Input: a v2 rule record and, for
each path of the item, the answers {qid: answer} to `records_v2.questions(record, path)`.

Truth table (D248 section 3; D246 section 2.3 items 13-14):

  A question is "yes" when its answer equals its expected value. "cannot tell", a missing
  answer and "something else" are not yes.
  Order (D283; answers are literal, D280): yes when the answer names the expected first step
  and both step questions of the path are yes. A literal order answer names a step only when
  both changes are made as written; else it is "only one of them or neither". So an order answer
  that names a step while a step question is not yes is not yes (the rule of v2, under which the
  judge was tuned and frozen, D261; v3 of D264 counted it yes for the "by role" reading, which
  D280 ended). An order answer that names a step answered not yes is also logged as a
  contradiction. Success is the same under v3 and v4: it needs every step question yes anyway.

  Law, Operation, Scene (1-5) from the questions of that score, in this precedence:
    1  every core question is not yes
    2  more than one core question is not yes
    3  one core question is not yes, or two or more detail questions are not yes
    4  exactly one detail question is not yes
    5  every question is yes

  Visual (1-5): the worst severity of the three visual questions: none 5, minor 4, clear 3,
  severe 2, broken 1. A "cannot tell" visual answer is left out of the worst; when all three
  are "cannot tell" the Visual score is None (reported in the cannot-tell share).

  Law is scored once per item: for a paired law, from the Law questions of both paths
  together. Operation, Scene and Visual are scored per video; the item value is the mean of
  its paths. Reported value of a score s: (s - 1) / 4. Overall = mean of Law, Operation and
  Scene and Visual each capped at the Operation value, min(v, Operation) (D285, the ImgEdit
  rule: a video that does not do the asked steps gets no credit for keeping the scene or for
  looking good; Visual None: mean of the other three). Success = every Law and every Operation
  question of every path is yes.

  A technical error (no valid answers for a path) gives no scores; it is counted apart.
"""

from records_v2 import CANNOT_TELL, SEVERITY, YES, path_keys, questions

VERSION = "stage2_truth_table_v5"   # v2 until D264, v3 (order alone) until D283; v4 = the v2 rule; v5 = v4 + Overall cap (D285)
SEVERITY_SCORE = {name: 5 - i for i, name in enumerate(SEVERITY)}


def order_ok(q, given):
    """The order question counts as yes (D283): the expected first step named and both steps yes."""
    return q["answer"] == q["expected"] and all(given.get(f"event:{e}") == YES for e in q["events"])


def judged(record, answers):
    """Per path: the questions with `ok` (True for yes) and `answer`; and contradictions."""
    out, contradictions = {}, []
    for key in path_keys(record["law"]):
        given = answers[key]
        qs = questions(record, key)
        for q in qs:
            q["answer"] = given.get(q["qid"])
            if q["type"] == "severity":
                q["ok"] = q["answer"] == "none"
            elif q["type"] == "order":
                pick = dict(zip(q["options"], q["option_events"])).get(q["answer"])
                if pick and given.get(f"event:{pick}") != YES:
                    contradictions.append(f"{key}: order names {pick}, answered not seen")
                q["ok"] = order_ok(q, given)
            else:
                q["ok"] = q["answer"] == q["expected"]
        out[key] = qs
    return out, contradictions


def grade(qs):
    """1-5 from yes/no questions (the precedence of the module docstring)."""
    core = [q for q in qs if q["weight"] == "core"]
    if not core:
        raise ValueError("a score needs a core question")
    core_no = sum(not q["ok"] for q in core)
    detail_no = sum(not q["ok"] for q in qs if q["weight"] == "detail")
    if core_no == len(core):
        return 1
    if core_no > 1:
        return 2
    if core_no == 1 or detail_no >= 2:
        return 3
    if detail_no == 1:
        return 4
    return 5


def visual(qs):
    worst = [SEVERITY_SCORE[q["answer"]] for q in qs
             if q["score"] == "visual" and q["answer"] in SEVERITY_SCORE]
    return min(worst) if worst else None


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def norm(score):
    return None if score is None else (score - 1) / 4


def overall(reported):
    """Overall of one item: Scene and Visual count up to the Operation value (D285)."""
    op = reported["operation"]
    return mean([reported["law"], op] + [None if reported[k] is None else min(reported[k], op)
                                         for k in ("scene", "visual")])


def score(record, answers):
    """Scores of one item for one model. `answers` = {path_key: {qid: answer} or None}."""
    keys = path_keys(record["law"])
    if any(not answers.get(key) for key in keys):
        return {"version": VERSION, "technical_error": True}
    per_path, contradictions = judged(record, answers)
    law_qs = [q for key in keys for q in per_path[key] if q["score"] == "law"]
    law = grade(law_qs)
    paths = {}
    for key in keys:
        qs = per_path[key]
        paths[key] = {"operation": grade([q for q in qs if q["score"] == "operation"]),
                      "scene": grade([q for q in qs if q["score"] == "scene"]),
                      "visual": visual(qs),
                      "not_yes": [q["qid"] for q in qs if q["score"] != "visual" and not q["ok"]]}
    scores = {"law": law,
              "operation": mean(p["operation"] for p in paths.values()),
              "scene": mean(p["scene"] for p in paths.values()),
              "visual": mean(p["visual"] for p in paths.values())}
    reported = {name: norm(value) for name, value in scores.items()}
    all_qs = [q for key in keys for q in per_path[key]]
    return {
        "version": VERSION,
        "technical_error": False,
        "scores": scores,
        "reported": reported,
        "overall": overall(reported),
        "success": all(q["ok"] for q in all_qs if q["score"] in ("law", "operation")),
        "paths": paths,
        "cannot_tell": {name: sum(q["answer"] == CANNOT_TELL for q in all_qs if q["score"] == name)
                        for name in ("law", "operation", "scene", "visual")},
        "contradictions": contradictions,
    }
