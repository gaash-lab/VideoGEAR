# Reproducing VideoGEAR

Details behind the [README](README.md): building the media from the providers, the judge, every analysis of the
paper, the evaluated generators, the curation records and the datasheet. Run every command from the repository root.

## Contents

- [Build the media from the providers](#build-the-media-from-the-providers)
- [The judge](#the-judge)
- [Every analysis of the paper](#every-analysis-of-the-paper)
- [Run the evaluated generators](#run-the-evaluated-generators)
- [Curation records and validation](#curation-records-and-validation)
- [Datasheet](#datasheet)
- [Responsible use](#responsible-use)

## Build the media from the providers

The Hugging Face dataset holds every media file ([README](README.md#get-the-data)). `get_videogear.py` can also build
each file from its provider: for every file, `assets.jsonl` gives the provider page, the download link, the SHA-256
of the provider original (where recorded), the exact recipe that made the benchmark file, and that file's SHA-256 and
fingerprint. The script downloads each original, applies its recipe and verifies the result.

**1. Get the free API keys** (every Pexels and Pixabay file is requested through the provider's official API):

```bash
export PEXELS_API_KEY=...     # https://www.pexels.com/api/   (1,270 files)
export PIXABAY_API_KEY=...    # https://pixabay.com/api/docs/ (11 files)
```

**2. Build and verify:**

```bash
python get_videogear.py                  # all 1,374 files
python get_videogear.py --batch 7        # one batch of 36 items
python get_videogear.py --item TVE-Inverse-19
python get_videogear.py --batch 11 --view   # also writes pages to browse the items (view/)
```

For each Pexels or Pixabay file the script makes one API request with your key, then downloads the file from the
provider's file server: the recorded link when it is still served (the exact file the benchmark was made from), else
the file the API names. It keeps to the Pexels limit of 200 requests an hour (about 6.5 hours for all Pexels files).
It can stop and go on: files already present and verified are kept and need no new request. A key the provider
refuses stops the run with the provider's message. Wikimedia Commons files come from their public file links, 10 s
apart. Each file ends as one of:

| Result | Meaning |
|---|---|
| `exact` | byte-identical to the benchmark file |
| `verified` | same content, different bytes: a 16×9 (video) or 16×16 (image) grey fingerprint of every frame matches the benchmark file (worst frame ≥ 45 dB, mean ≥ 50 dB PSNR). This is the normal result for a video on another computer: the H.264 bytes depend on the CPU thread count and the decoder |
| `approximate` | one image (SRVG-Inverse-24) is a hand edit of its provider photo; its recipe rebuilds it at 46 dB |
| `skipped` | a Pexels or Pixabay file without its API key |
| `failed` | with the reason (a removed provider file, a network error, or different content) |

Calibration of the fingerprint rule: re-encodes of the same window on other computers score at least 48.3 / 52.9 dB;
the same window shifted by one frame scores at most 45.4 / 49.9 dB; another clip at most 18 dB. Our own run over all
files is in `AVAILABILITY.md`. Recipes (`recipe.kind`): `video_window` (the recorded ffmpeg cut: start, optional 16:9
crop, 1280×720, 16 fps, 81 frames, H.264 CRF 18), `as_downloaded`, `fit_jpeg`, `convert_jpeg`, `crop_jpeg`,
`crop_resize_jpeg`, `crop_fill_jpeg`, `composite_frame`.

Photos and videos are provided by [Pexels](https://www.pexels.com), [Pixabay](https://pixabay.com),
[Wikimedia Commons](https://commons.wikimedia.org) and [Openverse](https://openverse.org); every creator and licence is
listed in `data/intake/assets.jsonl`.

## The judge

| | |
|---|---|
| Model | `Qwen/Qwen3.8-27B-FP8`, revision `017b9c7af6b5689d5dd426a76e0bc077eb5ca20a` |
| Runtime | offline vLLM 0.31.0 (torch 2.13.0+cu129, CUDA 12.9, transformers 5.17.0, OpenCV 5.0.0) |
| Decoding | one sequence at a time, greedy, seed 0, thinking off, template `stage1_template_v6` |
| Frames | every 0.25 s, grid at long side 896 |
| Hardware | one NVIDIA H100 (93.1 GiB), vLLM held to a 36.36 GiB share (`--share-gib 36.36`), stop line at 1 GiB free (`--stop-gib 1`) |
| Setup | `pipeline/judge/setup_judge_qwen38.sh 0.31.0` (weights at that revision) and `setup_judge_qwen38_cu129.sh` (runtime), under `/tmp/videogear-user/judge-qwen38`: edit `BASE` to change it, and set `VIDEOGEAR_JUDGE_MODEL` to the weights folder if it moves |

**Stage 1** asks neutral questions about one video at a time, from the item's frozen rule record; it never sees the
law, the prompt, the expected answers or the other path. **Stage 2** applies the law in code to the answers
(`stage2_v2.score`). One judge call per output video:

```bash
python pipeline/judge/judge_v2.py \
    --plan calls.json \
    --records pipeline/configs/rule_records_v2/<batch>.json \
    --frozen pipeline/configs/rule_records_v2/FROZEN.json \
    --out <result dir> \
    --template stage1_template_v6 --grid-side 896 --share-gib 36.36 --stop-gib 1
```

`evaluate_model.py judge` runs `judge_v2.py` with these settings and, as our runs did, starts a plan again up to 3
times if the engine stops; finished calls are skipped, so the step can also be run again after any stop. Flags you
add after `judge` go to `judge_v2.py` and override these. We checked the script against our own runs: for all 1,440
calls of one evaluated model, `plan` writes exactly the calls the judge of record received (same videos, inputs,
reference order and records), and `score` on the stored answers of two models gives tables equal to the scores of
record.

## Every analysis of the paper

Every number comes from the stored judge answers and human ratings; no GPU is needed.

**Model scores** (every table of model results): Stage 2 and the table code run again on the stored answers; every
item and table must be identical.

```bash
python pipeline/judge/reproduce_scores.py
```

**Paper tables** (results by task and law, human check by task, second reading, ablations, tasks, Law against doing
nothing): fills `reproduced_tables/*.tex`, identical to the paper's tables.

```bash
python -X utf8 tools/paper_tables/make_results_tables.py
```

**Human check** (reference label, validation gate, baseline comparison): identical to
`artifacts/judge_v2/analysis/human_check_d273/final.json`.

```bash
python pipeline/judge/human_check_d273.py final artifacts/judge_v2/ratings/d273 <out>
```

**Per-model human checks and operation pairs**: rewrites `model_checks.json` and `operation_pairs.json` (identical).

```bash
python -X utf8 pipeline/judge/human_check_models.py
```

**Failure analyses** (where the chain breaks, operation kinds): rewrites `failure_analyses_d290.json` (identical).

```bash
python -X utf8 pipeline/judge/failure_analyses.py
```

**Law score of a video in which nothing happens**: rewrites `law_floor_d323.json` (identical).

```bash
python -X utf8 pipeline/judge/law_floor_d323.py
```

**Closed model, scores on the subset**: rewrites `gemini_s2/native.json`, `480p.json` and `open_models_only.json`
(the open models on the same items), all identical.

```bash
python -X utf8 pipeline/judge/report_gemini.py --round gemini_s2 --arm native \
    --known-failed-items TVE-Commutativity-27
python -X utf8 pipeline/judge/report_gemini.py --round gemini_s2 --arm 480p \
    --known-failed-items TVE-Commutativity-27
python -X utf8 pipeline/judge/report_gemini.py --open-only \
    --known-failed-items TVE-Commutativity-27
```

**Closed model, paired comparison and its two tables**: rewrites `gemini_s2/paper_numbers.json` (identical) and fills
`reproduced_tables/supp_closed_*.tex`.

```bash
python -X utf8 pipeline/judge/gemini_paper.py
```

**Closed model, human check**: identical to `artifacts/judge_v2/analysis/human_check_gemini/final.json`.

```bash
python -X utf8 pipeline/judge/human_check_gemini.py final artifacts/judge_v2/ratings/d327 <out>
```

**Ablations**: rewrites `ablation_d290.json` (identical).

```bash
python -X utf8 pipeline/judge/ablation_analysis.py
```

**Judge check, chained calls scored strictly**: rewrites `chain_strict.json` (identical).

```bash
python -X utf8 pipeline/judge/chain_strict.py
```

**Judge check, frame rate and thinking**: rewrites `judgecheck_20261117.json` (identical).

```bash
python -X utf8 pipeline/judge/judgecheck_compare.py
```

**Judge check, videos built to pass**: rewrites `known_pass_g896.json` (identical; 9 of 13 items pass).

```bash
python -X utf8 pipeline/judge/known_pass_score.py --score
```

**Static edits** (SSIM of TVE and TAE outputs against their source; needs the media and the model outputs from the
Hugging Face dataset): rewrites `a6_ssim.json`.

```bash
python -X utf8 pipeline/judge/a6_ssim.py
```

**Prompt enhancers and model size**: rewrites `d328/readout.json` (identical) and fills
`reproduced_tables/supp_d328_*.tex`.

```bash
python -X utf8 pipeline/judge/d328_analysis.py
python -X utf8 tools/paper_tables/make_d328_tables.py
```

The videos built to pass are drawn on the benchmark's source media, so they are not shipped:
`python -X utf8 pipeline/judge/known_pass.py` rebuilds them once the media are in place.

## Run the evaluated generators

| Model | Tasks | Official code | Weights |
|---|---|---|---|
| Bernini-R-1.3B | T2V, SRVG, MRVG, TVE, RVE, TAE | [bytedance/Bernini](https://github.com/bytedance/Bernini) | [ByteDance/Bernini-R-1.3B-Diffusers](https://huggingface.co/ByteDance/Bernini-R-1.3B-Diffusers) |
| Cosmos3-Edge | T2V | [NVIDIA/cosmos-framework](https://github.com/NVIDIA/cosmos-framework) | [nvidia/Cosmos3-Edge](https://huggingface.co/nvidia/Cosmos3-Edge) |
| JoyAI-Video-Edit | TVE, RVE, TAE | [jd-opensource/JoyAI-Video-Edit](https://github.com/jd-opensource/JoyAI-Video-Edit) | [jdopensource/JoyAI-Video-Edit-Diffusers](https://huggingface.co/jdopensource/JoyAI-Video-Edit-Diffusers) |
| Lance-3B | T2V, TVE, TAE | [bytedance/Lance](https://github.com/bytedance/Lance) | [bytedance-research/Lance](https://huggingface.co/bytedance-research/Lance) |
| LoomVideo | T2V, MRVG, TVE, RVE, TAE | [Multimedia-Semantic-Analytics-Lab/LoomVideo](https://github.com/Multimedia-Semantic-Analytics-Lab/LoomVideo) | [MSALab/LoomVideo](https://huggingface.co/MSALab/LoomVideo) |
| LTX-2.5 | T2V | [Lightricks/LTX-2](https://github.com/Lightricks/LTX-2), [huggingface/diffusers](https://github.com/huggingface/diffusers) | [Lightricks/LTX-2.5-Diffusers](https://huggingface.co/Lightricks/LTX-2.5-Diffusers) |
| Phantom-Wan-1.3B | SRVG, MRVG | [Phantom-video/Phantom](https://github.com/Phantom-video/Phantom) | [bytedance-research/Phantom](https://huggingface.co/bytedance-research/Phantom) |
| SANA-Streaming | TVE, TAE | [NVlabs/Sana](https://github.com/NVlabs/Sana) | [Efficient-Large-Model/SANA-Streaming_bidirectional](https://huggingface.co/Efficient-Large-Model/SANA-Streaming_bidirectional) |
| SANA-Video2B | T2V | [huggingface/diffusers](https://github.com/huggingface/diffusers) | [Efficient-Large-Model/SANA-Video_2B_480p_diffusers](https://huggingface.co/Efficient-Large-Model/SANA-Video_2B_480p_diffusers) |
| Wan2.1-VACE-1.3B | T2V, SRVG, MRVG | [Wan-Video/Wan2.1](https://github.com/Wan-Video/Wan2.1) | [Wan-AI/Wan2.1-VACE-1.3B](https://huggingface.co/Wan-AI/Wan2.1-VACE-1.3B) |

```bash
python pipeline/shared/run_call.py --model <model> --plan <plan.jsonl> \
    --job-id <id> --artifact-root <root>
```

Each model has its official checkpoint and code pinned in `pipeline/models/<model>/setup.sh` and `weights.json`. Its
adapter builds the official command: seed 0, no prompt enhancer, no masks, the model's native output format. Plans
come from the model's `build_main_plan.py` over `data/intake/index.jsonl`. The setup scripts were written for our
cluster; on another machine, adjust the install folders and module lines at their top.

The closed model runs through the Gemini API (paid; `pip install -r pipeline/models/gemini_omni_1_2_flash/requirements.txt`;
the key is read from `GEMINI_API_KEY` and never written). Its plan is `pipeline/configs/closed_20261107/gemini.jsonl`
(rows with `rank` ≤ 2 are the 72 items of the paper), and `run_call.py --model gemini_omni_1_2_flash` sends one call.
The service may change or retire the model; the stored judge answers keep the paper's numbers checkable.

The outputs of every model, as the judge of record scored them, are in the Hugging Face dataset under
`outputs/<study>/<model>/<call id>.mp4` (`main`, `ablation_d290`, `ablation_d328`, `gemini_s2`), listed with their
SHA-256 in `outputs/index.jsonl`.

## Curation records and validation

Every item was written by a curator, reviewed by both curators against its media, and confirmed by both against the
SHA-256 of its final prompt and media. `curation_pipeline/` holds the tools that keep those records honest:

- `rules.py` and `RULES_CATALOGUE.md`: every rule an item must pass;
- `records.py`: changes to an item through an old-value check, one logged line per fix, and the curators' confirmation;
- `assets.py`, `media.py`: replacing an asset and cutting a source window;
- `validate.py`: the validator we ran over every batch folder during curation; `--online` compares each media record
  with the provider page facts read during curation.

These tools work on the curators' batch folders (`data/batches/batch_NNN/` with their records), which this
repository does not hold; the checks that matter for users run on the shipped manifest with `check_videogear.py`.
The provider page facts are shipped as evidence: `data/intake/online/pages.jsonl`, one line per page read (page
alive, creator, licence, AI-generated label, the time it was read; the newest line for a page wins, and older lines
include assets that were later replaced). `data/trial/batches/batch_099/` shows the records of a trial batch made
with the pipeline. The candidate search tool used during curation is not part of this release.

## Datasheet

- **Purpose.** Test whether video generation and editing models follow instructions that obey six algebraic laws in
  six task families.
- **Composition.** 1,080 items, 30 in each task–law cell; 360 items have two paths, so 1,440 model calls for a model
  that covers every task. 1,374 media files: 540 source videos (one 5.0625 s window, 81 frames at 16 fps, 1280×720,
  silent) and 834 reference images, from Pexels (1,270), Wikimedia Commons (91), Pixabay (11) and Openverse (2). No
  asset is used twice.
- **Collection.** Two curators built 30 batches: each asset was chosen from a board of candidates, each prompt and
  expected success was written by a curator, reviewed by both curators and confirmed by both against the hashes of the
  final prompt and media. The curation pipeline validated the whole set.
- **Licences.** Each media file keeps its provider licence (`license`, `license_url`, `creator` in `assets.jsonl`).
- **Personal data.** The media are provider stock files under the licences above; the manifest keeps the creator
  names only for attribution and holds no other personal data.
- **Uses.** Evaluating instruction following of video generation and editing models. Not for training.
- **Maintenance.** Dataset version `v2026-10-28`; report it with every result. When a provider removes or changes a
  file, the asset is replaced through the curation pipeline and the benchmark gets a new dataset version; results are
  compared only within one version.
- **Names.** Internal identifiers keep their working form: `Dnnn` refers to an entry of our design log; `R01`–`R20`
  name the rule-record batches, `C01` the controls, `d273` the human check, `d290` the ablations, `d327` the closed
  model's human check and `d328` the prompt-enhancer and model-size runs; `mig_g896_20261103` names the judge run of
  record. The two curators appear as `curator_A` and `curator_B`.

## Responsible use

- All videos produced by the evaluated models are **machine generated**; label them as such wherever you show them.
- The benchmark is for evaluation; do not use its prompts, media or outputs to train models.
- Media keep their own licences and terms. People who appear in stock media may not be shown in a bad light or in an
  offensive way (Pexels licence).
- To have something removed (a media file, a preview, an output), or to report a problem, please
  [open an issue](https://github.com/gaash-lab/VideoGEAR/issues). We remove items on request.
