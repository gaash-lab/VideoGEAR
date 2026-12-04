# Curation protocol

This is the method source for the data curation part of VideoGEAR.
Use D193 and its addenda in `docs/project/decisions.md` as the authority.
Apply the rules in `RULES_CATALOGUE.md` to every accepted item.
Read `AGENTS.md` in this folder before work.
curator_A approved the method on 2026-10-10 (P1-P6, D194).

## Purpose and scope

A full batch has 36 items.
It has one item for each of 6 tasks and 6 laws (BAT1, GRD10).
Commutativity and Non-commutativity have two paths.
The other laws have one path.
A full batch therefore has 12 paired items and 48 paths.
Each path is one independent model call.

| Task | Name | Sources | References |
| --- | --- | --- | --- |
| T2V | Text-to-Video Generation | 0 | 0 |
| SRVG | Single-Reference Video Generation | 0 | 1 |
| MRVG | Multi-Reference Video Generation | 0 | 2 or 3 |
| TVE | Text-Guided Video Editing | 1 | 0 |
| RVE | Reference-Guided Video Editing | 1 | 1 |
| TAE | Temporal Action Editing | 1 | 0 |

The law fields are `Identity`, `Idempotence`, `Inverse`, `Commutativity`,
`Non-commutativity`, and `Last-write-wins`.
The item ID is `TASK-Law-NN`.
Use `NonCommutativity` and `LWW` in the ID.
The final number is the batch number, with at least two digits.
For example, `TVE-Identity-31` belongs to `batch_031` (ID1, GRD10).

Keep benchmark inputs in `data/batches/`.
Keep delivered source records in `data/source/`.
Keep intake checks and change records in `data/intake/`.
Use `data/trial/` for the real creation trial outside the benchmark.
The trial does not belong to the benchmark prompt corpus (OVL1).
Creation checks still compare trial assets with benchmark assets (PRC3).

## Data layout and record authority

```text
data/batches/batch_NNN/
  items.jsonl
  delivery.json
  input/<TASK>/<ITEM>/
    assets_needed.txt
    <slug>/
      metadata.json
      video.mp4 or image.jpg
      contact_sheet.jpg
  curation/
    plan.json
    candidates.jsonl
    picks.jsonl
    fetched.jsonl
    runs.jsonl
    search_errors.jsonl
    sheets/
data/intake/
  index.jsonl
  fixes/
  online/pages.jsonl
  reviews/media_screens.jsonl
  reports/
  replaced/<ID>/<slug>/
  import_log.txt
```

`items.jsonl` is the truth for item text and the review record.
Each row has `id`, `batch`, `task`, `law`, `owner`, `prompt`,
`expected_success`, and `review`, in that order.
Use one row for each ID.
The loader takes the last row for a duplicate ID.
Do not use duplicate rows as change history.
The writer replaces the file atomically with rows sorted by ID.

`assets_needed.txt` is a derived reading file.
It gives the input specification, asset lines, and the item prompt.
The validator compares it with the item record and asset metadata (FS1-FS7).
Keep its Windows CRLF line ends.
`metadata.json` records the installed asset, its provider, its rights,
its transform, and the output file hash.
`delivery.json` records curators and file hashes at delivery or creation.
It is not the hash record for later changes.

| Record | Write rule | Effective entry |
| --- | --- | --- |
| `intake/fixes/*.jsonl` | Append only | Keep every old/new change in order; do not erase a fix. |
| `intake/online/pages.jsonl` | Append only | Last line for `key`, in the form `provider:provider_id`. |
| `intake/reviews/media_screens.jsonl` | Append only | Last line for `(sha256, screen)`. |
| `curation/candidates.jsonl` | Append only | Last line for the same slot, provider, and provider ID. |
| `curation/picks.jsonl` | Append only | Last action for the same slot, provider, and provider ID; active `pick` actions select assets. |
| `curation/fetched.jsonl` | Append only | Last line for the slot and the selected provider and provider ID. |
| `curation/runs.jsonl`, `curation/search_errors.jsonl` | Append only | Keep every event. |
| `intake/import_log.txt` | Append only | Keep every import event. |

