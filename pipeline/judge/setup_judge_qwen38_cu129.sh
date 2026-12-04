#!/usr/bin/env bash
# Judge runtime, CUDA 12.9 build (D246). gpu2 driver 575.51 supports CUDA <= 12.9, so the default
# PyPI vLLM 0.31.0 wheel (torch cu130) cannot run there. Same versions, cu129 builds; the weights
# from setup_judge_qwen38.sh are reused. No GPU work (import and link checks only).
set -euo pipefail
BASE=/tmp/videogear-user/judge-qwen38
LOG="$BASE/logs"
VLLM_WHL=https://github.com/vllm-project/vllm/releases/download/v0.31.0/vllm-0.31.0+cu129-cp38-abi3-manylinux_2_28_x86_64.whl
TORCH_IDX=https://download.pytorch.org/whl/cu129
export TMPDIR="$BASE/tmp" PIP_NO_CACHE_DIR=1 HF_HOME="$BASE/hf_home"
echo "start cu129 $(date -u +%FT%TZ) host $(hostname)"
[ -x "$BASE/venv129/bin/python" ] || "${PYTHON:-python3}" -m venv "$BASE/venv129"
PY="$BASE/venv129/bin/python"
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install torch==2.13.0 torchvision==0.28.0 torchaudio==2.11.0 --index-url "$TORCH_IDX"
"$PY" -m pip install "$VLLM_WHL" opencv-python-headless --extra-index-url "$TORCH_IDX"
"$PY" - <<'EOF'
import torch, vllm, transformers
print("torch", torch.__version__, "cuda", torch.version.cuda)
print("vllm", vllm.__version__, "transformers", transformers.__version__)
assert torch.version.cuda.startswith("12."), "torch is not a CUDA 12 build"
EOF
SO=$(ls "$BASE"/venv129/lib/python3.*/site-packages/vllm/_C*.so | head -1)
echo "vllm _C links: $(ldd "$SO" | grep -oE 'libcudart\.so\.[0-9]+' | sort -u | tr '\n' ' ')"
if ldd "$SO" | grep -q 'libcudart.so.13'; then echo "FAIL: vllm links CUDA 13"; exit 1; fi
"$PY" -m pip freeze > "$LOG/environment.lock.cu129.txt"
echo "done cu129 $(date -u +%FT%TZ)"
