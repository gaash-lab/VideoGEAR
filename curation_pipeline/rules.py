"""The one definition of a VideoGEAR item (D193): every mechanical curation rule, once.

The validator, the review tools and the curating agent import this file, so an item is
checked by the same code that wrote it. Rule ids in comments refer to
`RULES_CATALOGUE.md`. Every check returns a list of problem strings; an empty list
means the rule holds. Judgement rules (J) are not here: a person or the agent applies them.
"""

import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline/shared"))
from prompt_paths import PAIRING_WORDS, PATH_A, PATH_B, split_paths  # noqa: E402  (the delivery splitter)

# ---- grid (GRD10, ID1, FS5) -------------------------------------------------------------
TASKS = ("T2V", "SRVG", "MRVG", "TVE", "RVE", "TAE")
LAWS = ("Identity", "Idempotence", "Inverse", "Commutativity", "Non-commutativity", "Last-write-wins")
ID_LAW = {"Identity": "Identity", "Idempotence": "Idempotence", "Inverse": "Inverse",
          "Commutativity": "Commutativity", "Non-commutativity": "NonCommutativity",
          "Last-write-wins": "LWW"}
LAW_OF_ID = {v: k for k, v in ID_LAW.items()}
PAIRED = {"Commutativity", "Non-commutativity"}
EDITING = {"TVE", "RVE", "TAE"}
COUNTS = {"T2V": (0, 0, 0), "SRVG": (0, 1, 1), "MRVG": (0, 2, 3),
          "TVE": (1, 0, 0), "RVE": (1, 1, 1), "TAE": (1, 0, 0)}  # sources, min refs, max refs
OPENINGS = {(False, False): "Render a video.", (False, True): "Render a video, producing one video for each path.",
            (True, False): "Edit the source video.",
            (True, True): "Edit the source video, producing one video for each path."}  # (editing, paired)
NUMBER_WORD = {1: "One", 2: "Two", 3: "Three"}


def item_id(task, law, batch):
    return f"{task}-{ID_LAW[law]}-{batch:02d}"


def parse_id(item):
    """(task, law, batch) of a strictly spelled id, else None."""
    m = re.fullmatch(r"([A-Z0-9]+)-([A-Za-z]+)-(\d{2,})", item or "")
    if not m or m.group(1) not in TASKS or m.group(2) not in LAW_OF_ID:
        return None
    return m.group(1), LAW_OF_ID[m.group(2)], int(m.group(3))


def opening(task, law):
    return OPENINGS[(task in EDITING, law in PAIRED)]


def input_text(task, law, n_refs):
    """FS6: the canonical Input specification with the real reference count."""
    tail = "one video for each path." if law in PAIRED else "one video."
    return {"T2V": f"Text prompt -> {tail}",
            "SRVG": f"One reference image + text prompt -> {tail}",
            "MRVG": f"{NUMBER_WORD.get(n_refs, str(n_refs))} reference images + text prompt -> {tail}",
            "TVE": f"One source video + text prompt -> {tail}",
            "TAE": f"One source video + text prompt -> {tail}",
            "RVE": f"One source video + one reference image + text prompt -> {tail}"}[task]


# ---- prompt text (TXT, OPN1, CON1) ------------------------------------------------------
MIN_WORDS, MAX_CHARS = 15, 1000
TIME_RX = re.compile(  # TXT7: union of check_batch.py and curator_B's fixpass
    r"\b\d+(\.\d+)?(\s*|-)(s|sec|secs|seconds?)\b|\b\d+:\d\d\b|\bat \d+(\.\d+)?\b"
    r"|\b(first|last|final|next|opening) (\w+ )?(one|two|three|four|five|\d+) seconds?\b"
    r"|\b(first|few|last|several|couple of) seconds?\b|\bsecond mark\b|\bfirst second\b"
    r"|\b(one|two|three|four|five|half a) seconds?\b|\bafter a moment\b", re.I)