Do not append to `index.jsonl`.
The validator rebuilds it atomically.
It contains accepted items, prompt hashes, paths, and installed media facts.
`plan.json`, item records, metadata, reading files, and validation reports
are current files, not append-only logs.
Keep superseded media in `intake/replaced/`.
Do not overwrite an existing provenance copy.

## New-batch workflow

Run commands from the project root.
The commands below use batch 31 as an example.
Use the intended new batch number and its slot IDs in an actual run.
Complete every slot of the plan before delivery of a full batch.
Keep API keys only in `PEXELS_API_KEY` and `PIXABAY_API_KEY` in the environment.
Do not put a key or an email address in a file or a request.

### Plan

```powershell
rtk proxy python -B curation_pipeline/create.py plan 31 --theme "Shapes" --mrvg-refs 2
rtk proxy python -B curation_pipeline/create.py plan 31 --set "TVE-Identity-31/source1" --query "moving green shapes" --note "whole frame"
```

This writes `curation/plan.json` and appends a run record.
The plan has 36 items and 42 slots with two MRVG references.
It has 48 slots with `--mrvg-refs 3`.
The initial plan leaves each query empty.
Use `--set`, `--query`, and `--note` for each asset slot.
Choose one theme with enough distinct objects and scenes (BAT5).
Check the intended operations and visible targets before search (MED6).

### Search

```powershell
rtk proxy python -B curation_pipeline/create.py search 31 --per-slot 12
```

This appends candidates to `curation/candidates.jsonl`.
It searches unpicked slots and rejects empty queries.
Use `--slot "TVE-Identity-31/source1"` to search one slot.
With keys, search uses the configured Pexels and Pixabay APIs.
Without keys, search uses Pexels pages in Chrome.
The candidate filter checks basic size, provenance, prior use, and picks.
It does not prove every judgement rule.
Check provider rights and visible content before a pick (LIC1-LIC11, SYN2).

### Board and human pick

```powershell
rtk proxy python -B curation_pipeline/create.py board 31 --port 8765
```

Open `http://127.0.0.1:8765`.
The board serves slots with nonempty queries.
It shows images and video previews with four sampled frames.
A person checks the provider page and picks each asset (BRD1-BRD7).
Compare the preview with the slot note and the intended operation.
Check count, visibility, rights, and unwanted text or logos.
Reject an unsuitable asset with a reason.
Use `Find more` to request another search for that slot.
Reject and more actions search only that slot.
The server records clicks at once in `picks.jsonl`.
It records search errors in `search_errors.jsonl`.

An existing pick closes its slot.
Use `Change pick` with a reason to remove an uninstalled pick.
The board appends a rejection of that pick and opens the slot again.
Use `--reopen "TVE-Identity-31/source1"` for another person-approved pick.
Search or rejection in a reopened slot keeps its current pick.
An installed slot cannot be reopened.
Use the asset-change workflow for an installed asset.

### Fetch provider originals

```powershell
rtk proxy python -B curation_pipeline/create.py fetch 31
```

This fetches each selected original into the provider cache in `%TEMP%`.
It appends `curation/fetched.jsonl`.
It creates whole-video overview sheets in `curation/sheets/` at 2 fps.
It checks page status, creator, AI label, file identity, and decoding.
Compare each original with its picked preview (IDN1-IDN4).
Read the whole-video overview before the choice of a window (SRC19).
Check the source dimensions with the recorded probe facts.
Choose a continuous window with every edit target in view (SRC6-SRC11).

### Prepare evidence and install

```powershell
rtk proxy python -B curation_pipeline/create.py install 31 "TVE-Identity-31/source1" --name "Moving shapes" --slug moving_shapes --search "green shapes" --start 0
```

Run this command first without `--confirm-sheets`.
It writes a prepared clip and check sheets under `curation/sheets/<ITEM>/`.
It exits with a refusal after evidence creation.
It does not install the asset folder.
For a source, read both 4 fps dense sheets and the full-frame sheet.
The full-frame sheet samples frames 0, 16, 32, 48, 64, and 80.
Read the 9x9 every-frame sheet for events between the sampled frames.
Its 81 tiles have a width of 320 px.
Inspect the whole clip and small details against PRC1 and MED15.
For a reference, read the prepared image and its 1600 px review copy.
The reference output has a maximum side of 2048 px.
Check the original, the prepared media, and the picked provider ID by eye.
Do not confirm evidence with an unseen detail.

