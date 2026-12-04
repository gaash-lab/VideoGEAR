#!/usr/bin/env bash
set -euo pipefail

ROOT=${1:?usage: setup_bernini_r_1_3b.sh MODEL_ARTIFACT_ROOT}
CODE="$ROOT/code/Bernini"
ENV="$ROOT/env"
MODEL="$ROOT/model/ByteDance--Bernini-R-1.3B-Diffusers"
LOG="$ROOT/logs/setup"
mkdir -p "$ROOT"/{code,model,logs/setup,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
# Build on the same disk as the pip cache: flash-attn moves its wheel with a rename, which
# fails across disks ("Invalid cross-device link") when /tmp is on the system disk.
export TMPDIR=${TMPDIR:-$ROOT/tmp}
mkdir -p "$TMPDIR"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
(( avail_kb >= 62914560 )) || { echo "Need at least 60 GiB free." >&2; exit 2; }

# A rerun reuses the clone and the environment instead of failing on them.
[[ -d "$CODE/.git" ]] || git clone https://github.com/bytedance/Bernini.git "$CODE"
git -C "$CODE" checkout --detach e6c2cf11843470b08491745947abcba9c3c6b079
git -C "$CODE" rev-parse HEAD | tee "$LOG/code_commit.txt"
[[ -x "$ENV/bin/python" ]] || python3.11 -m venv "$ENV"
sha256sum "$CODE/requirements.txt" > "$LOG/requirements.sha256"
# flash-attn builds against the installed torch, so torch goes in first and flash-attn is
# built without build isolation. The pins are the ones in the official requirements file.
# VeOmni needs packaging<26, so the build tools must not upgrade it past that.
# psutil: flash-attn's setup.py imports it, and without build isolation nothing installs it
# first. A host with a cached flash-attn wheel hides this; a clean one fails (Kaggle, 2026-10-06).
"$ENV/bin/pip" install --upgrade pip wheel setuptools ninja psutil "packaging>=23,<26"
"$ENV/bin/pip" install "torch==2.7.1+cu126" --extra-index-url https://download.pytorch.org/whl/cu126
"$ENV/bin/pip" install --no-build-isolation -r "$CODE/requirements.txt" 2>"$LOG/pip_requirements.stderr.log"
"$ENV/bin/pip" install --no-deps "git+https://github.com/ByteDance-Seed/VeOmni.git@f90b3dc6fbb0ce693745223cc7a94064123dbf4d"
# The prebuilt flash-attn wheel needs glibc 2.32; build it here when it cannot load (D150).
PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
bash "$PROJECT/pipeline/shared/build_flash_attn.sh" "$ENV" 2.8.3 | tee "$LOG/flash_attn.log"
# Other requirements can pull packaging past VeOmni's limit; restore it before the check.
"$ENV/bin/pip" install "packaging>=23,<26"
# bernini.pipeline imports torchvision, but requirements.txt does not list it; the official
# pyproject.toml pins torchvision==0.22.1 from the cu126 index (checked 2026-10-02).
"$ENV/bin/pip" install "torchvision==0.22.1+cu126" --extra-index-url https://download.pytorch.org/whl/cu126
"$ENV/bin/pip" freeze --all | sort > "$LOG/environment.lock.txt"
# Allowed pip-check lines, each checked 2026-10-02:
# - decord 0.6.0's manylinux2010 wheel is reported "not supported", yet it imports and runs.
# - VeOmni v0.1.11 goes in with --no-deps as the official install says; its training-only
#   packages stay absent (datasets would need fsspec<=2024.6.1), and the import below proves
#   inference does not need them.
# Any other dependency problem stops the setup.
"$ENV/bin/pip" check > "$LOG/pip_check.txt" 2>&1 || true
cat "$LOG/pip_check.txt"
if grep -v -x "decord 0.6.0 is not supported on this platform" "$LOG/pip_check.txt" \
     | grep -v -x -E "veomni 0\.1\.11 requires (blobfile|datasets|matplotlib|tiktoken|timm|torchdata|wandb), which is not installed\." \
     | grep -v -x "No broken requirements found." | grep -q .; then
  echo "pip check found a real dependency problem" >&2; exit 3
fi
(cd "$CODE" && "$ENV/bin/python" -c "import bernini.pipeline; print('bernini.pipeline imports')")
"$ENV/bin/python" -c "import decord; print('decord', decord.__version__, 'loads')"
"$ENV/bin/hf" download ByteDance/Bernini-R-1.3B-Diffusers \
  --revision ff4c5d4d2d31365c2ffeb30e9753065ee18f58ce --local-dir "$MODEL" | tee "$LOG/model_download.log"
find "$MODEL" -type f -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
