# Third-party notices

VideoGEAR's code is under the Apache License 2.0 (`LICENSE`) and its data under CC BY 4.0 (`LICENSE-DATA.md`).
This file lists the third-party material the repository refers to or contains, with the terms each comes under. The
licences below were read from each project's official repository and model card on 2026-12-04.

## Machine-generated content

Every video produced by an evaluated model (the previews in `sample/`, and any output set released with the
benchmark) is **machine generated**. Show it only with that statement. The LTX-2.x Community License (Attachment A,
item 5) asks for this for LTX-2.5 outputs, and we apply it to every model.

## Evaluated models

The repository holds no model weights and no third-party model code; `pipeline/models/<model>/` holds our adapters,
which call each model's official code and checkpoint. Outputs of these models in `sample/` are not under our
licences.

| Model | Code licence | Weights licence |
|---|---|---|
| Bernini-R-1.3B | Apache-2.0 (`bytedance/Bernini`, `ByteDance-Seed/VeOmni`) | Apache-2.0 (`ByteDance/Bernini-R-1.3B-Diffusers`) |
| Cosmos3-Edge | OpenMDW-1.1 (`NVIDIA/cosmos-framework`) | OpenMDW-1.1 (`nvidia/Cosmos3-Edge`); the licence places no restriction on outputs |
| JoyAI-Video-Edit | Apache-2.0 (`jd-opensource/JoyAI-Video-Edit`) | Apache-2.0 (`jdopensource/JoyAI-Video-Edit-Diffusers`); component `XiaomiMiMo/MiMo-VL-7B-RL-2508`: MIT |
| Lance-3B | Apache-2.0 (`bytedance/Lance`) | Apache-2.0 (`bytedance-research/Lance`) |
| LoomVideo | no licence stated (`Multimedia-Semantic-Analytics-Lab/LoomVideo`) | no licence stated (`MSALab/LoomVideo`); its previews are removed on the authors' request |
| LTX-2.5 | Apache-2.0 (`Lightricks/LTX-2`, `huggingface/diffusers`) | LTX-2.x Community License Agreement (`Lightricks/LTX-2/LICENSE-2_x`); outputs stated as machine generated |
| Phantom-Wan-1.3B | Apache-2.0 (`Phantom-video/Phantom`) | Apache-2.0 (`bytedance-research/Phantom`; base `Wan-AI/Wan2.1-T2V-1.3B`, Apache-2.0) |
| SANA-Streaming | Apache-2.0 (`NVlabs/Sana`) | Apache-2.0 (`Efficient-Large-Model/SANA-Streaming_bidirectional`) |
| SANA-Video2B | Apache-2.0 (`huggingface/diffusers`) | Apache-2.0 (`Efficient-Large-Model/SANA-Video_2B_480p_diffusers`) |
| Wan2.1-VACE-1.3B | Apache-2.0 (`Wan-Video/Wan2.1`, `ali-vilab/VACE`) | Apache-2.0 (`Wan-AI/Wan2.1-VACE-1.3B`) |
| Wan2.1-VACE-14B, Phantom-Wan-14B (model-size runs) | as their 1.3B versions | Apache-2.0 (`Wan-AI/Wan2.1-VACE-14B`; `bytedance-research/Phantom`, base `Wan-AI/Wan2.1-T2V-14B`) |
| Gemini Omni 1.2 Flash (closed, API) | - | Gemini API Additional Terms of Service; no Gemini videos are in this repository |

## Judge

`Qwen/Qwen3.8-27B-FP8`: Apache-2.0. The judge answers in `judge_results/` and `artifacts/judge_v2/results/` are
part of our data (CC BY 4.0).

## Text written by prompt enhancers (supplementary runs)

The prompt-enhancer runs (`pipeline/configs/ablation_d328/`) contain prompts rewritten by each model's official
enhancer:

| Files | Written by | Terms |
|---|---|---|
| `enhanced_ltx.json`, `ltx_enh_on.jsonl` | `google/gemma-4-E2B-it` | Apache-2.0 |
| `enhanced_vace.json`, `vace_enh_on.jsonl` | `Qwen/Qwen2.5-3B-Instruct` | Qwen RESEARCH LICENSE AGREEMENT: "Qwen is licensed under the Qwen RESEARCH LICENSE AGREEMENT, Copyright (c) Alibaba Cloud. All Rights Reserved." The model is licensed for non-commercial purposes only; if you use these texts to create, train, fine-tune or improve an AI model that is distributed or made available, the licence asks you to display "Built with Qwen" or "Improved using Qwen" |
| `enhanced_cosmos.json`, `enhanced_cosmos_ext.json`, `cosmos_enh_on.jsonl`, `cosmos_ext_on.jsonl` | the Cosmos3-Edge reasoner (`nvidia/Cosmos3-Edge`) | OpenMDW-1.1 |

## Media providers

The media are in the Hugging Face dataset `GAASH-Lab/VideoGEAR`; `get_videogear.py` can also download each file from its
provider (Pexels and Pixabay files are requested through their official APIs with your own key). Each file keeps its provider licence, listed per file in
`data/intake/assets.jsonl` (`provider`, `creator`, `license`, `license_url`):

| Provider | Files | Licence |
|---|---|---|
| Pexels | 1,270 | Pexels License (https://www.pexels.com/license/) and Terms of Service |
| Wikimedia Commons | 91 | per file: CC BY 2.0 (32), CC BY 2.5 (2), CC BY 2.5 AU (1), CC BY 3.0 (18), CC BY 3.0 US (2), CC BY 4.0 (11), CC0 1.0 (22), public domain (3) |
| Pixabay | 11 | Pixabay Content License (https://pixabay.com/service/license-summary/) and Terms of Service |
| Openverse: Museums Victoria, Flickr | 2 | CC BY 4.0 (Museums Victoria), CC BY 2.0 (Flickr) |

The Creative Commons licences ask for credit, a link to the licence and a note of changes: the `creator`,
`license_url` and `recipe` fields of each record give them. Photos and videos provided by Pexels
(https://www.pexels.com) and Pixabay (https://pixabay.com).

`assets/teaser.png` (the overview figure) shows small frames of the inputs of five benchmark items (SRVG-Idempotence-05,
MRVG-Inverse-03, TVE-Commutativity-05, RVE-NonCommutativity-05, TAE-LWW-03; the T2V card has no media); all of them are Pexels files, listed in
`assets.jsonl` with their creators.