```powershell
rtk proxy python -B curation_pipeline/create.py install 31 "TVE-Identity-31/source1" --name "Moving shapes" --slug moving_shapes --search "green shapes" --start 0 --confirm-sheets
```

Repeat the same arguments after the eye check.
This creates the asset folder, media, metadata, and contact sheet.
Use `--crop x,y,w,h` for a crop in provider pixels.
Use `--length` only for an allowed retime.
Use `--pre "decimate=cycle=5"` only for the allowed pulldown correction.
Repeat preparation and installation for every source and reference slot.
No installation is needed for T2V.

### Create item records

```powershell
rtk proxy python -B curation_pipeline/create.py items 31 --owner "Test owner"
```

Replace the example owner with the actual owner.
This writes `items.jsonl`, `delivery.json`, and CRLF `assets_needed.txt` files.
It creates records only for items with every required slot installed.
T2V items have no slots and can be created at once.
New records have empty prompts, expected success, and `e_check`.
They are not ready for acceptance.

### Draft, approve, and record prompts

There is no `create.py prompts` subcommand.
Draft prompts from the installed media (PRC12).
A person approves each prompt and its expected success (D193.3).
Check all judgement rules against the media.
Use short asset words, not the full asset name (D193 addendum 4, TXT5).
Use order words and visible anchors, not absolute times (TXT7).
Apply the exact opening, path, and length rules (OPN1, TXT3, TXT9).
Keep expected success and review notes out of model prompts (CON8, JDG4).

Start Python to use the logged record API:

```powershell
rtk proxy python -B
```

For example, record approved fields of one new item:

```python
import sys
sys.path.insert(0, "curation_pipeline")
import records
batch, item = 31, "TVE-Identity-31"
reason = input("Reason for the record change: ")
for field in ("prompt", "expected_success", "review.e_check"):
    old = records.load_items(batch)[item]
    for key in field.split("."):
        old = old[key]
    new = input("Approved value for " + field + ": ")
    new = new.replace("\\n", "\n")
    records.change(batch, item, field, old, new, reason, "test")
```

The example log name is `test`.
Choose the actual fix-log name for the run.
Enter literal `\n` for a line break in expected success.
Each call checks the old value and appends a fix line.
Record the actual media checks in `review.e_check` and `review.notes`.
Preserve the leading D158 window line for an editing item.
Set review flags and status through `records.change` when needed.
Check corpus overlap before approval and after a change (OVL1, PRC4).

```powershell
rtk proxy python -B curation_pipeline/create.py items 31 --sync --reason "<why the text changed>" --log <name>
```

This copies current prompts into the derived reading files for created items.
A changed reading file needs `--reason`; the old and new text go to `data/intake/fixes/<name>.jsonl`.
It does not draft or approve text.
For delivered items without creation slots, use `records.change_text` to
update the exact `Prompt:` line with an old-value check and a fix log.

### Validate and build the index

```powershell
rtk proxy python -B curation_pipeline/validate.py 1-31
rtk proxy python -B curation_pipeline/validate.py 1-31 --online
rtk proxy python -B curation_pipeline/validate.py 1-31 --online --index
```

Use the full range of actual benchmark batches for the index.
Do not include a missing batch or the trial.
The validator has no `--data` option.
It uses the canonical `data/` root.
Fix every reported problem before delivery.
Review every change to an indexed item before an index rebuild (IDX1).
Set a new `DATASET_VERSION` in `validate.py` for changed indexed items.
Only after that review, use `--allow-changes` with `--index` if needed.
Do not use that flag to accept an unresolved finding.

## Changes to an existing batch

Use `assets.py` for asset changes.
Use a JSON spec with a nonempty `reason`.
Use `--log <name>` to select `data/intake/fixes/<name>.jsonl`.
Every fix line has `id`, `field`, `old`, `new`, `reason`, and `date` (FIX1).
An operation can write several lines.
Check the media and prompt again after every change (FIX2).

