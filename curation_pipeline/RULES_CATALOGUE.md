# Rule catalogue (D193, built 2026-10-09, final 2026-10-10)

Every rule found in the old curation sources, with its source and its kind.
M = mechanical (validator checks it). J = judgement (review checklist; a person or an agent
records the verdict). T = tool behaviour (a creation or review tool must do it).
`rules.py`, `validate.py`, `create.py`, and `README.md` implement it; this file is the record of each rule and its source.

Sources: TAF = curator_A/AGENTS.md (copy data/source/curator_a_20261009); CURATOR_B = curator_B/AGENTS.md;
PEX = Pexley_vid/AGENTS.md (H:); CUR = Pexley_vid/CURATING_A_BATCH.md; SL = SOURCES_AND_LICENSING.md;
FA-T / FA-I = finalaudit.py of each fork; FP = fixpass.py; CB = pipeline/intake/check_batch.py;
D = decisions.md.

## Read so far
- ALL SOURCES READ (2026-10-09): TAF 1,373 lines, CURATOR_B 702, PEX AGENTS 928, CUR 602, SL, CAVEATS, ATTRIBUTION, IFA, THEMES head, requirements, FA-T, FA-I, FP (check functions of both forks), CB, decisions D129-D131, D146, D156-D160, D190-D193.

## Rules

### Integrity and provenance
- M INT1 media sha256 and bytes == metadata.output (FA-T, FA-I, CB). TAF b23: an image was not the
  recorded file -> replaced.
- M INT2 metadata sample_id, task, role, asset_slug, asset_name, search_query == asset line (FA-I, FA-T).
- M INT3 metadata fields not empty: provider, provider_id, creator, license, license_tier, license_url,
  source_page_url, source_file_url, accessed_at_utc (FA-T union FA-I).
- M INT4 creator is not a URL, not 'Pexels contributor'/'Pixabay contributor', no broken characters
  (TAF pilot + b23). Kaboompics form 'Kaboompics (pexels.com/@karola-g)'.
- M INT5 license_review.result == accepted_tier_<tier> (FA-T).
- M INT6 identity_gate.provider_id == provider_id when present (FA-T).
- M INT7 no active `edit_target` block (stale; renamed previous_edit_target) (FA-T, FA-I).
- M INT8 a provider id is used once across ALL batches (FA-T, FA-I, CB); also media sha256 once (CB).
- M INT9 provider id form: Commons = wiki_<page id>, never a file name (TAF b23/b24).
- J INT10 creator verified on the provider page (TAF practical notes; D193).
- M INT11 provider page still reachable (D193 new).
- T INT12 `replace` must not carry blocks of the OLD asset into the new metadata (TAF FINAL SYNC root cause);
  replacement_history entry with old provider, id, page URL, old blocks.
- T INT13 Drive folders: `window` copies, never rename + recreate (TAF NEXT).

### Licence
- M LIC1 tier A or B only (FA-*, CB, S). Tier A: Pexels, Pixabay, CC0 1.0, Public Domain/PDM, US Government
  Work; tier B: CC BY 2.0-4.0 (FA-T LIC_OK).
- M LIC2 never NC, ND, SA (FA-*, CB). SA exceptions of SL are NOT allowed (TAF b23).
- J LIC3 Commons: licence and author compared with the Commons API (TAF FINAL SYNC); Flickr-origin files: the
  real licence (TAF b24 tally counter was CC BY 2.0, recorded CC0).
- M LIC4 licence ledger in sync with metadata (FA-T make_licenses) -> in the new design the ledger is generated.

### Synthetic
- M SYN1 provider/provider_id not Gemini/Midjourney/DALL-E/Stable Diffusion/AI-generated/synthetic (FA-I).
- J SYN2 provider page has no 'AI generated' label (TAF b23 Pixabay 344920) -> new check: read the page.

### Folder structure
- M FS1 one folder for each asset line and one asset line for each folder (FA-*, CB).
- M FS2 one media file per asset: video.mp4 (source) or image.jpg (reference) (FA-I strict names).
- M FS3 no extra files in the item folder (only assets_needed.txt) or asset folder (media, metadata.json,
  contact_sheet.jpg) (FA-I).
- M FS4 asset line frames: 81 (source), 1 (reference) (FA-*, CB).
- M FS5 counts: T2V 0/0, SRVG 0/1, MRVG 0/2-3, TVE 1/0, RVE 1/1 (D156), TAE 1/0 (sources/refs).
- M FS6 assets_needed 'Input specification' == the task's input text (FA-I input_for).
- M FS7 assets_needed Prompt line == item prompt (FA-*, CB).
- M FS8 item id fits TASK-Law-NN, folder fits, one item per task-by-law cell per batch (CB).
- J FS9 a source video has contact_sheet.jpg (FA-T); reference folders need none (TAF FINAL SYNC: 197 have none).

### Source video (D158)
- M SRC1 81 frames, 16 fps, 1280x720, no audio (FA-*, CB).
- M SRC2 transform.mode window_d158 with provider_file_url, provider_file_sha256, start_s, end_s,
  ffmpeg_command (FA-I).
- M SRC3 retime_factor within 0.9-1.1. The cut keeps the historical maximum input length of 5.57 s; the input
  length is at least (81/16)/1.1 s, about 4.6023 s (the rounded 4.60 s is not an exact bound) (CB, FP cut).
