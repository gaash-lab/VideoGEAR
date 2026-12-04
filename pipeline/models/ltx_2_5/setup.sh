#!/usr/bin/env bash
set -euo pipefail

ROOT=${1:?usage: setup_ltx_2_5.sh MODEL_ARTIFACT_ROOT}; PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT}
python3 "$PROJECT/pipeline/models/ltx_2_5/build_plan.py" execution-gate
[[ "$ROOT" = /* && "$PROJECT" = /* ]] || { echo "Roots must be absolute." >&2; exit 2; }
[[ ${LTX_2_5_EXECUTION_APPROVED:-NO} == YES ]] || { echo "HOLD: curator_A approval is required." >&2; exit 2; }
[[ ${LTX_2_5_GATED_ACCESS_VERIFIED:-NO} == YES ]] || { echo "HOLD: gated access is not verified." >&2; exit 2; }
[[ "$ROOT" == "$(realpath -m -- "$ROOT")" ]] || { echo "Artifact root must be canonical." >&2; exit 2; }
[[ "$ROOT" != / && "$ROOT" != "$HOME" && "$ROOT" != "$PROJECT" && "$ROOT" == */videogear-models/ltx-2.5 ]] || { echo "Unsafe artifact root." >&2; exit 2; }
python3 "$PROJECT/pipeline/models/ltx_2_5/build_plan.py" verify-weights
CODE="$ROOT/code/diffusers"; MODEL="$ROOT/model/Lightricks--LTX-2.5-Diffusers"; LOG="$ROOT/logs/setup"
# model/ and logs/ may exist already: on Modal they are links to the Volume (modal_runner.py)
[[ ! -e "$CODE" && ! -e "$MODEL" && ! -e "$ROOT/venv" ]] || { echo "Refuse reused setup paths." >&2; exit 2; }
mkdir -p "$ROOT"/{code,model,cache/pip,cache/huggingface,logs/setup,logs/slurm,outputs,results,manifests,failures}
exec > >(tee -a "$LOG/setup.stdout.log") 2> >(tee -a "$LOG/setup.stderr.log" >&2)
trap 'code=$?; printf "%s\\n" "$code" > "$LOG/exit_code.txt"' EXIT
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}'); (( avail_kb >= 209715200 )) || { echo "Need at least 200 GiB free." >&2; exit 2; }
git clone https://github.com/huggingface/diffusers.git "$CODE"
git -C "$CODE" checkout --detach 09e4f5e4950c4eb156c8b9e5486176c431d53be5
python3.12 -m venv "$ROOT/venv"
if [[ "${LTX_2_5_CUDA12_HOST:-NO}" == YES ]]; then
  # The secondary host's 565 driver cannot load the default CUDA 13 wheel.
  "$ROOT/venv/bin/pip" install --cache-dir "$ROOT/cache/pip" --index-url https://download.pytorch.org/whl/cu126 torch==2.14.0
fi
"$ROOT/venv/bin/pip" install --cache-dir "$ROOT/cache/pip" "$CODE" -r "$PROJECT/pipeline/models/ltx_2_5/requirements.txt"
"$ROOT/venv/bin/python" -c 'import diffusers; assert diffusers.__version__ == "0.41.0.dev0"'
export HF_HOME="$ROOT/cache/huggingface"
"$ROOT/venv/bin/python" - "$MODEL" "$PROJECT/pipeline/models/ltx_2_5/weights.json" <<'PY' | tee "$LOG/model_download.log"
import json, pathlib, sys
from huggingface_hub import snapshot_download
m=json.loads(pathlib.Path(sys.argv[2]).read_text())
files=[*m["required_large_files"], *m["required_metadata"]]
print(snapshot_download(repo_id="Lightricks/LTX-2.5-Diffusers", revision="426936f8b22dc28e4def61e515478b0b7e4a53cc", local_dir=sys.argv[1], allow_patterns=files))
PY
"$ROOT/venv/bin/python" "$PROJECT/pipeline/models/ltx_2_5/build_plan.py" verify-weights --base "$MODEL"
"$ROOT/venv/bin/pip" freeze | sort > "$LOG/environment.lock.txt"
find "$MODEL" -type f -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
