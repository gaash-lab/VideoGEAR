#!/usr/bin/env bash
set -euo pipefail

ROOT=${1:?usage: setup_lance_3b.sh MODEL_ARTIFACT_ROOT}
PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT}
CODE="$ROOT/code/Lance"; ENV="$ROOT/env"; MODEL="$ROOT/model/bytedance-research--Lance"; LOG="$ROOT/logs/setup"
[[ "$ROOT" = /* && "$PROJECT" = /* ]] || { echo "Roots must be absolute." >&2; exit 2; }
# model/ and logs/ may exist already: on Modal they are links to the Volume (modal_runner.py)
[[ ! -e "$CODE" && ! -e "$ENV" && ! -e "$MODEL" ]] || { echo "Refuse reused Lance setup paths." >&2; exit 2; }
mkdir -p "$ROOT"/{code,model,cache/pip,cache/huggingface,logs/setup,logs/slurm,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
(( avail_kb >= 52428800 )) || { echo "Need at least 50 GiB free." >&2; exit 2; }

git clone https://github.com/bytedance/Lance.git "$CODE"
git -C "$CODE" checkout --detach 4baeee086648996f6ab12e673cbe461b0b149997
test "$(git -C "$CODE" rev-parse HEAD)" = 4baeee086648996f6ab12e673cbe461b0b149997
git -C "$CODE" rev-parse HEAD | tee "$LOG/code_commit.txt"
python3 "$PROJECT/pipeline/models/lance_3b/seed_patch.py" "$CODE" | tee "$LOG/seed_patch.json"
python3.11 -m venv "$ENV"
export PIP_CACHE_DIR="$ROOT/cache/pip" HF_HOME="$ROOT/cache/huggingface"
export PATH="$ENV/bin:$PATH"
"$ENV/bin/pip" install --upgrade pip==24.0 wheel setuptools packaging ninja psutil
sha256sum "$CODE/requirements.txt" > "$LOG/requirements.sha256"
"$ENV/bin/pip" install torch==2.8.0 torchvision==0.23.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu126 2>"$LOG/pip_torch.stderr.log"
"$ENV/bin/pip" install -r "$CODE/requirements.txt" 2>"$LOG/pip_requirements.stderr.log"
"$ENV/bin/pip" install flash-attn==2.8.3 --no-build-isolation 2>"$LOG/pip_flash_attn.stderr.log"
bash "$PROJECT/pipeline/shared/build_flash_attn.sh" "$ENV" 2.8.3 | tee "$LOG/flash_attn.log"
"$ENV/bin/pip" freeze --all | sort > "$LOG/environment.lock.txt"
"$ENV/bin/pip" check | tee "$LOG/pip_check.txt"
"$ENV/bin/python" - "$MODEL" <<'PY' | tee "$LOG/model_download.log"
import sys
from huggingface_hub import snapshot_download
print(snapshot_download(
    repo_id="bytedance-research/Lance",
    revision="7395315758865e6f56ab87ad06a88c7ac172f056",
    local_dir=sys.argv[1],
    local_dir_use_symlinks=False,
    allow_patterns=["Lance_3B_Video/*", "Qwen2.5-VL-ViT/*", "Wan2.2_VAE.pth", "README.md"],
))
PY
mkdir "$CODE/downloads"
ln -s "$MODEL/Lance_3B_Video" "$CODE/downloads/Lance_3B_Video"
ln -s "$MODEL/Qwen2.5-VL-ViT" "$CODE/downloads/Qwen2.5-VL-ViT"
ln -s "$MODEL/Wan2.2_VAE.pth" "$CODE/downloads/Wan2.2_VAE.pth"
"$ENV/bin/python" - "$ROOT" "$PROJECT" <<'PY'
import hashlib, json, pathlib, sys
root, project = map(pathlib.Path, sys.argv[1:])
m = json.loads((project / "pipeline/models/lance_3b/weights.json").read_text())
assert m["revision"] == "7395315758865e6f56ab87ad06a88c7ac172f056"
assert m["code_commit"] == "4baeee086648996f6ab12e673cbe461b0b149997"
base = root / "model/bytedance-research--Lance"
for name, expected in m["lfs_objects"].items():
    path = base / name
    assert path.stat().st_size == expected["bytes"], path
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], path
PY
find "$MODEL" -type f -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
