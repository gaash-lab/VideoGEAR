#!/usr/bin/env bash
set -euo pipefail

ROOT=${1:?usage: setup_phantom_wan_1_3b.sh MODEL_ARTIFACT_ROOT}
PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT}
CODE="$ROOT/code/Phantom"
ENV="$ROOT/env"
BASE="$ROOT/model/Wan-AI--Wan2.1-T2V-1.3B"
MODEL="$ROOT/model/bytedance-research--Phantom"
LOG="$ROOT/logs/setup"
# A rerun reuses the clone, the environment, and the downloads instead of failing on them.
mkdir -p "$ROOT"/{code,model,logs/setup,logs/slurm,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
(( avail_kb >= 52428800 )) || { echo "Need at least 50 GiB free." >&2; exit 2; }

[[ -d "$CODE/.git" ]] || git clone https://github.com/Phantom-video/Phantom.git "$CODE"
git -C "$CODE" checkout --detach 1dcb57501ea44a6562922bcf5469e09cf73f329d
test "$(git -C "$CODE" rev-parse HEAD)" = 1dcb57501ea44a6562922bcf5469e09cf73f329d
git -C "$CODE" rev-parse HEAD | tee "$LOG/code_commit.txt"
[[ -x "$ENV/bin/python" ]] || python3.11 -m venv "$ENV"
export PIP_CACHE_DIR="$ROOT/cache/pip" HF_HOME="$ROOT/cache/huggingface"
sha256sum "$CODE/requirements.txt" > "$LOG/requirements.sha256"
# The same stack that loads Wan2.1-VACE-1.3B (wan2_1_vace_1_3b/setup.sh): this code is a fork
# of the Wan2.1 code, and its requirements.txt gives lower bounds only (torch >= 2.4.0). A
# clean install on 2026-10-07 took diffusers 0.41.0, which needs torch.accelerator (D176).
# torch goes in first: flash-attn builds against it, and its setup.py imports psutil.
export TMPDIR=${TMPDIR:-$ROOT/tmp}; mkdir -p "$TMPDIR"
"$ENV/bin/pip" install --upgrade pip wheel setuptools packaging ninja psutil
"$ENV/bin/pip" install "torch==2.5.1" "torchvision==0.20.1" --index-url https://download.pytorch.org/whl/cu124 2>"$LOG/pip_torch.stderr.log"
"$ENV/bin/pip" install --no-build-isolation -r "$CODE/requirements.txt" "huggingface_hub[cli]" "diffusers==0.40.0" "transformers==5.17.0" 2>"$LOG/pip_requirements.stderr.log"
FA_VERSION=$("$ENV/bin/pip" show flash-attn | awk '/^Version/{print $2}')
bash "$PROJECT/pipeline/shared/build_flash_attn.sh" "$ENV" "$FA_VERSION" | tee "$LOG/flash_attn.log"
"$ENV/bin/python" -c "import torch; assert torch.__version__.startswith('2.5.1'), torch.__version__; print(torch.__version__)" | tee "$LOG/torch_version.txt"
"$ENV/bin/pip" freeze --all | sort > "$LOG/environment.lock.txt"
"$ENV/bin/pip" check | tee "$LOG/pip_check.txt" || true
# File names as plain arguments: with `--include a b c` the CLI takes `a` as the pattern and
# the rest as file names, then ignores the pattern, so the first file (the text encoder) was
# never downloaded (Modal, 2026-10-07).
"$ENV/bin/hf" download Wan-AI/Wan2.1-T2V-1.3B \
  --revision 37ec512624d61f7aa208f7ea8140a131f93afc9a \
  models_t5_umt5-xxl-enc-bf16.pth Wan2.1_VAE.pth \
    google/umt5-xxl/tokenizer_config.json google/umt5-xxl/tokenizer.json \
    google/umt5-xxl/special_tokens_map.json google/umt5-xxl/spiece.model LICENSE.txt \
  --local-dir "$BASE" | tee "$LOG/base_download.log"
"$ENV/bin/hf" download bytedance-research/Phantom --revision 926cb19b8273d3841edcf905ca4ddb57f8e43207 \
  Phantom-Wan-1.3B.pth --local-dir "$MODEL" | tee "$LOG/model_download.log"
"$ENV/bin/python" - "$ROOT" "$PROJECT" <<'PY'
import hashlib, json, pathlib, sys
root, project = map(pathlib.Path, sys.argv[1:])
manifest = json.loads((project / "pipeline/models/phantom_wan_1_3b/weights.json").read_text())
assert manifest["phantom_revision"] == "926cb19b8273d3841edcf905ca4ddb57f8e43207"
assert manifest["wan_revision"] == "37ec512624d61f7aa208f7ea8140a131f93afc9a"
assert manifest["code_commit"] == "1dcb57501ea44a6562922bcf5469e09cf73f329d"
for item in manifest["files"]:
    path = root / item["path"]
    assert path.stat().st_size == item["bytes"], path
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"], path
PY
find "$ROOT/model" -type f -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
