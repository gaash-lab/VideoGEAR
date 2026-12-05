<div align="center">

# VideoGEAR

### Do Video Generation and Editing Models Obey the Algebra of Their Instructions?

**Video Generation and Editing Algebraic Rules**: a benchmark of law-structured instruction following

[![Code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightgrey.svg)](LICENSE-DATA.md)
[![Dataset on Hugging Face](https://img.shields.io/badge/dataset-Hugging%20Face-FFD21E.svg)](https://huggingface.co/datasets/GAASH-Lab/VideoGEAR)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](#installation)
[![Dataset version](https://img.shields.io/badge/version-v2026--10--28-6A1B9A.svg)](REPRODUCE.md#datasheet)

<img src="assets/teaser.png" alt="VideoGEAR: six task families, six algebraic laws, one example item for each" width="100%">

</div>

VideoGEAR tests whether video generation and editing models follow instructions that obey six algebraic laws
(Identity, Idempotence, Inverse, Commutativity, Non-commutativity, Last-write-wins) in six task families: Text-to-Video
Generation (T2V), Single- and Multi-Reference Video Generation (SRVG, MRVG), Text- and Reference-Guided Video Editing
(TVE, RVE) and Temporal Action Editing (TAE). It has **1,080 human-curated items** (30 per task–law cell); Commutativity
and Non-commutativity items have two paths that differ only in the order of the operations, so a model that covers
every task makes **1,440 calls**. A two-stage judge answers neutral questions about each video, and code applies the law.

## Contents

- [Get the data](#get-the-data)
- [Repository structure](#repository-structure)
- [Installation](#installation)
- [Evaluate your model](#evaluate-your-model)
- [Reproduce the paper's numbers](#reproduce-the-papers-numbers)
- [Licences](#licences)
- [Citation](#citation)

## Get the data

The items, prompts and rule records are in this repository. The media (540 source videos, 834 reference images) and
the outputs of the evaluated models are in the Hugging Face dataset
[`GAASH-Lab/VideoGEAR`](https://huggingface.co/datasets/GAASH-Lab/VideoGEAR), at the paths this repository expects.
Run from the repository root:

```bash
pip install -U huggingface_hub

# the benchmark media (2.5 GB), into data/batches/
hf download GAASH-Lab/VideoGEAR --repo-type dataset --local-dir . --include "data/*"
```

On Windows, turn on long paths first (once, in an administrator PowerShell, then open a new terminal): the
download's temporary file names make some paths longer than the default limit of 260 characters.

```powershell
New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
```

Check the media against their recorded SHA-256 (files that are present and exact need no download):

```bash
python get_videogear.py
```

`get_videogear.py` can also build every file from its provider (Pexels and Pixabay through their official APIs, with
your own free key): see [REPRODUCE.md](REPRODUCE.md#build-the-media-from-the-providers).

## Repository structure

```text
VideoGEAR/
├── data/intake/index.jsonl        # the 1,080 items: task, law, prompts, inputs
├── data/intake/assets.jsonl       # the 1,374 media files: provider, licence, SHA-256
├── get_videogear.py               # gets and verifies the media
├── evaluate_model.py              # judges and scores your model's outputs
├── check_videogear.py             # the offline benchmark checks
├── pipeline/
│   ├── judge/                     # the judge (Stage 1, vLLM runner, Stage 2) and analyses
│   ├── configs/rule_records_v2/   # the frozen rule record of every item
│   ├── models/<model>/            # one adapter per evaluated model, pinned setup
│   └── shared/run_call.py         # the generation runner
├── judge_results/<model>/         # scores and judge answers of the ten open models
├── artifacts/judge_v2/            # human ratings, other judge answers, analysis outputs
├── tools/paper_tables/            # the scripts that write the paper's tables
├── reproduced_tables/             # the tables, filled by those scripts
├── curation_pipeline/             # the curation tools and the rule catalogue
└── sample/index.html              # one batch: every model's output, the judge's verdict
```

## Installation

```bash
git clone https://github.com/gaash-lab/VideoGEAR.git
cd VideoGEAR
pip install numpy pillow scipy opencv-python openpyxl
```

Python 3.10 or later, with `ffmpeg` and `ffprobe` on `PATH`. The judge has its own pinned environment
([REPRODUCE.md](REPRODUCE.md#the-judge)).

## Evaluate your model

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

A task is scored only when all 180 of its items have every path; partial tasks are refused. Keep each call
independent (no output of one path feeds the other), use one seed for both paths of an item, and record your settings.

**2. Judge and score.**

```bash
# checks the folder and writes the judge plans
python evaluate_model.py plan --model my_model --outputs my_outputs

# runs the judge (GPU); run it again after any stop, finished calls are kept
python evaluate_model.py judge --model my_model

# writes eval/my_model/scores.json
python evaluate_model.py score --model my_model
```

`score` prints Overall, Success, Law and Operation with their 95% intervals; `eval/my_model/scores.json` holds the
tables by task, by law and by task × law. `judge` uses the settings of the judge of record (`Qwen/Qwen3.8-27B-FP8`,
vLLM, one GPU with at least 46.4 GiB free; setup in [REPRODUCE.md](REPRODUCE.md#the-judge)). Report the dataset
version `v2026-10-28` and the judge with every result.

## Reproduce the paper's numbers

Every number comes from the stored judge answers and human ratings; no GPU is needed.

```bash
# every model score from the stored answers; every item and table must be identical
python pipeline/judge/reproduce_scores.py

# the paper's tables, into reproduced_tables/
python -X utf8 tools/paper_tables/make_results_tables.py
```

[REPRODUCE.md](REPRODUCE.md) has the command for every other analysis (human check, failure analyses, ablations,
closed model, judge checks), the judge setup, how to run the evaluated generators, and the datasheet.

## Licences

| Part | Licence |
|---|---|
| Code | [Apache License 2.0](LICENSE) |
| Our data: prompts, rule records, labels, human ratings, judge answers, scores | [CC BY 4.0](LICENSE-DATA.md) |
| Media (Hugging Face dataset) | each file keeps its provider licence (`assets.jsonl`; [NOTICE.md](NOTICE.md)) |
| Model outputs (`sample/`) | **machine generated** by the evaluated models, each under its model's terms ([NOTICE.md](NOTICE.md)) |

The benchmark is for evaluation; do not use it to train models. To have something removed or to report a problem,
please [open an issue](https://github.com/gaash-lab/VideoGEAR/issues); we remove items on request.

## Citation

The BibTeX entry will be added here when the paper is public.