REF_FRAME_RX = re.compile(r"reference frames?", re.I)
MULTI_REF = re.compile(r"\b(second|2nd|third|other) reference\b|\bimage 2\b|\breference images\b", re.I)
PASTED_CAPTION = re.compile(r"\b(reference image|reference frame|matching) [A-Z][a-z]+ [a-z]+")
DECLARED = re.compile(r"Both paths (?:finish|end|produce|yield|conclude|result|now run)[^.]*\."
                      r"|Path A ends[^.]*\.|Path B ends[^.]*\.", re.I)
UNMEASURABLE = re.compile(  # TXT25, M screen; every hit is reviewed (90/180 degree turns are allowed)
    r"\b\d+(\.\d+)?\s*(%|percent)|\b(?!90\b|180\b)\d+\s*(degrees?|°)|\b(double|triple|half|twice the) speed\b"
    r"|\b\d+(\.\d+)?x\b|\b\d+(\.\d+)?\s*(cm|mm|m|km|metres?|meters?|inch(es)?|feet|ft|kg|g)\b", re.I)
APPEARANCE_WORDS = ("colour", "color", "recolor", "recolour", "texture", "logo", "caption",
                    "text overlay", "overlay", "watermark", "sticker", "filter", "style", "tint",
                    "brighten", "darken", "blur", "label", "outline", "name tag", "badge",
                    "highlight", "glow", "border", "grayscale", "greyscale", "black and white",
                    "negative", "saturat", "hue", "inset", "picture-in-picture", "mirror")
ACTION_WORDS = ("start", "stop", "begin", "turn", "raise", "lower", "walk", "run", "jump",
                "sit", "stand", "open", "close", "wave", "face", "move", "lift", "drop",
                "pour", "place", "pick", "push", "pull", "step", "throw", "catch", "clap")


def delivered(law, prompt):
    """The texts a model receives: one per path for paired laws (raises ValueError)."""
    return list(split_paths(prompt).values()) if law in PAIRED else [prompt]


def check_wording(text, what):
    """TXT7, TXT8 on any delivered text."""
    problems = []
    if m := TIME_RX.search(text or ""):
        problems.append(f"{what}: absolute or vague time {m.group(0)!r}")
    if REF_FRAME_RX.search(text or ""):
        problems.append(f"{what}: says 'reference frame' (write 'reference image')")
    return problems


def check_prompt(task, law, prompt, assets):
    """Every M rule on the prompt. `assets`: [(role, asset_name, slug)] of the item."""
    p = []
    low = prompt.lower()
    if len(prompt.split()) < MIN_WORDS:
        p.append(f"prompt has only {len(prompt.split())} words")
    first = re.split(r"(?<=\.)\s", prompt, maxsplit=1)[0]
    if first != opening(task, law):
        p.append(f"opening is {first[:70]!r}, must be {opening(task, law)!r}")  # OPN1
    if law in PAIRED:
        try:
            texts = delivered(law, prompt)
        except ValueError as e:
            p.append(f"paired prompt does not split: {e}")
            texts = []
        for s in re.split(r"(?<=[.!?])\s+", prompt.split(PATH_A)[0].strip()):  # TXT4
            if " for both paths" in s:
                rest = s.replace("the same starting", "").replace("that same starting", "")
                if len(re.findall(r"\bthe same\b", rest)) > (0 if "same starting" in s else 1):
                    p.append("a second 'the same' in the ' for both paths' sentence (the splitter makes it 'the')")
    else:
        texts = [prompt]
        if PATH_A.strip() in prompt or PATH_B.strip() in prompt or PAIRING_WORDS.search(prompt):
            p.append("a single-path prompt mentions paths or the pairing")  # TXT3, D146
    for t in texts:
        if len(t) > MAX_CHARS:
            p.append(f"delivered prompt has {len(t)} characters (limit {MAX_CHARS})")  # TXT9
    if m := DECLARED.search(prompt):
        p.append(f"prompt declares its own end state: {m.group(0)[:60]!r}")  # CON1
    p += check_wording(prompt, "prompt")
    if m := PASTED_CAPTION.search(prompt):
        p.append(f"pasted caption: {m.group(0)!r}")  # TXT5
    for role, name, slug in assets:
        if len(name.split()) >= 4 and (f"{name.lower()} reference image" in low
                                       or re.search(r"[a-z,] " + re.escape(name), prompt)):
            p.append(f"pasted asset name in the prompt: {name!r}")
        words = [w for w in re.split(r"[_\-]", slug) if len(w) > 3]
        if words and not any(w in low for w in words):
            p.append(f"the prompt names no word of asset {slug}")  # TXT6
    if task == "RVE" and (m := MULTI_REF.search(prompt)):
        p.append(f"RVE prompt implies several references: {m.group(0)!r}")  # TXT10
    if task == "TAE" and law != "Identity":  # TXT11
        if not any(re.search(r"\b" + w, low) for w in ACTION_WORDS):
            p.append("TAE item asks for no change of action")
        if found := sorted(w for w in APPEARANCE_WORDS if re.search(r"\b" + re.escape(w), low)):
            p.append(f"TAE item uses appearance words {found}")
    return p