- M SRC4 no retime for a TAE prompt about speed (CB).
- M SRC5 scene scan: no cut > 0.2 at t > 0.07 (FA-I).
- J SRC6 no crossfade/dissolve (scene scan misses them; dense sheets) (TAF notes).
- J SRC7 one continuous shot, no title card, no fade, no burned-in captions/watermark in the window (TAF D158 A).
- T SRC8 crop from the PROVIDER ORIGINAL, 16:9, at least 1280x720 before scale, never upscale, never stretch
  (FP cut).
- T SRC9 source frame rate >= 16 fps (FP cut); 'decimate=cycle=5' allowed for 24->30 pulldown (CURATOR_B FP).
- J SRC10 tracking: with a moving camera the target place stays in frame for the whole clip (TAF notes).
- J SRC11 order of fixes: window that holds everything > change the prompt > replace the source (TAF D158 A).
- M SRC12 editing items: fix_notes start with ONE 'D158 window:' line; none on generation items (FA-I check_notes).

### Reference image
- M REF1 short side >= 512 px (FA-*, CB).
- J REF2 IMAGE CRITERIA 1-6 (TAF): (1) count, colours, sides, states named in the prompt; (2) every extra
  object named or left out by name (RVE: also background); (3) an object cut off by the frame -> prompt shows
  it whole or does not use that part; (4) SRVG scene references: the acted-on part in view and large;
  (5) white object on a white place = not visible; (6) no text the judge must read.
- J REF3 rule B: object references show the object alone and whole; hand-held object references are replaced
  (TAF notes, precedent MRVG-NonComm-04).
- J REF4 asset name describes what the media shows (TAF b22/b23/b24: renames).
- J REF5 every image read at 1600 px before any write (TAF HARD RULE GAP).
- J REF6 never paste a reference face over a real person's face; use an inset (TAF notes).
- J REF7 MRVG 'panels' become physical photo cards moved by a hand (TAF notes).

### Prompt text
- M TXT1 >= 15 words (FP, CB).
- M TXT2 opening: editing 'Edit the source video', generation 'Render a video' (CURATOR_B FP).
- M TXT3 paired laws: split_paths works; single-path prompt never mentions paths/pairing (D146).
- M TXT4 no second 'the same' in the ' for both paths' sentence (FP, TAF b22).
- M TXT5 no pasted caption (PASTED_CAPTION regex; CURATOR_B FP: asset_name of >= 4 words pasted).
- M TXT6 a slug word (> 3 letters) of every asset in the prompt (FP, CB).
- M TXT7 no absolute or vague time (TIME_RX union: CURATOR_B 'several|couple of seconds', 'one..five|half a
  seconds', 'after a moment', 'second mark', 'first second'; CB 'at 2.5', '1:30', 'opening N seconds',
  'a few seconds').
- M TXT8 never 'reference frame(s)' (all texts: prompt, expected_success, assets_needed).
- M TXT9 <= 1,000 characters for each delivered path.
- M TXT10 RVE prompt does not imply several references (CB MULTI_REF).
- M TXT11 TAE non-Identity: an action word; no appearance words (CURATOR_B list is the longer one).
- M TXT12 'path a' inside normal words trips the splitter (TAF pilot) -> covered by TXT3.
- J TXT13 'reference image' wording only where a reference exists (TAF CONSISTENCY).
- M TXT14 prompt overlap: no shared content 5-gram, Jaccard < 0.55 across the whole corpus (prompt_overlap).
- J TXT15 TAE pure actions only (TAF TAE RULE); no appearance edits even as markers.
- J TXT16 TAE Identity names the action and its speed/order to keep; TVE Identity names visual details; never
  only 'keep everything' (TAF notes).
- J TXT17 vague object names ('a tool', 'a part'), gendered pronouns not verified (TAF b25 review).
- J TXT18 no digit/number the judge must read (E5; TAF b24).

### Item record
- M REC1 expected_success not empty; no time words in it (FA-*, CB).
- M REC2 e_check not empty (FA-*, CB).
- M REC3 review.status is No change, Prompt fixed, Asset replaced, or Asset replaced + prompt fixed at delivery.
  items.jsonl has one accepted prompt field and no fixed_prompt column; No change does not need an empty prompt.
  The delivered workbook columns stay as source history (FA-T).
- M REC4 review flags are Yes or No; a Yes flag needs other_issues (FA-T).
  P4 (curator_A 2026-10-10): flags are history; a nonempty review.open_issues is an open defect and fails the item.
- M REC5 'Earlier pass' once in fix_notes (FA-I).
- M REC6 rule record valid and tied to the prompt hash (CB, D145).

## TAF lines 455-1373 (D158 rules A-E, S, D, HARD RULE, house style, review checks, practical notes)

### Source video, more
- M SRC13 transform records crop [x,y,w,h] and start_s/end_s in provider-file seconds (TAF A).
- T SRC14 provider originals never stored in the dataset folder; cache outside (TAF A).
- M SRC15 editing review.notes starts with one line 'D158 window: <start>-<end>, crop <x,y,w,h|none> '. The
  validator parses it and compares it with metadata.transform start_s, end_s and crop; the transform holds the
  numbers. No second window record (TAF A).
- J SRC16 clip shorter than 4.60 s -> replace; replace only when the provider original is < 720p after the 16:9
  crop, shorter than 5.06 s, or captions/cuts are in every window (TAF A).
