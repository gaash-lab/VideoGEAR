#!/usr/bin/env bash
set -euo pipefail
ROOT=${1:?usage: setup.sh MODEL_ARTIFACT_ROOT}
PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT}
[[ ${SANA_VIDEO_EXECUTION_APPROVED:-NO} == YES ]] || { echo 'D223 approval required'; exit 2; }
[[ "$ROOT" = /* && "$PROJECT" = /* && "$ROOT" == "$(realpath -m -- "$ROOT")" && "$ROOT" == */videogear-models/sana-video-2b ]] || { echo 'Unsafe root'; exit 2; }
ENV="$ROOT/env"; CODE="$ROOT/code/diffusers"; LOG="$ROOT/logs/setup"
mkdir -p "$ROOT"/{code,model,cache/pip,cache/huggingface,logs/setup,outputs,results,manifests,failures}
(( $(df -Pk "$ROOT" | awk 'NR==2 {print $4}') >= 62914560 )) || { echo 'Need 60 GiB free'; exit 2; }
export PIP_CACHE_DIR="$ROOT/cache/pip" HF_HOME="$ROOT/cache/huggingface"
[[ -x "$ENV/bin/python" ]] || "${PYTHON:-python3.11}" -m venv "$ENV"
if [[ ! -d "$CODE/.git" ]]; then
  git init "$CODE"
  git -C "$CODE" remote add origin https://github.com/huggingface/diffusers.git
  git -C "$CODE" fetch --depth=1 origin 9380e58821092ad05e618fa8a259030136ba43c0
fi
git -C "$CODE" checkout --detach 9380e58821092ad05e618fa8a259030136ba43c0
test "$(git -C "$CODE" rev-parse HEAD)" = 9380e58821092ad05e618fa8a259030136ba43c0
test -z "$(git -C "$CODE" status --porcelain)"
"$ENV/bin/pip" install --index-url https://download.pytorch.org/whl/cu128 'torch==2.9.1' 'torchvision==0.24.1'
"$ENV/bin/pip" install "$CODE" 'transformers==4.57.3' 'accelerate==1.10.1' 'huggingface_hub==0.36.0' \
  'numpy==2.2.6' 'safetensors==0.8.0' 'imageio==2.37.0' 'imageio-ffmpeg==0.6.0' 'sentencepiece==0.2.1' 'ftfy==6.3.1' 'protobuf==6.32.1'
"$ENV/bin/pip" check | tee "$LOG/pip_check.txt"
"$ENV/bin/pip" freeze --all | sort > "$LOG/environment.lock.txt"
"$ENV/bin/python" - "$ROOT" "$PROJECT" <<'PY'
import hashlib, json, pathlib, sys, torch, diffusers, transformers, accelerate
from diffusers import SanaVideoPipeline
from huggingface_hub import snapshot_download
root, project = map(pathlib.Path, sys.argv[1:])
assert torch.__version__ == '2.9.1+cu128' and diffusers.__version__ == '0.36.0'
assert transformers.__version__ == '4.57.3' and accelerate.__version__ == '1.10.1'
manifest = json.loads((project / 'pipeline/models/sana_video_2b/weights.json').read_text())
snapshot_download(manifest['model_id'], revision=manifest['revision'], local_dir=str(root/'model'), allow_patterns=list(manifest['files']))
for name, expected in manifest['files'].items():
    path = root / 'model' / name
    assert path.stat().st_size == expected['bytes'], path
    with path.open('rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').hexdigest() == expected['sha256'], path
print('Pinned files, imports and package versions verified')
PY
df -h "$ROOT" | tee "$LOG/storage_after.txt"