def unmeasurable(prompt):
    """TXT25 screen: hits for review, not problems."""
    return [m.group(0) for m in UNMEASURABLE.finditer(prompt)]


# ---- expected success and review record (E7, REC) --------------------------------------
STATUSES = {"No change", "Prompt fixed", "Asset replaced", "Asset replaced + prompt fixed"}
FLAGS = ("law_defect", "prompt_media_mismatch", "physical_impossibility", "ambiguous_target",
         "asset_folder_mismatch", "media_quality_issue")
D158_LINE = re.compile(r"D158 window: ([\d.]+)-([\d.]+), crop (none|\d+,\d+,\d+,\d+) ")


def headings(expected):
    return [para.split(":", 1)[0].strip() for para in re.split(r"\n\s*\n", expected.strip()) if para.strip()]


def check_expected(law, expected):
    """E7 headings (the facts are J), REC1."""
    if not expected.strip():
        return ["expected_success is empty"]
    p = check_wording(expected, "expected_success")
    heads = headings(expected)
    if law in PAIRED:
        body = [h for h in heads if h.startswith(("Path A", "Path B", "Consistency"))]
        if body != ["Path A", "Path B", "Consistency"] or len(heads) - len(body) > 1 or (
                len(heads) == 4 and heads[0].startswith(("Path", "Consistency"))):
            p.append(f"expected_success headings {heads}: paired needs [start], Path A, Path B, Consistency")
    elif len(heads) < 2 or heads[-1] != "Final State":
        p.append(f"expected_success headings {heads}: single path needs a start heading ... Final State")
    return p


def check_review(task, review):
    """REC2-REC5 and SRC12 on the review record of an item."""
    p = []
    if not str(review.get("e_check") or "").strip():
        p.append("e_check is empty")
    if review.get("status") not in STATUSES:
        p.append(f"review status {review.get('status')!r}")
    flags = review.get("flags") or {}
    if any(flags.get(f) not in ("Yes", "No") for f in FLAGS):
        p.append(f"flags not Yes/No: {flags}")
    if "Yes" in flags.values() and not str(review.get("other_issues") or "").strip():
        p.append("a Yes flag without other_issues")
    notes = review.get("notes") or ""
    n = len(D158_LINE.findall(notes))
    if task in EDITING and (n != 1 or not D158_LINE.match(notes)):
        p.append(f"notes must start with ONE 'D158 window:' line (found {n})")
    if task not in EDITING and n:
        p.append("notes: a D158 window line on a generation item")
    if notes.count("| Earlier pass:") > 1:
        p.append("notes: 'Earlier pass' more than once")
    if str(review.get("open_issues") or "").strip():  # P4: flags are history; an open issue parks the item
        p.append(f"open issue: {review['open_issues']}")
    confirmations = review.get("confirmations") or []  # P3
    if not isinstance(confirmations, list):
        p.append("confirmations must be a list")
        confirmations = []
    for c in confirmations:
        if not isinstance(c, dict) or c.get("by") not in REVIEWERS or not c.get("at_utc") or not c.get("prompt_sha256") \
                or not isinstance(c.get("media_sha256"), dict) or not str(c.get("note") or "").strip():
            p.append(f"confirmation record is not valid: {c}")
    return p