- M SRC17 frame-0 seek artefact: scene hit at 0.0625 -> shift start +0.1 s; texture false hits checked on
  frames 0-3 (TAF notes) -> validator reports hit times; J decides; an accepted hit is recorded.
- J SRC18 window starts AFTER a source action that the prompt does not name; last frame free of covering hands;
  last frame sharp; focus pull measured (Laplacian every 0.25 s) (TAF notes).
- J SRC19 choose windows from an overview of the WHOLE provider original (2 fps), not only the old clip.
- T SRC20 Pexels: /download/video/<id>/ gives the largest file; trust ffprobe, not the file name; Pixabay
  _large.mp4 (TAF notes).
- J SRC21 small subject: native-pixel crop of the 4K file; subject inside the crop in first AND last frame.
- J SRC22 landscape videos only; letterbox <= 15 % of the width, cropped (TAF S).

### References, more
- J REF9 D156 choice: keep the cleaner, brighter, hardest-to-describe reference; describe the other object in text
  only (name, colour, material, shape, size); never a text-described object that must be READ; never a photo of
  people as the text-described object; the kept image is the LAST write (TAF B + notes).
- T REF10 Commons thumbnail under 512 -> upgrade to the full-size same file, not a replacement (TAF B).
- J REF11 rule B covers worn objects and objects in use by hands; a worn-object image stays only when the scene
  uses those hands/person as its subject (TAF notes).
- J REF12 a reference showing a person with the object stays only when the prompt uses the WHOLE image as a
  picture; colour-only use of a reference is weak (TAF notes, RVE-Inverse-22).
- J REF13 a busy or cut-off RVE reference: show the WHOLE reference image as the corner picture (TAF notes).
- J REF14 MRVG: every reference has a job in the steps (moves, receives, fixes the place) (TAF notes).
- J REF15 transparent objects = white on white; low-contrast natural objects -> change object/colour (TAF notes).
- J REF16 a Pexels page title can be wrong: name what the image shows (TAF notes).
- M REF17 two objects of one kind may come from ONE image (MRVG then 2 refs): allowed.
- M REF18 portrait still references are allowed (landscape is a video rule) (TAF decisions).

### Text, more (C)
- J TXT19 everything fits in 5 s; no slow processes (melting, drying, growing); each step about 2 s with a visible
  end state (TAF C).
- J TXT20 editing prompts describe the WINDOW: start state = its first frame; everything named is visible in it;
  TAE source action visible from the first frame; change after a visible anchor or order words (TAF C).
- M TXT21 no outcome sentence in a path body (D146): split_paths raises when a body names a path; an outcome
  sentence without a path name is J.
- J TXT22 house style: openings; references, then start state, then 'First, ... Then, ...'; generation tasks
  generate (actions in the scene), editing tasks edit the footage; flag a generation prompt that only copies the
  reference (Identity excepted) or an editing prompt that creates a new scene.
- J TXT23 build the scene before the law; deterministic targets; use every supplied reference; describe only what
  the media shows; do not repeat the source's own action.
- J TXT24 law forms: Identity 'Show X. Keep X, the lighting, and the camera unchanged for the entire video.';
  Inverse names the exact start state restored; LWW both writes on the same region; NonComm states the visible
  difference.
