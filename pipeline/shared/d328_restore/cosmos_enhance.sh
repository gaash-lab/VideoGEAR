#!/usr/bin/env bash
# D328 D1: Cosmos3-Edge enhanced texts with the checkpoint's own reasoner, the route of cosmos-framework 9f008ae
# docs/prompt_upsampling.md "Reasoner Templates": a vLLM OpenAI-compatible server of nvidia/Cosmos3-Edge (model card
# flags; vLLM 0.31.0 of the judge venv registers Cosmos3EdgeForConditionalGeneration), served as "cosmos3-reasoner",
# and `python -m cosmos_framework.inference.prompt_upsampling --mode text2video` with the reasoner_t2v templates;
# resolution 480, 16:9, 5s, 24 fps = the Cosmos3-Edge main-run settings (D328 plan section 2). Client temperature not
# set (its default: the server's sampling); server --seed 0 so the texts can be made again (recorded).
# Run as one step of highq 13997 (13954 until its NODE_FAIL 2026-11-19) (server and client in the same step):
#   srun --jobid=13997 --overlap --ntasks=1 --cpus-per-task=4 --mem=64G bash cosmos_enhance.sh <prompts.txt> <out dir> <gpu util>
set -u
IN=$1; OUT=$2; UTIL=${3:-0.45}
C=/home/user/videogear-models/cosmos3-edge/code/cosmos-framework
M=/tmp/videogear-user/cosmos3-edge/model/nvidia--Cosmos3-Edge
J=/tmp/videogear-user/judge-qwen38/venv129/bin
PORT=8328
mkdir -p "$OUT"
G=/apps/gcc/14.2.0  # same environment as the judge's vLLM steps (run_round.sh)
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 PATH="$J:$G/bin:$PATH" \
  CC="$G/bin/gcc" CXX="$G/bin/g++" LD_PRELOAD="$G/lib64/libstdc++.so.6"
# torchcodec in venv129 is a CUDA 13 build and fails to load on gpu2 (run of 2026-11-18 14:01 UTC); the judge's stub
# package blocks it as in judge_v2.py (vLLM guards every torchcodec import with ImportError)
export PYTHONPATH="/home/user/videogear/tmp/ablation_d328/source/pipeline/judge/stubs"
"$J/vllm" serve "$M" --served-model-name cosmos3-reasoner --host 127.0.0.1 --port $PORT --seed 0 \
  --max-model-len 131072 --allowed-local-media-path / \
  --mm-processor-kwargs '{"do_resize": true, "min_pixels": 4096, "max_pixels": 16777216}' \
  --media-io-kwargs '{"video": {"num_frames": 256}}' --gpu-memory-utilization "$UTIL" > "$OUT/server.log" 2>&1 &
SRV=$!
for i in $(seq 1 120); do
  curl -sf http://127.0.0.1:$PORT/v1/models > "$OUT/models.json" && break
  kill -0 $SRV 2>/dev/null || { echo "server died"; tail -30 "$OUT/server.log"; exit 1; }
  sleep 10
done
cat "$OUT/models.json"; echo
cd "$C" && "$C/.venv/bin/python" -m cosmos_framework.inference.prompt_upsampling --input "$IN" --output "$OUT/json" \
  --mode text2video --endpoint-url http://127.0.0.1:$PORT/v1 --model cosmos3-reasoner --api-token EMPTY \
  --prompt-template cosmos_framework/inference/prompting_templates/reasoner/reasoner_t2v_prompt.txt \
  --json-template cosmos_framework/inference/prompting_templates/reasoner/reasoner_t2v_json_schema.json \
  --resolution 480 --aspect-ratio "16,9" --duration "5s" --fps 24 > "$OUT/client.log" 2>&1
rc=$?
kill $SRV; wait $SRV 2>/dev/null
echo "client rc=$rc; outputs $(ls "$OUT/json" 2>/dev/null | wc -l)"
exit $rc