REVIEWERS = ("curator_A", "curator_B")  # P3: the human review is both of them, for every item (curator_A, 2026-10-10)


def confirmed_by(review, prompt_sha, media, item=None):
    """P3: the reviewers whose confirmation matches the current prompt and media hashes ({slug: sha256}).
    An entry with an item_id counts only for that item (entries of 2026-10-10 have none; each is stored in its item)."""
    confirmations = review.get("confirmations")
    return sorted({c["by"] for c in (confirmations if isinstance(confirmations, list) else [])
                   if isinstance(c, dict) and c.get("by") in REVIEWERS and c.get("item_id", item) == item
                   and c.get("prompt_sha256") == prompt_sha and c.get("media_sha256") == media})


def notes_window(notes):
    """(start, end, crop or None) of the D158 line."""
    m = D158_LINE.match(notes or "")
    if not m:
        return None
    crop = None if m.group(3) == "none" else [int(x) for x in m.group(3).split(",")]
    return float(m.group(1)), float(m.group(2)), crop


# ---- assets_needed.txt (FS) ---------------------------------------------------------------
ASSET_LINE = re.compile(r"^- (source|reference) \| (\d+) frames? \| (.*?) \| folder: (\S+) \| search: (.*)$")
HEADER = ("Sample ID", "Task", "Law", "Input specification", "Human-face policy", "Video policy",
          "Match policy", "Assets needed", "Prompt")


def parse_needed(text):
    fields, assets = {}, []
    for line in text.splitlines():
        if m := ASSET_LINE.match(line.strip()):
            role, frames, name, slug, search = m.groups()
            assets.append({"role": role, "frames": int(frames), "asset_name": name.strip(),
                           "slug": slug, "search": search.strip()})
        elif ":" in line and not line.startswith("-"):
            k, _, v = line.partition(":")
            fields.setdefault(k.strip(), v.strip())
    return fields, assets


def check_needed(item, task, law, prompt, text):
    fields, assets = parse_needed(text)
    p = []
    if tuple(fields) != HEADER:
        p.append(f"assets_needed.txt header fields {list(fields)}")
    for key, want in (("Sample ID", item), ("Task", task), ("Law", law), ("Prompt", prompt)):
        if fields.get(key) != want:
            p.append(f"assets_needed.txt {key} is {str(fields.get(key))[:60]!r}, expected {want[:60]!r}")
    n_refs = sum(a["role"] == "reference" for a in assets)
    if fields.get("Input specification") != input_text(task, law, n_refs):
        p.append(f"Input specification {fields.get('Input specification')!r}, "
                 f"expected {input_text(task, law, n_refs)!r}")
    p += check_wording(text.split("\nPrompt:")[0], "assets_needed.txt")
    for a in assets:
        if a["frames"] != (81 if a["role"] == "source" else 1):
            p.append(f"asset line {a['slug']}: {a['frames']} frames")
    n_src = sum(a["role"] == "source" for a in assets)
    want_src, lo, hi = COUNTS[task]
    if n_src != want_src:
        p.append(f"{n_src} source videos, {task} needs {want_src}")
    if not lo <= n_refs <= hi:
        p.append(f"{n_refs} reference images, {task} needs {lo}-{hi}")
    return p, assets


# ---- asset metadata (INT, LIC, SYN, MET, CON) -------------------------------------------
REQUIRED = ("provider", "provider_id", "creator", "license", "license_tier", "license_url",
            "source_page_url", "source_file_url", "accessed_at_utc", "personality_rights")
LICENCE_TIER = {"Pexels": "A", "Pixabay Content License": "A", "CC0 1.0": "A", "Public domain": "A",
                "Public Domain": "A", "PDM": "A", "US Government Work": "A",
                "CC BY 2.0": "B", "CC BY 2.5": "B", "CC BY 3.0": "B", "CC BY 4.0": "B"}  # LIC1, CON4