- J/M TXT25 no unmeasurable numbers ('45 degrees', '30% brighter', 'double speed') (curator_B guide via TAF); M part:
  regex for 'NN%', 'NN degrees', 'double/triple speed', 'Nx'. (NOTE: TAF also allows 'rotate 90 degrees
  clockwise' for TVE NonComm, so 90/180 degree turns are allowed.)
- J TXT26 paired paths: the same step wording in both paths; start places given when the end depends on them;
  build both paths from one variable.
- J TXT27 one word for one thing in a paired step ('inset' vs 'frame').
- J TXT28 layer-order steps say in EACH step that the object goes on top of what lies there.
- J TXT29 geometry: a round object from above cannot be wider than the frame height; things beside it must fit.
- J TXT30 objects holding liquid stand in a described helper object; a lemon does not sit on a mug rim.
- J TXT33 brand names printed on real objects are part of the object, not named (TAF decisions, E5).

### Evaluability (E)
- J E1 each target >= about 1/20 of the frame area, whole, in focus, lit, not at the edge, visible first and last
  second; insets >= 1/10 of the frame width (prefer 1/4); a round disc a fifth or more; avoid long thin tools.
- J E2 exactly one of each target; a second of the same kind only when named by place.
- J E3 the final differs from the start in one still frame (present/absent, clear colour, position, open/closed,
  pose); not slight darkening, small size change, distant texture, speed only, 'stops moving' only, counting > 3.
  Inverse: the MIDDLE state is clear in one frame too.
- J E4 NonComm finals differ in the last frame; Comm finals equal. Ask what the LAST frame shows in each path.
- J E5 nothing needing sound, smell, temperature, reading text or digits, off-screen events.
- J E6 no camera move that takes a target out of frame or makes it very small by the end.
- M E7 expected_success headings: Starting Scene / Operation 1 / Operation 2 / Final State, or
  Path A / Path B / Consistency; one short fact per sentence (headings M, facts J). CHECK the real variants in
  batches 1-20 before making it M.
- J E8 no night/dark scenes, heavy motion blur or fast flicker where the change happens.

### Licence and providers (S), more
- M LIC5 providers (D193 add. 3): Pexels, Pixabay, Wikimedia Commons, Openverse, Internet Archive, government
  archives (NASA, USDA, ...). YouTube dropped. Flickr files reached through Openverse/Commons are allowed
  (TAF b23/b24: flickr_<id>); Museums Victoria via Openverse (b6). The provider field records the host.
  P1: a provider without a search adapter enters through `create.py add` with the agent's page evidence.
- J LIC6 reject stock watermarks, promotional logos, burned-in subtitles.
- M LIC7 tier B requires attribution: creator + licence + licence URL recorded; attribution file generated.
- J LIC8 faces allowed when the licence permits; never minors in a sensitive context; never offensive context.
- T LIC9 Commons API licence read for kept files too (b24: CC BY recorded as CC0).
- M LIC10 provider id forms: Pexels numeric, Pixabay numeric, Commons wiki_<page id>, Flickr flickr_<photo id>.

### Process (D, HARD RULE, roles)
- T PRC1 HARD RULE for every video: cut list; read the provider overview (2 fps, whole original), every 4 fps dense
  sheet, the full frames at native size (0-5 s for a 5 s window) and the 81-frame sheet; for a small detail,
  `media.py detail <clip> <out> x,y,w,h` (all 81 native crops). The installed contact sheet has 12 tiles. Every image: 1600 px copy read against the prompt. Every
  named detail (count, colour, side, timing, direction, owner) seen, not assumed. The record says what was
  checked. A skipped step = no write.
- T PRC2 sheets are rebuilt every run (old sheets can show a replaced video).
- T PRC3 reuse check against ALL batches before choosing a candidate (also sister clips of one shoot).
- T PRC4 overlap gate before the write and after.
- J PRC5 fix weak points the first time; the batch report lists 'weak points found and fixed'.
- J PRC6 no good asset -> change the prompt (objects, scene, steps) and keep the law; record old intent,
  searches, reason.
- J PRC7 reviewer is independent: no input is the truth; correctness over speed; minimal fixes keep structure.
- T PRC8 subagent workers: every media claim re-read by the orchestrator; small packages; a STATE file per row.
- T PRC9 slug, asset name and provider id must not exist in any other batch (CUR section 4).
- T PRC10 one provider asset per item, also inside one batch.
- T PRC11 every prompt edit invalidates its rule record (prompt SHA-256).

### Law definitions (TAF)
- Identity: set up a start state and keep everything unchanged for the whole video.
- Inverse: an operation, then its exact undo back to the start state.
- Idempotence: an ABSOLUTE operation, then the same operation again gives no change (never relative/additive).
- Commutativity: same operations in opposite order, same end; operations in disjoint regions (a global grade
  plus a local effect does not commute).
- Non-commutativity: the opposite order gives a different visible result; covering orders: the top item larger.
- LWW: a later write replaces an earlier write in the same place; the final value is the last write.

### Review checks of the user's guide (TAF, all J)
- visibility for the whole clip; visible change (no white-on-white, no recolour to the colour it has, no
  too-subtle change); references show what the prompt names; one of many named with extras kept or left out;
  the named place exists in the source; MRVG panel layouts give the start layout; 'scene returns exactly' is wrong
  when the subject moves; values fit the scene; source motion preserved or the edit limited; static sources: no
  playback reversal; overlays opaque with a named text colour (TVE/RVE only); tight close-ups: corners/insets or a
  wider source; Identity needs no null step.
- verdict fields: law_defect, prompt_media_mismatch, physical_impossibility, ambiguous_target,
  asset_folder_mismatch, media_quality_issue -> in the new design, the review verdict of each item.

## CURATOR_B AGENTS.md (all 702 lines read) - rules not already above

### Task roles (CURATOR_B section 4, strict)
- J ROLE1 generation tasks (T2V, SRVG, MRVG): steps are actions in the rendered scene; NO filters, no recolour of
  the frame, no overlays, no flips of the frame; recolour steps become actions (swap, cover, place, replace).
- J ROLE2 editing tasks (TVE, RVE): allowed techniques: colour filters and grades (B&W, negative, solid recolour of a
  named object or region), flips/mirrors, rotations, masks, adding/removing an object, opaque overlays, screen-fixed
  insets, picture-in-picture, split screen. Never a new scene.
- J ROLE3 TAE: no playback tricks (reversal, frame stepping); no camera move as the action; a pose counts as an action.
- J ROLE4 moving-camera sources: no edit anchored to a scene place that leaves the frame; screen-fixed places or
  whole-frame operations, another window, or another source.
- J ROLE5 RVE: say where the reference goes and how it stays registered (or that it is a screen-fixed inset).
- J ROLE6 D156 in LWW: keep the reference of the final write.

### Metadata and naming (CURATOR_B section 8)
- M MET1 metadata.law == item law; metadata.plurality present (CURATOR_B 8). (Check the real files first: pilot refs had
  no 'law' field, curator_A added it in batch 2.)
- M MET2 output block width, height, fps, frame_count, duration equal ffprobe of the file (CURATOR_B 5A).
- M MET3 transform of a window: frames 81, fps 16, retime_factor (when retimed), previous_transform kept.
- M MET4 assets_needed header count ('Two reference images') equals the reference count (CURATOR_B 8, TAF b23 merge).
- T MET5 histories in metadata: replacement_history, rename_history, superseded_windows; correction log (metafix)
  with reason; stale edit_target retired as previous_edit_target.
- T MET6 replacement media never left outside the dataset uninstalled (CURATOR_B 8).
- J MET7 no sister clip of the same shoot in one batch (CURATOR_B 8, TAF notes).
- T MET8 removed provider asset (page redirect/404, file 403) -> replace (licence unverifiable) (CURATOR_B 12) = addendum 3.

### Process (CURATOR_B)
- T PRC12 draft texts from the media, never from the old prompt (old prompts often describe content not there).
  The agent drafts prompts and expected success from installed media; a person approves them; records.change
  writes accepted text and review fields; `create.py items --sync --reason --log` copies them to the reading
  file with a fix-log line. No prompt CLI. P3: `records.py confirm` records each person's approval, bound
  to the prompt and media hashes.
- T PRC13 standard crops: 1366x720 -> [43,0,1280,720]; 4096x2160 -> [128,0,3840,2160]; 2732x1440 -> [86,0,2560,1440].
- T PRC14 provider file sizes differ from their names: ffprobe the cached original before choosing a crop.
- T PRC15 cut() refuses crops outside the provider frame or below 1280x720 / not 16:9 (ffmpeg silently clamps).
- T PRC16 creators verified for every Pexels asset (pxauthor.py JSON-LD author; pexels_search.py creator); 5 of
  24 were wrong in batch 3.
- J PRC17 re-read rule: re-read all rules before each batch.
- J PRC18 batch report: rows, windows/crops, retime rows, replacements, D156 moves, upgrades, renames,
  disagreements, weak points found and fixed, open points with what was tried.
- J PRC19 the user reviews replacements in the batch report (CURATOR_B 1.6) -> new design: the person approves picks on
  the board; replacements in review are listed in the batch report.

### Faces (CURATOR_B 5B)
- J FACE1 batches 3-10: no visible human face; batch 11 and later: permitted when the licence permits. New batches:
  permitted when the licence permits (D193 addendum). face_review block records the check.

### Discrepancies to resolve when building rules.py
- Pasted-caption threshold: CURATOR_B AGENTS.md says asset_name of >= 5 words; CURATOR_B fixpass code uses >= 4. Use the
  code value (4) only if batches 1-20 pass it; else record.
- TAE appearance list: CURATOR_B's list includes 'mirror', 'negative', 'hue', 'saturat', 'inset', 'picture-in-picture'
  (longer); CB has a shorter list. Use CURATOR_B's list; scene nouns that contain a banned word must be renamed (CURATOR_B 12).

## PEX AGENTS.md (all 928 lines read) - rules not already above

### Batch contract (updated by D156/D158/D193)
- M BAT1 36 items = 6 tasks x 6 laws, one per cell; 12 two-path items; 48 paths (PEX 1, CB).
- M BAT2 assets per batch: 18 source videos; references SRVG 6 + MRVG 12-18 + RVE 6 = 24-30 (old spec 33 = 2 refs
  for RVE and 3 for MRVG; changed by D156 and the MRVG 2-3 rule).
- M BAT3 ID spelling: Identity, Idempotence, Inverse, Commutativity, NonCommutativity, LWW; the law field keeps the
  full names (Non-commutativity, Last-write-wins); read the law from the law field. CB accepts 'Noncommutativity'
  too -> new validator: strict.
- M BAT4 a live batch folder holds dataset files only; no superseded prompt snapshots (.precrit, .prefix, .bak)
  beside the live file; desktop.ini ignored (Drive) and excluded from the release.
- T BAT5 one theme per batch: a subject or place that stock libraries tag, not a physical effect; the theme gives
  search words and enough different objects for every slot (PEX 3; THEMES_30_45.txt).
- T BAT6 tool provenance: every stage run records the tool version (PEX used the git commit; this project is not
  a git repository -> record the SHA-256 of the curation_pipeline code files). Every stage run records Python,
  package, OpenCV and ffmpeg versions in runs.jsonl. No lock that refuses a batch after an update.

### Candidate board and picks (PEX 4)
- T BRD1 collect the assets first, write the prompts second (prompts are written against media in the folder).
- T BRD2 (P5: complete board before the first download; fetch refuses a slot without query or candidate) the complete board
  exists before download or prompt writing; several frames for each video option;
  only licence-permitted options; Pexels licence confirmed for each option.
- T BRD3 a person approves each asset. A picked slot is closed. Change pick needs a reason and appends a
  rejection of the old pick; a new pick in an explicitly reopened slot also appends it. An installed slot uses
  the reviewed asset-change workflow (assets.py replace).
- T BRD4 a pick advances to the next open slot. A rejection stays on its slot; Find more also stays. Rejection
  or search in a reopened slot keeps its current pick.
- T BRD5 (P6: a pick needs the large view; the pick record has large_view true) legibility: image option cell >= 600x400 px, video frames >= 260 px wide, 3 image options in a row, large
  headings; split across more pages before a page gets crowded.
- T BRD6 picks, rejections, search requests and changed picks are recorded at once, append-only; the board is
  rebuilt from the effective last actions; an earlier mark is never erased.
- T BRD7 one candidate shows one asset only (PEX: grouped images confused the reviewer).

### Identity and integrity (PEX 4)
- T IDN1 three-way identity: the picked board option, the recorded provider id with its direct URL, and the
  downloaded file show the same content; a person sees the downloaded media and confirms; a mismatch stops the
  batch. A technical check cannot replace it.
- M IDN2 Pexels file URL names the recorded video id (video-files/<id>/ or /download/video/<id>/) (PEX: a
  neighbouring id shipped once).
- M IDN3 decode the whole file: every image decodes to the end; a JPEG ends with its end marker (FFD9); video frame
  count by full decode (PEX: an image stopped at 1 MiB, lower 43 % grey).
- M IDN4 record the file that ships: licence, creator, URL, size, hash describe the file on disk (= INT1).
- J IDN5 a new name does not repair an asset; only the media shows the truth.

### Media acceptance (PEX 4)
- M MED1 letterbox: reject when black bars take > 15 % of the width (check_letterbox.py) -> after the D158 crop,
  the validator measures bars on the installed source (cropdetect).
- J MED2 no watermark, logo or channel name burned into the picture.
- M MED3 personality-rights / model-release statement recorded with the licence (personality_rights block).
- J MED4 no person in a negative or offensive context.
- J MED5 a sports video shows real competitive action, continuing across the clip.
- J MED6 the asset fits the operation: LWW needs a bare surface; Idempotence needs a source that does not already do
  the operation; Inverse needs a state that returns.
- J MED7 the edit target stays in view for every operation and a short hold after the last one; a covered target is
  not in view (PEX visible-window rule; with D158 = E1/E6 over the 5 s window).

### Prompt (PEX 5)
- M PRM1 four openings only; generation 'Render', editing 'Edit the source video'; two-path forms
  'Render a video, producing one video for each path.' / 'Edit the source video, producing one video for each
  path.' (also: a two-path body must not open with the one-path form - 50 old rows did).
- J PRM2 every row states its starting state; two-path rows share it; every supplied reference is named and
  placed; video-edit prompts name the source motion and keep it.
- J PRM3 never write the end state into the prompt; the end state is derivable from the operations (if not, repair
  the operations). (M heuristic for review only: 'finish(es) with', 'end(s) (up) with', 'the result is'.)
- J PRM4 logically sound, physically plausible, related to the given assets; never repeat the action the source
  already does.

### Judge-related (for the judge design; placeholders until then)
- JDG1 for Idempotence, Inverse and LWW the mid state after the first operation is checked, or a do-nothing model
  passes (PEX 6 expected_mid).
- JDG2 Identity: an idle model passes; report task success and law conformance as two numbers.
- JDG3 edits keep the source motion: an Identity answer compares with the same frames of the source; 'motionless'
  fails a correct video.
- JDG4 the model never sees the answer (expected_success, rule record).

### Records and release (PEX 3, 4, 8)
- T REL1 ATTRIBUTION.md and the licence ledger are generated from the metadata, never edited by hand.
- T REL2 release = an allowlist minus an exclude list; checked.
- T REL3 write to a temp file, then move into place (no truncated ledger).
- T REL4 correct one batch, then run the global gates (reuse, overlap) over every batch.
- T REL5 the reading workbook is generated from the records; headings >= 16 pt; a person reads it for clipped text.
- J REL6 a person confirms the agent's checks: an agent may draft a check, only a person confirms it; a verdict
  needs a person's name (PEX: 268 identity rows got an AI verdict). P3: review.confirmations, by curator_A and
  curator_B for every item (curator_A 2026-10-10).

## CUR CURATING_A_BATCH.md (all 602 lines read) - rules not already above

### Reuse (CUR 4)
- M RUS1 no provider asset twice inside a batch or across batches (= INT8).
- M RUS2 no reuse of an earlier asset NAME or SLUG in any batch, also for a different object (CUR 4 rule 3).
  -> M check over all batches: slug unique, asset_name unique (verify on batches 1-20 first).
- T RUS3 collision between batches: the batch whose prompt depends on the specific content keeps the asset.
- T RUS4 run the reuse and overlap gates over EVERY batch after a correction of ANY batch.

### Media acceptance, more (CUR 3)
- M/J MED8 a source is real footage: no still photo or copied frame presented as a video, no imperceptible
  loop (TAF b2 found a frozen frame and a still photo as editing sources). A still scene filmed by a fixed
  camera is allowed (curator_A 2026-10-09: 4 such RVE sources kept in batches 2-16) and the prompt must not
  claim a camera move it does not have. M screen: mean frame difference < 0.1 -> J verdict by sha256 in
  data/intake/reviews/media_screens.jsonl (checks the provider original too).
- J MED9 one clearly visible subject, no competing objects; fully visible, not buried; plurality matches the name
  (metadata.plurality 'single' = exactly one in frame).
- J MED10 usable background for images and videos; never excuses a small, cropped or ambiguous subject.
- J MED11 government / archive media: item-level rights statement; logo, personality, third-party and endorsement
  restrictions checked; never assume a whole site is free.
- M MED12 provenance fields: source-page URL, direct download URL, creator (and institution when stated), exact
  licence and version, attribution text (tier B), access date, provider id, downloaded file name.

### Naming (CUR 7)
- M NAM1 no trailing full stop on an asset name.
- M NAM2 a slug matches [a-z0-9]+(?:_[a-z0-9]+)*: lower-case words or digits joined by one underscore, none at an
  edge; checked in creation, replacement, rename and validation.

### Prompt grid and language (CUR 5, 6)
- M GRD1 36 unique ids, 6 per task, 6 per law, path counts (12 two-path), required openings.
- M/J GRD2 scene text before operation text: a non-Identity prompt states a starting scene before 'First,'
  (M: at least one sentence between the opening and the first operation; J: it is the full scene).
- J GRD3 two-path prompts state that the SAME starting state is used for both paths.
- J GRD4 MRVG places all references together first; RVE states where each reference element enters the source and
  how it stays registered.
- J GRD5 use observed landmarks; describe what the source actually does; do not claim 'unchanged' for something the
  footage changes (a clock that counts down).
- J GRD6 concrete operations ('Turn the water blue, then freeze it' is vague).
- J GRD7 new scenarios: untouched domains, new operation verbs, no scenario repeated with a repainted object, no
  duplicate inside a batch (overlap gate compares within the batch too).
- J GRD8 Identity tails vary (overlap), e.g. 'Hold that arrangement still, with the light and the framing steady,
  to the end of the clip.'
- J GRD9 prompt clarity beats novel scaffolding: structural phrasing may repeat; scenario language must be new
  (settled argument; do not re-tighten the overlap gate without asking).

### Fix records (CUR 8)
- M FIX1 each change to existing item fields, asset fields or derived reading text has id, field, old, new,
  reason and date in the fix log; the reason is real (not empty, not 'Assistant selection'). Initial creation is
  recorded in stage, candidate, pick, fetch and delivery records; it is not a fix, and a stage event never
  replaces the old/new record of a fix.
- T FIX2 after any swap, re-read the prompt (trap 7). P3: a confirmation is bound to the media and
  prompt hashes, so the validator treats it as stale after a media or prompt change.

## SL, CAVEATS, ATTRIBUTION, INSTRUCTION_FOR_ANNOTATORS (all read)

- T LED1 licence ledger columns (SL 5): batch, sample_id, task, law, role, asset_slug, asset_name, media_kind,
  provider, provider_id, creator, license, license_tier, license_url, source_page_url, accessed_at_utc, sha256.
  Generated from metadata; ATTRIBUTION.md generated from it.
- M LIC11 tier B attribution needs author, title, source link and licence deed link (SL 3) -> check that tier B
  metadata has a title field (or the page title); verify what the files hold first.
- M IDN6 an image file named image.jpg is really JPEG (CAVEATS: 4 PNG files were named image.jpg).
- J/T IDN7 identity-gate verdicts that name an AI tool as reviewer need a person (CAVEATS P3: 286 rows) -> the
  new records hold reviewer names; an AI name is not a person's confirmation.
- M MED13 letterbox measured on width AND height, 15 % limit (IFA 2.1).
- J IFA1 two-path prompts may open the scene with 'Construct the same starting scene for both paths: ...'.
- J IFA2 LWW: the second write covers the first in the exact same place, leaving only B visible.
- J IFA3 Non-commutativity: the difference between the paths is readily observable by people and by the judge.

### Conflicts found between old documents (resolved by the newer rule)
- IFA 4.4 templates end Commutativity/Non-commutativity with 'Both paths finish with matching final states' /
  'produce visibly distinct final states'. That is an outcome sentence: D146 and PEX 5 forbid it. D146 wins.
- IFA 4.3 'MRVG places all THREE references'; now 2 or 3 (D193 add. 1). RVE 2-3 refs -> 1 (D156).
- IFA/SL/CUR: videos <= 12 s, 9-frame contact sheets, 24 fps cuts -> replaced by D158 (81 frames, 16 fps).
- SL: YouTube CC and Gemini listed as providers -> both not allowed (D193 add. 3; rule S; no synthetic ever).
- SL: two SA exceptions in batch 23 -> not allowed (TAF b23 replaced them; rule S).
- PEX 4 sports rule and face rule batch 11+: faces allowed when the licence permits for new batches.

## decisions.md data rules (D129-D131, D146, D156-D160, D190, D191 read)

- M REL7 anonymous release (D129): no owner names, private hosts, credentials or internal paths in released
  files (scan released metadata for 'C:\Users', 'H:\', user names, owner names). delivery.json and the fix log are
  internal (not released).
- M REL8 link-based release (D130): every asset has its source page URL, exact file URL, SHA-256 and extraction
  recipe (provider_file_url + provider_file_sha256 + start/end/crop/retime + ffmpeg command for sources; file URL +
  sha256 for references), so a downloader rebuilds the media. J: does a re-download of the recorded URL give the
  same bytes (CDN renditions with auto=compress may change)? Test on a sample before the release.
- J REL9 Pexels terms: redistribution and ML-dataset use need written permission (D130); open action, not a
  curation check.
- M ID1 item ids keep the spelling NonCommutativity (D190.7); the validator is strict on the six spellings.
- M SRC23 every editor reads the whole 81-frame clip (D158/D160) -> the 81/16/1280x720 rule is the input contract.
- M TXT34 1,000 characters is the encoder-safe limit (D160) = TXT9.
- J D157 no masks: nothing in the item gives a mask.
- T HID1 hidden test set: 3 of batches 21-30, marked by curator_A after the full intake (D191); the mark is stored at
  that step (not designed now).
- T IDX1 the index rebuild refuses to change indexed items without review (CB --allow-changes); D193 add. 3: Claude
  reviews and rebuilds with a new dataset version.
- Note D190.6: the workbook prompt was the truth when it differed from assets_needed.txt. After the conversion,
  items.jsonl is the truth; assets_needed.txt is a derived, human-readable file that the validator checks.

## Pexley gates (check_prompt_overlap, check_no_repeat, check_consistency, check_letterbox, check_target_in_frame, rvb_schema, build_answer_key read)

### Overlap gate: the three versions compared (2026-10-09)
- Pexley reference: 5-gram and Jaccard 0.55 only against EARLIER batches (3..N-1; pilots with --with-pilots);
  inside the batch only Jaccard >= 0.70 ('INTERNAL DUPLICATE'); no 5-gram check inside the batch.
- curator_A and curator_B overlap.py (the rule both fix passes used): each fixed prompt against EVERY other prompt of the
  corpus, same batch included, 5-gram and Jaccard 0.55. Corpus: curator_A = batches 1-29; curator_B = Pexley 3-30 with
  both workbooks' fixed prompts.
- pipeline/intake/prompt_overlap.py was equal to the reference (SCAFFOLD, STOPWORDS, NGRAM, JACCARD_LIMIT,
  normalise(); overlaps() = the fork rule: all pairs, 0.55, 5-gram inside the batch too). Since 2026-10-10 it only
  re-exports rules.py.
- M OVL1 (= TXT14, final form): every prompt of the benchmark against every other prompt of the benchmark (all
  ingested batches, both paths in one text), no shared content 5-gram, Jaccard < 0.55. Trial items are outside the
  corpus. One code copy: rules.py owns it; pipeline/intake/prompt_overlap.py re-exports it.
- M OVL2 the opening check of the gate is missing in check_batch.py (grep: no opening check). validate.py adds the
  exact opening (rule OPN1).
- M OPN1 exact opening sentence (rvb_schema OPENINGS): generation 1 path 'Render a video.'; generation 2 paths
  'Render a video, producing one video for each path.'; editing 1 path 'Edit the source video.'; editing 2 paths
  'Edit the source video, producing one video for each path.' Replaces the looser TXT2.

### Reuse (check_no_repeat)
- M RUS5 names and slugs are compared after normalisation (lower case, '_' -> ' ', spaces collapsed) and in ONE
  set: an asset name may not equal an earlier slug either. A provider id 'pending' is not allowed in a ready batch.

### Consistency (check_consistency) - rules not already above
- M CON1 no prompt declares its own end state (build_answer_key DECLARED): no sentence matching
  'Both paths (finish|end|produce|yield|conclude|result|now run) ...' or 'Path A ends ...' / 'Path B ends ...'
  (also the D146 rule, mechanical part).
- M CON2 the metadata sha256 is the sha256 of the file that ships (= INT, recomputed every run).
- M CON3 Pexels file URLs name the recorded provider id: 'video-files/<provider_id>/' or
  'download/video/<provider_id>/' for videos, 'photos/<provider_id>/' for images. Check source_file_url and each
  nonempty transform provider_file_url; check the final resolved URL before installation. A neighbouring id fails
  (RVE-Inverse-04 was downloaded from the neighbouring id).
- M CON4 standard licence names only: Pexels, Pixabay Content License, Public domain, CC0 1.0, CC BY 2.0/2.5/3.0/4.0
  (the SA names in the old list are not allowed, rule S); license_url not empty; creator has no '<'.
- M CON5 a video that has an identity_gate has content_identity_match True and the recorded provider id (False =
  fail). The identity of a source without the block (32 delivered sources) holds by the provider id in its file
  URL (CON3) and transform.provider_file_sha256; a required block would add nothing that a person checked.
- M CON6 face_review.manual_contact_sheet_review starts with 'accepted' (history field; new records: the person's
  pick on the board, BRD rules).
- M CON7 no snapshot or pre-fix copy of a prompt file beside the live one (in our layout: items.jsonl is the only
  prompt file of a batch; no *.pre*, *.v<n> copies).
- M CON8 reviewer notes never reach the model: items.jsonl review fields are not in the released prompt file.

### Letterbox (check_letterbox) - details for MED13
- Bar column: >= 96 % of its pixels at grey <= 18; bars counted from each edge inward. A share >= 90 % is a dark
  scene, not a bar; the picture between the bars must have mean grey >= 45. Limit 15 %. Videos: 5 frames at
  10/30/50/70/90 %; take the maximum. The old tool measured left/right only: MED13 adds top/bottom with the same
  rule.

### Target in frame (check_target_in_frame) - editing sources
- M/J MED14 scene retention screen: optical-flow points of the first frame; the share still in frame at the last
  frame >= 0.55, else J review (the subject may leave the frame; TAE-NonCommutativity-07 lost its target).
  The old 4 s visible-window rule was for 12 s clips; with D158 the whole 5.06 s window must keep the target in view.
- J MED15 a small named target (for example 'the topmost price') stays fully in frame for all 81 frames.

### Schema (rvb_schema)
- M GRD10 the 36-cell grid: id = f'{task}-{ID_LAW[law]}-{batch:02d}' with ID_LAW Identity, Idempotence, Inverse,
  Commutativity, NonCommutativity, LWW; the law field keeps the full name (6 names exactly as LAWS).
- Old RVE 1-2 images and MRVG 3 images are replaced (D156: RVE 1; D193 add. 1: MRVG 2-3).
