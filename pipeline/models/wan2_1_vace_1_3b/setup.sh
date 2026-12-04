#!/usr/bin/env bash
# Wan2.1-VACE-1.3B: pinned code, isolated environment, pinned weights (D132, D135).
#   bash setup.sh MODEL_ARTIFACT_ROOT
# Needs python3.10 on PATH. On host2 that is the uv-managed interpreter:
#   export PATH=/data/host2/videogear/tools/python/cpython-3.10-linux-x86_64-gnu/bin:$PATH
set -euo pipefail

ROOT=${1:?usage: setup.sh MODEL_ARTIFACT_ROOT}
CODE="$ROOT/code/Wan2.1"
ENV="$ROOT/env"
MODEL="$ROOT/model/Wan-AI--Wan2.1-VACE-1.3B"
LOG="$ROOT/logs/setup"
COMMIT=9737cba9c1c3c4d04b33fcad41c111989865d315
REVISION=574e6a744642ce3bee319afc31496b88bde8aac4
mkdir -p "$ROOT"/{code,model,logs/setup,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
# Build on the same disk as the pip cache: flash-attn moves its wheel with a rename, which
# fails across disks ("Invalid cross-device link") when /tmp is on the system disk.
export TMPDIR=${TMPDIR:-$ROOT/tmp}
mkdir -p "$TMPDIR"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
(( avail_kb >= 41943040 )) || { echo "Need at least 40 GiB free." >&2; exit 2; }

# A rerun reuses the clone and the environment instead of failing on them.
[[ -d "$CODE/.git" ]] || git clone https://github.com/Wan-Video/Wan2.1.git "$CODE"
git -C "$CODE" checkout --detach "$COMMIT"
git -C "$CODE" rev-parse HEAD | tee "$LOG/code_commit.txt"
[[ -x "$ENV/bin/python" ]] || python3.10 -m venv "$ENV"
sha256sum "$CODE/requirements.txt" > "$LOG/requirements.sha256"
# The official attention path needs flash-attn, which builds against the installed torch, so
# torch goes in first and flash-attn is installed without build isolation.
# psutil: flash-attn's setup.py imports it, and without build isolation nothing installs it
# first. A host with a cached flash-attn wheel hides this; a clean one fails (Kaggle, 2026-10-06).
"$ENV/bin/pip" install --upgrade pip wheel setuptools packaging ninja psutil
"$ENV/bin/pip" install "torch==2.5.1" "torchvision==0.20.1" --index-url https://download.pytorch.org/whl/cu124
# decord: wan/utils/vace_processor.py imports it to read a source video, but the official
# requirements.txt does not list it. Without it every TVE, RVE, and TAE call fails (2026-10-07).
# diffusers and transformers are pinned to the environment of 2026-10-04 that loads the model:
# requirements.txt only gives lower bounds, and diffusers 0.41.0 (installed by a clean setup on
# 2026-10-07) needs torch.accelerator, which torch 2.5.1 does not have.
"$ENV/bin/pip" install --no-build-isolation -r "$CODE/requirements.txt" "huggingface_hub[cli]" \
  "decord==0.6.0" "diffusers==0.40.0" "transformers==5.17.0" 2>"$LOG/pip_requirements.stderr.log"
# The prebuilt flash-attn wheel needs glibc 2.32; build it here when it cannot load (D150).
# Wan2.1 calls flash-attn directly, so it has no PyTorch-attention fallback.
PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
FA_VERSION=$("$ENV/bin/pip" show flash-attn | awk '/^Version/{print $2}')
bash "$PROJECT/pipeline/shared/build_flash_attn.sh" "$ENV" "$FA_VERSION" | tee "$LOG/flash_attn.log"
"$ENV/bin/pip" freeze --all | sort > "$LOG/environment.lock.txt"
# decord 0.6.0 has a wheel tag that a new pip rejects ("not supported on this platform"),
# although it loads and reads video (tested 2026-10-07). Any other finding stops the setup.
if ! "$ENV/bin/pip" check > "$LOG/pip_check.txt"; then
  cat "$LOG/pip_check.txt"
  [[ -z "$(grep -v 'decord 0.6.0 is not supported on this platform' "$LOG/pip_check.txt")" ]]
fi
"$ENV/bin/python" - "$MODEL" "$REVISION" <<'PY' | tee "$LOG/model_download.log"
import sys
from huggingface_hub import snapshot_download
print(snapshot_download("Wan-AI/Wan2.1-VACE-1.3B", revision=sys.argv[2], local_dir=sys.argv[1]))
PY
find "$MODEL" -type f -not -path '*/.cache/*' -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