PORTED = re.compile(r"^CC BY [234]\.[05] [A-Z]{2}$")
PROVIDERS = re.compile(r"^(Pexels|Pixabay|Wikimedia Commons|Internet Archive|NASA|USDA|.+ \(via Openverse\))$")  # LIC5
NOT_ALLOWED = re.compile(r"youtube|gemini|midjourney|dall.?e|stable.?diffusion|ai.?generated|synthetic", re.I)
BAD_CREATOR = re.compile(r"(?i:https?:|www\.|(?<!pexels)\.com/|<|^(pexels|pixabay) contributor$|^unknown$)"
                         r"|�|Ã[\x80-\xbf]|â€")  # mojibake tests are case-sensitive: 'João' is valid
ALLOWED_FILES = {"video.mp4", "image.jpg", "metadata.json", "contact_sheet.jpg", "desktop.ini"}


def check_meta(meta, item, task, law, line):
    """Rules on one metadata.json against its asset line (media rules are in media checks)."""
    p = []
    slug = line["slug"]
    p += check_names(line["asset_name"], slug)
    if "plurality" not in meta:
        p.append(f"{slug}: metadata has no plurality field")
    if str(meta.get("provider_id") or "").strip().casefold() == "pending":
        p.append(f"{slug}: provider id is pending")
    if not str((meta.get("face_review") or {}).get("manual_contact_sheet_review") or "").startswith("accepted"):
        p.append(f"{slug}: face_review has no accepted manual review")
    for k, want in (("sample_id", item), ("task", task), ("law", law), ("role", line["role"]),
                    ("asset_slug", slug), ("asset_name", line["asset_name"]),
                    ("search_query", line["search"])):
        if str(meta.get(k)) != want:
            p.append(f"{slug}: metadata {k} is {meta.get(k)!r}, expected {want!r}")  # INT2, MET1
    if empty := [k for k in REQUIRED if not str(meta.get(k) or "").strip()]:
        p.append(f"{slug}: metadata empty {empty}")  # INT3
    provider, pid, lic = str(meta.get("provider")), str(meta.get("provider_id")), str(meta.get("license"))
    if not PROVIDERS.match(provider):
        p.append(f"{slug}: provider {provider!r} not allowed")
    if NOT_ALLOWED.search(f"{provider} {pid}"):
        p.append(f"{slug}: provider or id names a source that is not allowed: {provider} {pid}")  # SYN1
    if BAD_CREATOR.search(str(meta.get("creator") or "")):
        p.append(f"{slug}: creator {str(meta.get('creator'))[:50]!r}")  # INT4
    if PORTED.match(lic):  # a national port of CC BY (for example CC BY 3.0 US) is tier B too
        lic = lic[:-3]
    if LICENCE_TIER.get(lic) is None:
        p.append(f"{slug}: licence {lic!r} not allowed")
    elif meta.get("license_tier") != LICENCE_TIER[lic]:
        p.append(f"{slug}: licence {lic} is tier {LICENCE_TIER[lic]}, metadata says {meta.get('license_tier')!r}")
    if (meta.get("license_review") or {}).get("result") != f"accepted_tier_{meta.get('license_tier')}":
        p.append(f"{slug}: license_review.result differs from license_tier")  # INT5
    if meta.get("license_tier") == "B" and not str(meta.get("title") or "").strip():
        p.append(f"{slug}: tier B asset without title")  # LIC11
    page, file_url = str(meta.get("source_page_url")), str(meta.get("source_file_url"))
    if provider == "Pexels":  # CON3, LIC10
        if not pid.isdigit() or not page.rstrip("/").endswith(pid):
            p.append(f"{slug}: Pexels id {pid} does not end the page URL")
        urls = [file_url, str((meta.get("transform") or {}).get("provider_file_url") or "")]
        form = r"(video-files|download/video)/" if line["role"] == "source" else r"photos/"
        if not all(re.search(form + re.escape(pid) + "/", u) for u in urls if u and u != "None"):
            p.append(f"{slug}: a Pexels file URL does not name id {pid}")
    elif provider == "Pixabay":
        if not pid.isdigit():
            p.append(f"{slug}: Pixabay provider id must be numeric")
    elif provider == "Flickr (via Openverse)":
        if not re.fullmatch(r"flickr_\d+", pid):
            p.append(f"{slug}: Flickr provider id must be flickr_<photo id>")
    elif provider == "Wikimedia Commons":  # INT9, LIC10
        if not re.match(r"https://commons\.wikimedia\.org/(wiki/File(:|%3A)|w/index\.php\?curid=\d+$)", page):
            p.append(f"{slug}: Commons page URL {page[:60]!r}")
        curid = re.search(r"curid=(\d+)$", page)
        if not re.fullmatch(r"wiki_\d+", pid) or (curid and pid != f"wiki_{curid.group(1)}"):
            p.append(f"{slug}: Commons provider id {pid[:50]!r} is not wiki_<page id>")
    ig = meta.get("identity_gate")
    if ig:
        if str(ig.get("provider_id")) != pid:
            p.append(f"{slug}: identity_gate belongs to provider id {ig.get('provider_id')}")  # INT6
        if ig.get("content_identity_match") is not True:
            p.append(f"{slug}: identity_gate content_identity_match is {ig.get('content_identity_match')!r}")
    if "edit_target" in meta:
        p.append(f"{slug}: active edit_target block (stale)")  # INT7
    if line["role"] == "source":  # SRC2, SRC3
        t = meta.get("transform") or {}
        if t.get("mode") != "window_d158":
            p.append(f"{slug}: transform mode {t.get('mode')!r}, not window_d158")
        if missing := [k for k in ("provider_file_url", "provider_file_sha256", "start_s", "end_s",
                                   "ffmpeg_command") if t.get(k) in (None, "")]:
            p.append(f"{slug}: transform lacks {missing}")
        if (t.get("frames"), t.get("fps")) != (81, 16):
            p.append(f"{slug}: transform frames/fps must be 81/16")
        r = t.get("retime_factor")
        if r is not None and not 0.9 <= r <= 1.1:
            p.append(f"{slug}: retime factor {r}")
    return p


