#!/usr/bin/env bash
set -euo pipefail
ROOT=${1:?usage: setup.sh /home/user/videogear-models/loomvideo}
PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT to the staged source}
[[ "$ROOT" == /home/user/videogear-models/loomvideo ]] || exit 2
[[ "${LOOM_D237_USER_EXCEPTION:-}" == YES ]] || { echo 'D237 operator record required'; exit 2; }
[[ ! -e "$ROOT/env" && ! -e "$ROOT/code" ]] || { echo 'Refuse reused environment/code'; exit 2; }
mkdir -p "$ROOT"/{model,cache,logs/setup,outputs,manifests,failures,runs}
module load gcc/14.2.0
export LD_PRELOAD=/apps/gcc/14.2.0/lib64/libstdc++.so.6
export CUDA_HOME=/apps/cuda/12.8 PATH=/apps/cuda/12.8/bin:$PATH
export FLASH_ATTN_ARCH=9.0 WHEEL_CACHE=/home/user/videogear/cache/wheels
export HF_HOME="$ROOT/cache/huggingface" HF_HUB_DISABLE_XET=0 HF_HUB_DOWNLOAD_TIMEOUT=120
export MAX_JOBS=4 NVCC_THREADS=2 PIP_NO_CACHE_DIR=1
git clone https://github.com/Multimedia-Semantic-Analytics-Lab/LoomVideo.git "$ROOT/code"
git -C "$ROOT/code" checkout --detach 5d196bbe4ae04b9c3e5c3e2f4c63d605b5442a04
test "$(git -C "$ROOT/code" rev-parse HEAD)" = 5d196bbe4ae04b9c3e5c3e2f4c63d605b5442a04
python3.11 -m venv "$ROOT/env"
PY="$ROOT/env/bin/python"
"$PY" -m pip install pip==25.2 setuptools==69.5.1 wheel packaging ninja psutil
# Use the working H100 Torch/flash-attn pair within the authors' torch>=2.0 requirement.
"$PY" -m pip install torch==2.7.1 torchvision==0.22.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cu126
"$PY" -m pip install diffusers==0.37.1 transformers==4.57.3 accelerate==1.12.0 tokenizers==0.22.2 huggingface-hub==0.36.2 numpy==2.2.6 einops==0.8.1 sentencepiece==0.2.1 protobuf==7.35.0 ftfy omegaconf imageio imageio-ffmpeg decord pillow qwen-vl-utils==0.0.8
bash "$PROJECT/pipeline/shared/build_flash_attn.sh" "$ROOT/env" 2.8.3 9.0 | tee "$ROOT/logs/setup/flash_attn.log"
"$PY" -m pip check > "$ROOT/logs/setup/pip_check.txt" || test "$(cat "$ROOT/logs/setup/pip_check.txt")" = 'decord 0.6.0 is not supported on this platform'
"$PY" -m pip freeze --all | sort > "$ROOT/logs/setup/environment.lock.txt"
cd "$ROOT/code"
export PYTHONPATH="$ROOT/code"
"$PY" "$PROJECT/pipeline/models/loomvideo/check_runtime.py" "$PROJECT/artifacts/inputs/TVE/TVE-LWW-04/neon_sign/video.mp4" > "$ROOT/logs/setup/native_runtime_check.json"
"$PY" scripts/inference/generate.py --help > "$ROOT/logs/setup/native_help.txt"
"$PY" "$PROJECT/pipeline/models/loomvideo/download.py" --root "$ROOT"
mkdir -p checkpoints
ln -s "$ROOT/model/qwen" checkpoints/Qwen3-VL-8B-Instruct
ln -s "$ROOT/model/wan" checkpoints/Wan2.2-TI2V-5B-Diffusers
"$PY" -c 'from transformers import AutoProcessor,T5Tokenizer; from diffusers import UniPCMultistepScheduler; AutoProcessor.from_pretrained("checkpoints/Qwen3-VL-8B-Instruct",local_files_only=True); T5Tokenizer.from_pretrained("checkpoints/Wan2.2-TI2V-5B-Diffusers",subfolder="tokenizer",local_files_only=True); UniPCMultistepScheduler.from_pretrained("checkpoints/Wan2.2-TI2V-5B-Diffusers",subfolder="scheduler",local_files_only=True); print("offline lookup passed")'
date -u +%FT%TZ > "$ROOT/logs/setup/complete.txt"