| Operation | Use and required spec | Fix-log fields |
| --- | --- | --- |
| `window` | Same source, new window. `url`, `start_s`, `reason`; optional `crop`, `length_s`, `pre_filter`, `dry`. | Metadata `source_file_url,transform,output`; item `review.notes`. |
| `replace` | New asset in a slot. `old_slug`, `new_slug`, `new_file`, `asset_name`, `search_query`, `provider`, `provider_id`, `page_url`, `file_url`, `creator`, `license`, `license_tier`, `license_url`, `review_note`, `reason`. A video also needs `transform`; tier B needs `title`. | Metadata `asset`; asset line in `assets_needed.txt`; source `review.notes` for a video. |
| `rename` | Same media, corrected name, slug, or search words. `old_slug`, `new_slug`, `asset_name`, `search_query`, `reason`. | Metadata `asset_slug,asset_name,search_query`; asset line. |
| `drop` | Remove an excess MRVG or RVE reference. `slug`, `reason`. Keep MRVG at 2-3 and RVE at 1. | Moved folder; removed asset line; input specification. |
| `upgrade` | Same reference asset, larger provider file (REF10). `slug`, `url`, `reason`; optional `max_side`, default 2048. | Metadata `source_file_url,transform,output`. |

```powershell
rtk proxy python -B curation_pipeline/assets.py window <ID> <spec.json> --log <name>
rtk proxy python -B curation_pipeline/assets.py replace <ID> <spec.json> --log <name>
rtk proxy python -B curation_pipeline/assets.py rename <ID> <spec.json> --log <name>
rtk proxy python -B curation_pipeline/assets.py drop <ID> <spec.json> --log <name>
rtk proxy python -B curation_pipeline/assets.py upgrade <ID> <spec.json> --log <name>
```

Replace angle-bracket arguments before a run.
Only `window` implements a dry run.
Put `dry` with an output directory in its spec first.
Read the resulting clip and sheets before a second run without `dry`.
The other four operations have no dry-run flag.
Do not add a `dry` field and assume that it prevents a write.
Check a proposed change on a short-path scratch copy before a live write.
The `assets.Item` API accepts a separate data root for a scratch copy.
The `assets.py` CLI has no separate-data option.

`window` copies the old clip before installation.
`replace` copies the old media and metadata before removal of live files.
`upgrade` copies the old image.
`drop` moves the whole reference folder to `intake/replaced/`.
`rename` records `rename_history` without a media copy.
Metadata keeps `superseded_windows`, `replacement_history`, or previous
transform and output fields for the applicable change (MET5).
Use `records.change` for related prompt, status, and review changes.
Run the validator over all benchmark batches after a change (RUS4, REL4).

## Validation and eye verdicts

Offline validation writes `data/intake/reports/batch_NNN.json` and `.md`.
It checks records, reading files, folders, metadata, hashes, full media
decoding, source dimensions, audio, scenes, and reference size.
It compares reuse and prompt overlap across every batch with `items.jsonl`.
Media facts are cached by SHA-256 in `%TEMP%/videogear_media_cache.json`.
Even an offline validation run writes reports and this cache.

`--online` reads cached page facts from `intake/online/pages.jsonl`.
It does not fetch a provider page.
Missing facts and an unknown page state are problems.
For a page check in an authorized curation run, use:

```powershell
rtk proxy python -B curation_pipeline/online.py fetch 1-30 --refresh
```

Use the actual batch range.
Use `--provider Pexels` to limit a fetch to that provider.
The fetch appends page facts with an access time.
A bot wall means unknown, not a verified dead page.
Replace an asset with a confirmed missing provider page (MET8).
Check the creator and the licence against the page (INT10, LIC3).

| Screen | Code constant or limit | Hit condition |
| --- | --- | --- |
| Letterbox (MED13) | `LETTERBOX_LIMIT = 0.15` | Width or height bar share greater than 0.15. |
| Motion (MED8) | `MOTION_FLOOR = 0.1` | Mean grey-frame difference less than 0.1. |
| Retention (MED14) | `RETENTION_FLOOR = 0.55` | Tracked first-frame point share less than 0.55, when measured. |
| Scene change (SRC5) | `SCENE_LIMIT = 0.2`, `SCENE_FROM = 0.07` | Scene score greater than 0.2 at a time greater than 0.07 s. |

