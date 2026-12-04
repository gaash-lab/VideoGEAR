#!/usr/bin/env bash
# Set up JoyAI-Video-Edit (Diffusers release, checkpoint 0811, bf16) under one artifact root:
# environment with the pinned Diffusers branch, and hash-checked weights (51 GB).
#   VF_BENCH_ROOT=<project> bash setup.sh <base>/videogear-models/joyai-video-edit
set -euo pipefail

ROOT=${1:?usage: setup.sh MODEL_ARTIFACT_ROOT}
PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT}
ENV="$ROOT/env"; MODEL="$ROOT/model"; LOG="$ROOT/logs/setup"
DIFFUSERS_COMMIT=c81e7fde3e9396eed9973078381b5a9c1ec6af70
[[ "$ROOT" = /* && "$PROJECT" = /* ]] || { echo "Roots must be absolute." >&2; exit 2; }
[[ "$ROOT" == */videogear-models/joyai-video-edit ]] || { echo "Unsafe artifact root." >&2; exit 2; }
mkdir -p "$ROOT"/{model,cache/pip,cache/huggingface,logs/setup,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
(( avail_kb >= 68157440 )) || { echo "Need at least 65 GiB free (weights are 51 GB)." >&2; exit 2; }

# torch, torchvision, and accelerate: the pins of deploy/requirements.txt in the official
# JoyAI-Video-Edit repository. Diffusers: the branch that the model card names, at a fixed
# commit, because JoyVideoEditPipeline is not in a released Diffusers version.
# transformers: the model card installs the newest release with that branch. The server's
# pin (4.57.x) cannot be used: the branch needs huggingface-hub >= 1.26 and transformers
# 4.57 needs < 1.0 (setup failure of 2026-10-07). 5.17.0 is the version in our Wan setup.
[[ -x "$ENV/bin/python" ]] || "${PYTHON:-python3.11}" -m venv "$ENV"
export PIP_CACHE_DIR="$ROOT/cache/pip" HF_HOME="$ROOT/cache/huggingface"
"$ENV/bin/pip" install --upgrade pip
"$ENV/bin/pip" install --extra-index-url https://download.pytorch.org/whl/cu128 \
  "torch==2.9.1+cu128" "torchvision==0.24.1+cu128" "transformers==5.17.0" "accelerate==1.10.1" \
  "numpy==2.2.6" "setuptools==79.0.1" "filelock==4.0.12" "tokenizers==0.23.2" \
  safetensors "imageio==2.38.0" "imageio-ffmpeg==0.6.0" huggingface_hub \
  "git+https://github.com/feice-huang/diffusers.git@$DIFFUSERS_COMMIT" \
  2>"$LOG/pip_requirements.stderr.log"
echo "$DIFFUSERS_COMMIT" | tee "$LOG/code_commit.txt"
"$ENV/bin/python" -c "import torch, diffusers; from diffusers import JoyVideoEditPipeline; assert torch.__version__.startswith('2.9.1'), torch.__version__; print(torch.__version__, diffusers.__version__)" | tee "$LOG/torch_version.txt"
"$ENV/bin/pip" freeze --all | sort > "$LOG/environment.lock.txt"
"$ENV/bin/pip" check | tee "$LOG/pip_check.txt" || true

"$ENV/bin/python" - "$MODEL" <<'PY' | tee "$LOG/model_download.log"
import sys
from huggingface_hub import snapshot_download
base = sys.argv[1]
snapshot_download("jdopensource/JoyAI-Video-Edit-Diffusers", revision="2f43eeb974d103aee13133c0999bb9c57dcfef79",
                  local_dir=f"{base}/jdopensource--JoyAI-Video-Edit-Diffusers")
snapshot_download("XiaomiMiMo/MiMo-VL-7B-RL-2508", revision="4bfb270765825d2fa059011deb4c96fdd579be6f",
                  local_dir=f"{base}/XiaomiMiMo--MiMo-VL-7B-RL-2508",
                  ignore_patterns=["*.gif", "*.png", "*.jpeg"])
print("downloads complete")
PY
"$ENV/bin/python" - "$MODEL" "$PROJECT/pipeline/models/joyai_video_edit/weights.json" <<'PY'
import hashlib, json, pathlib, sys
base, manifest = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text())
for name, expected in manifest["lfs_objects"].items():
    path = base / name
    assert path.stat().st_size == expected["bytes"], path
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    assert digest.hexdigest() == expected["sha256"], path
print("weights verified")
PY
find "$MODEL" -type f -not -path "*/.cache/*" -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