def _person(text):
    return " ".join(re.sub(r"\s*([()])\s*", r"\1", str(text or "")).lower().split())


def check_online(meta, fact):
    """INT10, INT11, LIC3, SYN2: the metadata against the facts read from the provider page (online.py)."""
    slug = meta.get("asset_slug")
    if fact is None:
        return [f"{slug}: no page facts (run online.py fetch)"]
    if fact.get("alive") is False:
        return [f"{slug}: provider page gone (status {fact.get('status')}); replace the asset (MET8)"]
    if fact.get("alive") is not True:
        return [f"{slug}: provider page not verified (status {fact.get('status')})"]
    p = []
    page, name = _person(fact.get("creator")), _person(re.sub(r"\s*\([^)]*\)$", "", str(meta.get("creator"))))
    if not page or not name or (name not in page and page not in name):
        p.append(f"{slug}: creator {meta.get('creator')!r}, the page says {fact.get('creator')!r}")
    if "license" in fact:
        lic = fact["license"].replace("CC0", "CC0 1.0") if fact["license"] == "CC0" else fact["license"]
        lic = lic[:-2] + lic[-2:].upper() if re.fullmatch(r"CC BY \d\.\d [a-z]{2}", lic) else lic
        if licence_key(lic) != licence_key(meta.get("license")):
            p.append(f"{slug}: licence {meta.get('license')!r}, the page says {fact['license']!r}")
    if fact.get("page_id") and meta.get("provider_id") != f"wiki_{fact['page_id']}":
        p.append(f"{slug}: provider id {meta.get('provider_id')!r}, the Commons page id is {fact['page_id']}")
    if fact.get("ai_label"):
        p.append(f"{slug}: the provider page labels the media as AI generated (SYN2)")
    if fact.get("restrictions"):
        p.append(f"{slug}: the Commons page states restrictions {fact['restrictions'][:80]!r} (review)")
    return p


def window_of(meta):
    t = meta.get("transform") or {}
    crop = t.get("crop")
    return t.get("start_s"), t.get("end_s"), (list(crop) if crop else None)