Letterbox uses grey values at most `DARK = 18` with `COVERAGE = 0.96`.
It checks both axes.
It treats a bar share at least 0.90 as a dark scene.
It also clears a bar share when the middle mean grey is less than 45.
Videos use the maximum share over five sampled frames.
Motion uses all consecutive frames reduced to 320x180.
Retention tracks points across the clip.
Fewer than ten initial points gives no retention value.
These screens locate checks for a person.
They do not prove that a named target stays visible for all 81 frames.

An eye verdict clears a letterbox, motion, or retention hit only for the
exact installed media hash.
Append a JSON row with `sha256`, `screen`, `verdict`, and `note` to
`data/intake/reviews/media_screens.jsonl`.
Use `letterbox`, `motion`, or `retention` as the screen name.
Use `ok` only after the eye check.
Record the person's name and the observed reason in the note (REL6).
The last line for `(sha256, screen)` wins.
A non-`ok` verdict remains a problem.
A changed hash needs a new verdict.
This file does not clear scene-change findings.

`--index` includes only items without reported problems.
It refuses a changed or dropped indexed item unless `--allow-changes` is set.
The flag does not itself enforce review or a new version.
Check the reported item count and all batch-level findings before acceptance.
`--records` checks judge rule records from a supplied folder against prompt
hashes (REC6).
Judge rule records wait for the evaluation design (D193 addendum 2).
Do not describe validation without `--records` as judge readiness.

## Media acceptance

Accept source windows with 81 frames at 16 fps, 1280x720, and no audio
(SRC1, SRC23, D158).
Cut from the provider original.
Keep a 16:9 crop of at least 1280x720 before scaling (SRC8).
Do not upscale or stretch.
Use a continuous shot with every named target in view (SRC6, SRC7, MED15).
Keep the extraction URL, provider-file hash, start, end, crop, and command
in the transform record (SRC2, SRC13, REL8).
The allowed retime length is 4.60-5.57 s (SRC3).
Keep the recorded retime factor within 0.9-1.1.
Do not retime a TAE source for a prompt about speed (SRC4).

Accept a reference only when its short side is at least 512 px (REF1).
Object references show the object alone and whole (REF3).
Read the image against the intended prompt and REF2, REF5, and REF9-REF18.
Do not infer content from a title or asset name.

Accept only permitted providers and tier A or B rights (LIC1, LIC2, LIC5).
Reject NC, ND, SA, YouTube, and synthetic assets.
Verify a live provider page, its creator, and the absence of an AI label
(INT10, INT11, SYN1, SYN2).
Record tier B title and attribution facts (LIC7, LIC11).
Check archive rights at item level (MED11).
Check faces and context under FACE1 and LIC8.
An automated pass does not replace the eye checks.

## Rule catalogue and verification

Use `RULES_CATALOGUE.md` for rule definitions and source references.
Its prefixes mean:

- `M`: mechanical; the validator checks the rule.
- `J`: judgement; a person or an agent records a verdict.
- `T`: tool behaviour; a creation or review tool performs the action.

`rules.py` defines shared mechanical checks.
`media.py` and `validate.py` define media checks and screen limits.
Apply judgement rules during selection, evidence review, and prompt approval.
Do not infer full catalogue coverage from the prefix alone.

Creation search uses the Pexels and Pixabay adapters. Validation also admits Commons, Internet Archive,
Openverse host labels, NASA and USDA. Admission does not prove item rights or a live page. Page readers cover
Commons, Museums Victoria, Pexels and Pixabay; the other permitted providers enter through `create.py add` (P1).
P1: for another permitted provider, the agent reads the provider page and writes one candidate JSON with an
"evidence" block (read_by, read_at_utc, creator_on_page, license_on_page, page_alive true, ai_label false);
`create.py add <batch> <slot> <file>` admits it to the board when the candidate's creator and licence equal
the page record; the fetch adds the record to `intake/online/pages.jsonl`. A person still picks it there. The fetch uses
its file_url and keeps the evidence as the page fact. A CC BY candidate installs as tier B with its title.

