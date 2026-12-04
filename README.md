<div align="center">

# VideoGEAR

### Do Video Generation and Editing Models Obey the Algebra of Their Instructions?

**Video Generation and Editing Algebraic Rules**: a benchmark of law-structured instruction following

[![Code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightgrey.svg)](LICENSE-DATA.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](#installation)
[![Items: 1,080](https://img.shields.io/badge/items-1%2C080-2E7D32.svg)](#the-benchmark)
[![Dataset version](https://img.shields.io/badge/dataset-v2026--10--28-6A1B9A.svg)](#datasheet)

<img src="assets/teaser.png" alt="VideoGEAR: six task families, six algebraic laws, one example item for each" width="100%">

</div>

---

## Contents

- [Overview](#overview)
- [The benchmark](#the-benchmark)
- [Leaderboard](#leaderboard)
- [What is in this repository](#what-is-in-this-repository)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Get the benchmark media](#get-the-benchmark-media)
- [Evaluate your own model](#evaluate-your-own-model)
- [The judge](#the-judge)
- [Reproduce the paper's numbers](#reproduce-the-papers-numbers)
- [Run the evaluated generators](#run-the-evaluated-generators)
- [Curation records and validation](#curation-records-and-validation)
- [Datasheet](#datasheet)
- [Licences](#licences)
- [Responsible use and removal requests](#responsible-use-and-removal-requests)
- [Citation](#citation)
- [Acknowledgements](#acknowledgements)

---

## Overview

Video generation and editing models now take text, reference images and source videos as input, yet benchmarks
still judge each output in isolation. Many instructions instead define a **relation**: a no-op should change nothing,
a repeated edit should add nothing, an undo should restore the start, and edits to different objects should commute.

**VideoGEAR** tests six algebraic laws across six task families, from text-to-video generation to temporal action
editing. Its **1,080 human-curated items** fill every task–law cell equally, and **360 items pair two calls that
differ only in the order of the operations**. A two-stage judge answers neutral per-video questions, and code applies
the law.

> **Main findings.** Across 10 open models and 27 model–task pairs, no model follows these instructions reliably:
> human raters pass 10.8% of a weighted sample, and no law beyond Identity exceeds 6.4%. Visual quality is high
> (0.713) while operation accuracy is low (0.252), and about 94% of rated two-step paths fail first at the start or
> at the first step, before the law is tested. Editors often show the target state from the first frame without
> making the change. By the judge, the closed Gemini Omni 1.2 Flash does better but still fails most items, passing
> 44% of a 72-item subset (95% CI: 33–56%).

## The benchmark

### Six laws

Let $x$ be the scene's semantic state (the described initial scene for generation, the source video for editing),
$f$ and $g$ operations, $w_a$ and $w_b$ two writes to the same property, and $I$ the identity operation. $u \approx v$
means that $u$ and $v$ agree on the item's declared visible attributes; pixel equality is not required.

| Law | Form | Paths | The Law score checks |
|---|---|:---:|---|
| **Identity** | $I(x) \approx x$ | 1 | The declared state holds, unchanged, in every frame. |
| **Idempotence** | $f(f(x)) \approx f(x)$ | 1 | The repeated operation adds no further change. |
| **Inverse** | $f^{-1}(f(x)) \approx x$ | 1 | The end state equals the start state. |
| **Commutativity** | $g(f(x)) \approx f(g(x))$ | 2 | Both paths end in the same state. |
| **Non-commutativity** | $g(f(x)) \not\approx f(g(x))$ | 2 | The paths end in different states, each with its later step on top. |
| **Last-write-wins** | $w_b(w_a(x)) \approx w_b(x)$ | 1 | Only the last write remains, with no trace of the earlier one. |

Every operation must keep what the item declares as preserved, and every required intermediate event must be
visible: a correct final frame does not excuse a missing step.

### Six task families

| Task | Name | Inputs |
|---|---|---|
| **T2V** | Text-to-Video Generation | a text description of the initial scene |
| **SRVG** | Single-Reference Video Generation | text + one reference image that fixes a subject's identity or appearance (not first-frame animation) |
| **MRVG** | Multi-Reference Video Generation | text + two or three ordered reference images |
| **TVE** | Text-Guided Video Editing | a source video + text |
| **RVE** | Reference-Guided Video Editing | a source video + text + one reference image |
| **TAE** | Temporal Action Editing | a source video + text; changes what happens (an action, its timing, the order of events), not how things look |

### Controlled inference paths

Each path is **one independent model call** whose prompt states the full sequence of operations. Identity,
Idempotence, Inverse and Last-write-wins use one path. Commutativity and Non-commutativity use two: Path A asks for
*f* then *g*, Path B for *g* then *f*. The two paths share the model, the settings, the inputs, the order of the
reference images and the seed. Neither prompt mentions the other path, the law or the answer key. Prompts use order
words ("first", "then") and visible scene anchors, never absolute times.

### At a glance

| | |
|---|---|
| Items | 1,080 (36 task–law cells × 30 items) |
| Model calls for a model that covers every task | 1,440 (360 items have two paths) |
| Media | 1,374 files: 540 source videos (one 5.0625 s window, 81 frames at 16 fps, 1280×720, silent) and 834 reference images |
| Providers | Pexels 1,270 · Wikimedia Commons 91 · Pixabay 11 · Openverse (Museums Victoria, Flickr) 2 |
| Curation | every item written, reviewed and confirmed by two curators against the hashes of its final prompt and media |
| Judge | `Qwen/Qwen3.8-27B-FP8`, two stages (per-video questions, then the law in code), frozen rule record per item |

## Leaderboard

The judge's ranking of the models **within each task**, by Overall (the judge of record; 180 items per task).
± is half the width of the 95% item-bootstrap interval (2,000 replicates); **Rank** is the 95% bootstrap interval of
the model's rank. **Bold** marks the best value in each column within a task. Models are compared only within a
task: a model runs a task only if its official interface accepts the task's inputs unchanged.

<details open>
<summary><b>Scores</b> (each in [0, 1])</summary>

- **Law**: Law Adherence, the constrained states and their order.
- **Operation**: Operation Accuracy, whether the operation was carried out on the right target with its stated details.
- **Overall**: ¼ [Law + Operation + min(Scene, Operation) + min(Visual, Operation)], so a video cannot earn Scene
  Fidelity or Visual Quality without doing the operation.
- **Success**: the share of items in which every Law and Operation question of every path is answered as expected.

Scene Fidelity and Visual Quality did not pass the validation gate against human ratings; they enter Overall only
through the cap above and are in `judge_results/<model>/scores.json`.

</details>

**Text-to-Video Generation (T2V)**

| Model | Rank | Law | Operation | Overall | Success |
|---|:---:|:---:|:---:|:---:|:---:|
| LTX-2.5 | 1 | **0.426 ± 0.051** | **0.606 ± 0.054** | **0.509 ± 0.043** | **0.228 ± 0.064** |
| Lance-3B | 2–4 | 0.351 ± 0.044 | 0.356 ± 0.054 | 0.328 ± 0.044 | 0.117 ± 0.047 |
| Bernini-R-1.3B | 2–5 | 0.324 ± 0.044 | 0.347 ± 0.051 | 0.306 ± 0.040 | 0.100 ± 0.042 |
| Wan2.1-VACE-1.3B | 2–5 | 0.382 ± 0.044 | 0.306 ± 0.054 | 0.303 ± 0.043 | 0.117 ± 0.047 |
| LoomVideo | 3–5 | 0.315 ± 0.046 | 0.278 ± 0.052 | 0.272 ± 0.043 | 0.117 ± 0.047 |
| SANA-Video2B | 6–7 | 0.258 ± 0.037 | 0.218 ± 0.045 | 0.212 ± 0.033 | 0.050 ± 0.031 |
| Cosmos3-Edge | 6–7 | 0.261 ± 0.037 | 0.226 ± 0.046 | 0.209 ± 0.032 | 0.039 ± 0.025 |

**Single-Reference Video Generation (SRVG)**

| Model | Rank | Law | Operation | Overall | Success |
|---|:---:|:---:|:---:|:---:|:---:|
| Bernini-R-1.3B | 1 | 0.354 ± 0.042 | **0.390 ± 0.052** | **0.353 ± 0.040** | 0.106 ± 0.044 |
| Wan2.1-VACE-1.3B | 2–3 | **0.382 ± 0.044** | 0.325 ± 0.053 | 0.303 ± 0.040 | **0.122 ± 0.047** |
| Phantom-Wan-1.3B | 2–3 | 0.367 ± 0.042 | 0.292 ± 0.050 | 0.289 ± 0.038 | 0.106 ± 0.042 |

**Multi-Reference Video Generation (MRVG)**

| Model | Rank | Law | Operation | Overall | Success |
|---|:---:|:---:|:---:|:---:|:---:|
| Bernini-R-1.3B | 1–3 | 0.290 ± 0.042 | **0.289 ± 0.052** | **0.263 ± 0.038** | 0.067 ± 0.036 |
| Wan2.1-VACE-1.3B | 1–4 | **0.376 ± 0.045** | 0.237 ± 0.045 | 0.243 ± 0.034 | 0.061 ± 0.036 |
| LoomVideo | 1–4 | 0.317 ± 0.045 | 0.239 ± 0.047 | 0.235 ± 0.037 | 0.078 ± 0.039 |
| Phantom-Wan-1.3B | 2–4 | 0.332 ± 0.047 | 0.207 ± 0.047 | 0.218 ± 0.039 | **0.089 ± 0.042** |

**Text-Guided Video Editing (TVE)**

| Model | Rank | Law | Operation | Overall | Success |
|---|:---:|:---:|:---:|:---:|:---:|
| Bernini-R-1.3B | 1–3 | 0.338 ± 0.044 | **0.212 ± 0.054** | **0.236 ± 0.046** | 0.111 ± 0.047 |
| LoomVideo | 1–3 | **0.346 ± 0.047** | 0.189 ± 0.053 | 0.224 ± 0.048 | **0.133 ± 0.047** |
| JoyAI-Video-Edit | 1–3 | 0.342 ± 0.045 | 0.186 ± 0.053 | 0.216 ± 0.045 | 0.117 ± 0.047 |
| Lance-3B | 4 | 0.303 ± 0.035 | 0.132 ± 0.037 | 0.164 ± 0.029 | 0.033 ± 0.025 |
| SANA-Streaming | 5 | 0.254 ± 0.032 | 0.097 ± 0.035 | 0.131 ± 0.027 | 0.022 ± 0.022 |

**Reference-Guided Video Editing (RVE)**

| Model | Rank | Law | Operation | Overall | Success |
|---|:---:|:---:|:---:|:---:|:---:|
| Bernini-R-1.3B | 1 | **0.292 ± 0.040** | **0.285 ± 0.053** | **0.272 ± 0.038** | **0.028 ± 0.022** |
| JoyAI-Video-Edit | 2–3 | 0.289 ± 0.039 | 0.209 ± 0.047 | 0.216 ± 0.033 | 0.022 ± 0.019 |
| LoomVideo | 2–3 | 0.282 ± 0.042 | 0.181 ± 0.043 | 0.198 ± 0.033 | 0.017 ± 0.019 |

**Temporal Action Editing (TAE)**

| Model | Rank | Law | Operation | Overall | Success |
|---|:---:|:---:|:---:|:---:|:---:|
| Bernini-R-1.3B | 1 | 0.335 ± 0.041 | **0.383 ± 0.050** | **0.353 ± 0.038** | **0.094 ± 0.042** |
| Lance-3B | 2–4 | 0.293 ± 0.036 | 0.249 ± 0.048 | 0.252 ± 0.037 | 0.044 ± 0.031 |
| LoomVideo | 2–4 | **0.343 ± 0.038** | 0.221 ± 0.053 | 0.247 ± 0.043 | 0.072 ± 0.036 |
| JoyAI-Video-Edit | 2–4 | 0.279 ± 0.039 | 0.226 ± 0.051 | 0.232 ± 0.040 | 0.056 ± 0.031 |
| SANA-Streaming | 5 | 0.318 ± 0.035 | 0.169 ± 0.046 | 0.200 ± 0.034 | 0.033 ± 0.025 |

These rows are the paper's results table, generated from `judge_results/<model>/scores.json`
(`python pipeline/judge/reproduce_scores.py` rebuilds every score from the stored judge answers). To add a model,
see [Evaluate your own model](#evaluate-your-own-model); report the dataset version and the judge with every result.

## What is in this repository

| Path | What it is |
|---|---|
| `data/intake/index.jsonl` | The 1,080 final items: task, law, prompt and its SHA-256, the prompt of each path, expected success, inputs (provider, licence, creator, file hash), both curators' confirmations bound to the prompt and media hashes |
| `data/intake/assets.jsonl` | The 1,374 media files: provider page, download link, original SHA-256, recipe, benchmark file SHA-256, fingerprint, creator and licence |
| `get_videogear.py` | Builds the media here (`data/batches/...`), with the official Pexels and Pixabay APIs, and verifies each file; `--view` writes pages to browse the items |
| `evaluate_model.py` | Judges a folder of your model's outputs and scores them as in the paper |
| `check_videogear.py` | Re-runs the offline benchmark checks stated in the paper |
| `pipeline/configs/rule_records_v2/` | The frozen rule record of every item (what the judge asks) and `FROZEN.json` (their hashes) |
| `pipeline/judge/` | The judge: frames (`frames.py`), Stage 1 questions and templates (`stage1_v2.py`), the vLLM runner (`judge_v2.py`), Stage 2 code that applies the law (`stage2_v2.py`), records (`records_v2.py`), scoring and analyses |
| `judge_results/<model>/scores.json` | The scores of the ten open models, with every judge answer |
| `artifacts/judge_v2/ratings/` | The human ratings of the human check (two raters, the curators: `curator_A`, `curator_B`) and of the closed model's check |
| `artifacts/judge_v2/results/` | Judge answers of the direct-question baseline, the controls, the closed model, the ablations, the supplementary runs (prompt enhancers, model size) and the judge checks |
| `artifacts/judge_v2/analysis/` | Analysis outputs used by the paper (human check, failure analyses, ablations, closed model) |
| `pipeline/shared/`, `pipeline/models/<model>/` | The generation runner (`run_call.py`) and one adapter per model with its pinned setup (`setup.sh`, `weights.json`) |
| `pipeline/configs/ablation_d328/`, `pipeline/configs/closed_20261107/` | The prompt-enhancer and model-size runs (frozen plans, enhanced prompts with their readings) and the closed model's 72-item plan |
| `sample/index.html` | One whole batch (batch 11: 36 items, one per task and law) with a preview of every open model's output and the judge's verdict |
| `curation_pipeline/` | The record, media and validation tools of the curation (rules, records, assets, media, validator) and the rule catalogue |
| `data/trial/batches/batch_099/` | The records of a worked trial batch |
| `tools/paper_tables/`, `reproduced_tables/` | The scripts that write the paper's tables, and each table with its generated body left empty for the script to fill |
| `AVAILABILITY.md` | Our run of the media rebuild over all 1,374 files: how many were exact, verified or failed |

The repository holds **no provider media and no model weights**. Paths keep the layout of our working repository:
run every command from the repository root.

## Installation

```bash
git clone https://github.com/gaash-lab/VideoGEAR.git
cd VideoGEAR
pip install numpy pillow scipy opencv-python openpyxl
```

Python 3.10 or later, with `ffmpeg` and `ffprobe` on `PATH`. The judge and each generator have their own pinned
environments ([The judge](#the-judge), [Run the evaluated generators](#run-the-evaluated-generators)).

## Quick start

```bash
# the benchmark checks on the manifest (seconds)
python check_videogear.py

# every score of the ten models, from the stored judge answers (minutes)
python pipeline/judge/reproduce_scores.py

# one batch of media, built and verified; then open view/batch_011.html
python get_videogear.py --batch 11 --view
```

Then open `sample/index.html`: batch 11 in full, with every open model's output and the judge's verdict. The
inputs appear on that page once batch 11 is built.

## Get the benchmark media

VideoGEAR does not redistribute the media: the provider terms do not allow it. For every file, `assets.jsonl` gives
the provider page, the download link, the SHA-256 of the provider original (where recorded), the exact recipe that
made the benchmark file, and that file's SHA-256 and fingerprint. `get_videogear.py` downloads each original, applies
its recipe and verifies the result.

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
```

For each Pexels or Pixabay file the script makes one API request with your key, then downloads the file from the
provider's file server: the recorded link when it is still served (the exact file the benchmark was made from), else
the file the API names. It keeps to the Pexels limit of 200 requests an hour (about 6.5 hours for all Pexels files).
It can stop and go on: files already built and verified are kept and need no new request. A key the provider refuses
stops the run with the provider's message. Wikimedia Commons files come from their public file links, 10 s apart.
Each file ends as one of:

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

## Evaluate your own model

**1. Generate.** For every item of the tasks your model supports, run one call per path with the prompt of that
path (`paths` in `data/intake/index.jsonl`; `prompt` for a single-path item) and the item's inputs. Save each video
as `<item id>__<path>.mp4`, where `<path>` is `path_a` and `path_b` for Commutativity and Non-commutativity and
`single` for the other four laws:

```text
my_outputs/
├── T2V-Commutativity-01__path_a.mp4
├── T2V-Commutativity-01__path_b.mp4
├── T2V-Inverse-01__single.mp4
└── ...
```

A task is scored only when all 180 of its items have every path; partial tasks are refused. Keep each model call
independent (no output of one path feeds the other), use one seed for both paths of an item, and record your
settings.

**2. Judge and score.**

```bash
# the inputs of TVE, RVE, TAE, SRVG and MRVG
python get_videogear.py

# checks the folder and writes the judge plans
python evaluate_model.py plan --model my_model --outputs my_outputs

# runs the judge (GPU); run it again after any stop, finished calls are kept
python evaluate_model.py judge --model my_model

# writes eval/my_model/scores.json
python evaluate_model.py score --model my_model
```

`score` uses the paper's own Stage 2 and bootstrap code and prints Overall, Success, Law and Operation with their
95% intervals; `eval/my_model/scores.json` holds the tables by task, by law and by task × law.

`judge` runs `judge_v2.py` with the settings of the judge of record (`--template stage1_template_v6 --grid-side 896
--share-gib 36.36 --stop-gib 1`) and, as our runs did, starts a plan again up to 3 times if the engine stops; finished
calls are skipped, so the step can also be run again after any stop. The 36.36 GiB share needs a GPU with at least
46.4 GiB free; flags you add after `judge` go to `judge_v2.py` and override these. We checked the script against our
own runs: for all 1,440 calls of one evaluated model, `plan` writes exactly the calls the judge of record received
(same videos, inputs, reference order and records), and `score` on the stored answers of two models gives tables
equal to the scores of record.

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
(`stage2_v2.score`). We validated the judge on controls with known verdicts and against blinded human ratings, where
it outperforms a direct-question baseline (Cohen's κ = 0.65 against 0.29). One judge call per output video:

```bash
python pipeline/judge/judge_v2.py \
    --plan calls.json \
    --records pipeline/configs/rule_records_v2/<batch>.json \
    --frozen pipeline/configs/rule_records_v2/FROZEN.json \
    --out <result dir> \
    --template stage1_template_v6 --grid-side 896 --share-gib 36.36 --stop-gib 1
```

## Reproduce the paper's numbers

Every number comes from the stored judge answers and human ratings; no GPU is needed.

**Model scores** (every table of model results): Stage 2 and the table code run again on the stored answers; every item and table must be identical.

```bash
python pipeline/judge/reproduce_scores.py
```

**Paper tables** (results by task and law, human check by task, second reading, ablations, tasks, Law against doing nothing): fills `reproduced_tables/*.tex`, identical to the paper's tables.

```bash
python -X utf8 tools/paper_tables/make_results_tables.py
```

**Human check** (reference label, validation gate, baseline comparison): identical to `artifacts/judge_v2/analysis/human_check_d273/final.json`.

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

**Closed model, scores on the subset**: rewrites `gemini_s2/native.json`, `480p.json` and `open_models_only.json` (the open models on the same items), all identical.

```bash
python -X utf8 pipeline/judge/report_gemini.py --round gemini_s2 --arm native \
    --known-failed-items TVE-Commutativity-27
python -X utf8 pipeline/judge/report_gemini.py --round gemini_s2 --arm 480p \
    --known-failed-items TVE-Commutativity-27
python -X utf8 pipeline/judge/report_gemini.py --open-only \
    --known-failed-items TVE-Commutativity-27
```

**Closed model, paired comparison and its two tables**: rewrites `gemini_s2/paper_numbers.json` (identical) and fills `reproduced_tables/supp_closed_*.tex`.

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

**Static edits** (SSIM of TVE and TAE outputs against their source; needs the model outputs): rewrites `a6_ssim.json`.

```bash
python -X utf8 pipeline/judge/a6_ssim.py
```

**Prompt enhancers and model size**: rewrites `d328/readout.json` (identical) and fills `reproduced_tables/supp_d328_*.tex`.

```bash
python -X utf8 pipeline/judge/d328_analysis.py
python -X utf8 tools/paper_tables/make_d328_tables.py
```

The videos built to pass are drawn on the benchmark's source media, so they are not shipped:
`python -X utf8 pipeline/judge/known_pass.py` rebuilds them after `python get_videogear.py`.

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
include assets that were later replaced). `data/trial/batches/batch_099/` shows the records
of a trial batch made with the pipeline. The candidate search tool used during curation is not part of this release.

## Datasheet

- **Purpose.** Test whether video generation and editing models follow instructions that obey six algebraic laws in
  six task families.
- **Composition.** 1,080 items, 30 in each task–law cell; 360 items have two paths, so 1,440 model calls for a model
  that covers every task. 1,374 media files: 540 source videos and 834 reference images. No asset is used twice.
- **Collection.** Two curators built 30 batches: each asset was chosen from a board of candidates, each prompt and
  expected success was written by a curator, reviewed by both curators and confirmed by both against the hashes of the
  final prompt and media. The curation pipeline validated the whole set.
- **Licences.** Each media file keeps its provider licence (`license`, `license_url`, `creator` in `assets.jsonl`).
  The media are not redistributed.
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

## Licences

| Part | Licence |
|---|---|
| Code | [Apache License 2.0](LICENSE) |
| Our data: prompts, rule records, labels, human ratings, judge answers, scores | [CC BY 4.0](LICENSE-DATA.md) |
| Provider media | not in this repository; each file keeps its provider licence (`assets.jsonl`) |
| Model outputs (`sample/` previews) | **machine generated** by the evaluated models, each under its model's terms ([NOTICE.md](NOTICE.md)) |

[NOTICE.md](NOTICE.md) lists the third-party terms: the evaluated models, the judge, the prompt enhancers of the
supplementary runs, and the media providers.

## Responsible use and removal requests

- All videos produced by the evaluated models are **machine generated**; label them as such wherever you show them.
- The benchmark is for evaluation; do not use its prompts, media or outputs to train models.
- Provider media keep their own licences and terms. People who appear in stock media may not be shown in a bad light
  or in an offensive way (Pexels licence).
- To have something removed (a media link, a preview, an output), or to report a problem, please
  [open an issue](https://github.com/gaash-lab/VideoGEAR/issues). We remove items on request.

## Citation

The BibTeX entry will be added here when the paper is public.

## Acknowledgements

We thank the authors of the evaluated models for releasing their code and weights, the Qwen team for the judge model,
and the creators who share their work on Pexels, Pixabay, Wikimedia Commons and Openverse.