# ---- prompt overlap (OVL1; lists equal to Pexley_vid/tools/check_prompt_overlap.py) -------
NGRAM, JACCARD_LIMIT = 5, 0.55
SCAFFOLD = [
    r"render a video, producing one video for each path\.?",
    r"edit the source video, producing one video for each path\.?",
    r"render one video for each path\.?",
    r"render a video\.?",
    r"edit the source video\.?",
    r"use the same starting scene for both paths:?",
    r"use the same source for both paths:?",
    r"construct the same starting scene for both paths:?",
    r"construct the starting scene:?",
    r"starting state:?",
    r"path a\.?",
    r"path b\.?",
    r"\bfirst\b,?",
    r"\bthen\b,?",
    r"for the entire video\.?",
    r"\buse (?:the |one |both )?(?:referenced? )?(?:reference )?(?:frames?|images?)(?: each)?(?: for)?",
    r"\breferenced?\b",
    r"\breference (?:frames?|images?)\b",
    r"\b(?:frames?|images?)\b",
    r"starting state for both paths:?",
    r"use the source video exactly as (?:shown|supplied)\.?",
    r",?\s+leaving\s+(?:the\s+|its\s+)?(?:first\s+)?results?\s+unchanged",
    r",?\s+leaving\s+only\s+the\s+[a-z -]+?\s+(?:treatment\s+)?visible",
    r"while preserving their pictured appearances",
]
STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "on", "in", "to", "at", "by",
    "with", "for", "from", "into", "onto", "over", "its", "it", "is", "as",
    "so", "that", "this", "same", "one", "two", "both", "every", "each",
    "show", "start", "starting", "scene", "video", "path", "complete",
}


def normalise(text):
    low = (text or "").lower()
    for pattern in SCAFFOLD:
        low = re.sub(pattern, " ", low)
    low = re.sub(r"[^a-z0-9 ]+", " ", low)
    return " ".join(w for w in low.split() if w not in STOPWORDS and len(w) > 2)


def overlaps(prompts):
    """[(item, other, reason)] for every pair of {item: prompt} that shares scenario language.
    All pairs, the same batch included (the rule of both fix passes)."""
    words = {i: normalise(p).split() for i, p in prompts.items()}
    owner, found = {}, []
    for item, w in sorted(words.items()):
        for gram in {tuple(w[k:k + NGRAM]) for k in range(len(w) - NGRAM + 1)}:
            if gram in owner and owner[gram] != item:
                found.append((item, owner[gram], f"shared 5-gram '{' '.join(gram)}'"))
            owner.setdefault(gram, item)
    sets = sorted((i, set(w)) for i, w in words.items())
    for n, (a, wa) in enumerate(sets):
        for b, wb in sets[n + 1:]:  # ponytail: O(n^2) over ~1,100 prompts, fast enough
            if wa and wb and len(wa & wb) / len(wa | wb) >= JACCARD_LIMIT:
                found.append((a, b, f"Jaccard {len(wa & wb) / len(wa | wb):.2f}"))
    return found


def name_key(text):
    """RUS5: asset names and slugs compared in one normalised set."""
    return " ".join((text or "").strip().lower().replace("_", " ").split())


def licence_key(licence):
    return {"Public Domain": "Public domain", "PDM": "Public domain",
            "US Government Work": "Public domain", "CC0": "CC0 1.0"}.get(licence, licence)


def check_names(name, slug):
    p = []
    if str(name).rstrip().endswith("."):
        p.append("asset name has a trailing full stop")
    if not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", str(slug)):
        p.append("slug must be lower-case words or digits joined by single underscores")
    return p


def check_output(out, facts, video):
    p = []
    pairs = [("width", "w"), ("height", "h")]
    if video:
        pairs += [("fps", "fps"), ("frame_count", "frames"), ("duration", "duration")]
    for field, fact in pairs:
        got, want = out.get(field), facts.get(fact)
        tolerance = 0.001 if field == "duration" else 0
        if not isinstance(got, (int, float)) or isinstance(got, bool) or want is None or not math.isfinite(got) or abs(got - want) > tolerance:
            p.append(f"metadata output {field} is {got!r}, decoded file says {want!r}")
    return p


def prompt_snapshots(folder):
    return sorted(p.name for p in folder.iterdir() if p.is_file() and
                  (re.search(r"\.(?:pre[^.]*|v\d+)(?:\.|$)", p.name, re.I) or
                   p.suffix.lower() == ".bak"))