Source evidence: the provider overview (2 fps, whole original), both 4 fps dense sheets, six full frames at
native size and the numbered sheet of all 81 frames; the installed contact sheet has 12 tiles. For a small
detail, run `media.py detail <clip> <out dir> x,y,w,h` on the prepared clip and read the 81 native crops.
Read each reference review copy at 1600 px against the prompt. Installed-media screens do not prove the motion
of the provider original.
P2: install records transform.original_motion, the motion of the chosen interval of the provider original at
native fps (as a 16 fps equivalent). Below 0.1 the validator needs an eye verdict keyed (provider-file SHA-256,
"original_motion") in media_screens.jsonl. Assets installed before P2 have no such record.

A source that has an identity_gate needs the recorded provider ID and a true content match. A source without
the block (32 delivered sources) is identified by the provider ID in its file URL and the provider-file
SHA-256. Installation and replacement leave human_confirmation pending; a board pick is not a confirmation of
the downloaded content.
P3: `records.py confirm <item ID or batch range> --by curator_A|curator_B --note "<the person's statement>"` records a
confirmation bound to the prompt SHA-256 and the media SHA-256 of every asset, with a fix-log line. Run it
only on that person's own statement that they reviewed the item. A changed prompt or asset makes the
confirmation stale. The validator reports "confirmed N of M items by both"; both reviewers confirm every item.

The shared checks cover licence names and aliases, provider-ID forms (Pexels, Pixabay, Flickr, Commons),
plurality-key presence, decoded output facts, transform frames and fps, asset names and slugs, pending IDs,
accepted face-review markers and prompt snapshots at the batch root (a batch-level finding blocks `--index`).
The cut needs at least 16 fps; source duration is 81/16 s; the retime input is (81/16)/1.1 s to 5.57 s.
review.notes holds the parsed D158 line. rules.py owns the overlap rule; pipeline/intake/prompt_overlap.py
re-exports it. Every stage run records the Python, package, OpenCV and ffmpeg versions. `records.py export`
writes the internal licence ledger, attribution and reading workbooks; a person checks the workbook text.
P4: review flags are history; review.open_issues holds an open defect and fails the item until it is empty.
P5: the board shows every slot of the plan, also slots without a query; `create.py fetch` refuses until every
slot has a query and a candidate. `create.py plan --items A,B` declares a part of a batch (a trial, or a
replacement in a scratch root). P6: a pick needs the large view: the card button opens it, the pick happens
there, and the pick record has large_view true.

The agent drafts prompts from installed media; a person approves them. Use records.change for accepted text
and review fields. There is no prompt CLI. Initial creation is recorded in stage, candidate, pick, fetch and
delivery records. `create.py items --sync` refuses to change an existing reading file without `--reason`, and
logs the old and new text (`--log`). A run record is not a fix record. curator_A approved the six trial prompts
on 2026-10-10.

## Licence ledger, attribution and reading workbooks

```powershell
rtk proxy python -B curation_pipeline/records.py export 1-30
```

This writes `data/intake/licenses.csv`, `data/intake/ATTRIBUTION.md` and
`data/intake/reading/batch_NNN.xlsx` (16 pt headers, wrapped text) from the current
items.jsonl and metadata files. It changes no item, metadata, workbook or index file.
A tier B asset without a title stops the export. A person checks the workbook text for
clipping. Keep these internal files out of the anonymous release.

## Tests

```powershell
rtk proxy python -B curation_pipeline/test_curation.py
rtk proxy python -B curation_pipeline/test_create.py
```

`test_curation.py` reads benchmark data without changing it.
It checks exact metadata serialization round trips.
It checks overlap agreement with the intake reference on the loaded corpus.
It proves that a planted duplicate is found.
It checks selected text, ID, input, and expected-success rules.

`test_create.py` uses local generated media and a temporary data root.
It permits only file URLs and localhost network access.
It checks plans, candidate parsing, reuse filters, board actions, fetch,
the evidence gate, installation metadata, item files, and prompt sync.
It checks append-only candidate, pick, and fetch histories.
It checks reason-gated pick changes and preserved picks during a reopened search.
It checks that incomplete items produce findings.
It does not prove live provider access, a full human trial, or every
asset-change function.
