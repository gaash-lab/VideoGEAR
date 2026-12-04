#!/usr/bin/env bash
# Judge runtime for D246: official Qwen/Qwen3.8-27B-FP8 with offline vLLM.
# Runs on gpu2 inside an allocation step (no GPU work): env and weights go to the
# node-local /tmp, so the home quota stays free for the generator runtimes.
# Usage: setup_judge_qwen38.sh <vllm_version>
# On gpu2 (driver 575.51, CUDA <= 12.9) the default PyPI vLLM wheel (torch cu130) cannot run.
# Use this script for the weights, then setup_judge_qwen38_cu129.sh for the runtime.
set -euo pipefail
VLLM_VERSION="${1:?vllm version}"
BASE=/tmp/videogear-user/judge-qwen38
LOG="$BASE/logs"
MODEL_ID=Qwen/Qwen3.8-27B-FP8
mkdir -p "$BASE/model" "$BASE/tmp" "$BASE/hf_home" "$LOG"
export TMPDIR="$BASE/tmp" PIP_NO_CACHE_DIR=1 HF_HOME="$BASE/hf_home" HF_XET_CHUNK_CACHE_SIZE_BYTES=0
echo "start $(date -u +%FT%TZ) host $(hostname) vllm $VLLM_VERSION"

if [ ! -x "$BASE/venv/bin/python" ]; then
  "${PYTHON:-python3}" -m venv "$BASE/venv"
fi
PY="$BASE/venv/bin/python"
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install "vllm==$VLLM_VERSION" opencv-python-headless
"$PY" - <<'EOF'
import torch, vllm, transformers
print("torch", torch.__version__, "cuda", torch.version.cuda)
print("vllm", vllm.__version__, "transformers", transformers.__version__)
EOF
"$PY" -m pip freeze > "$LOG/environment.lock.txt"

REV=017b9c7af6b5689d5dd426a76e0bc077eb5ca20a  # the revision of record
echo "revision $REV"
DEST="$BASE/model/Qwen--Qwen3.8-27B-FP8"
"$PY" -c "from huggingface_hub import snapshot_download; import sys; print(snapshot_download('$MODEL_ID', revision=sys.argv[1], local_dir=sys.argv[2]))" "$REV" "$DEST"
"$PY" - "$DEST" "$REV" "$LOG/weights_manifest.json" <<'EOF'
import hashlib, json, sys
from pathlib import Path
root, rev, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
files = {}
for p in sorted(root.rglob("*")):
    if p.is_file() and ".cache" not in p.parts:
        h = hashlib.sha256()
        with p.open("rb") as f:
            for block in iter(lambda: f.read(1 << 24), b""):
                h.update(block)
        files[str(p.relative_to(root))] = {"bytes": p.stat().st_size, "sha256": h.hexdigest()}
Path(out).write_text(json.dumps({"model": "Qwen/Qwen3.8-27B-FP8", "revision": rev, "root": str(root),
                                 "total_bytes": sum(v["bytes"] for v in files.values()), "files": files}, indent=1))
print("hashed", len(files), "files")
EOF
cp "$DEST/config.json" "$LOG/config.json"
for f in preprocessor_config.json video_preprocessor_config.json generation_config.json chat_template.jinja; do
  [ -f "$DEST/$f" ] && cp "$DEST/$f" "$LOG/$f"
done
echo "done $(date -u +%FT%TZ)"
