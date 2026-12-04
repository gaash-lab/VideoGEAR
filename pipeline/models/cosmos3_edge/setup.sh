#!/usr/bin/env bash
set -euo pipefail

ROOT=${1:?usage: setup_cosmos3_edge.sh MODEL_ARTIFACT_ROOT}
PROJECT=${VF_BENCH_ROOT:?set VF_BENCH_ROOT}
CODE="$ROOT/code/cosmos-framework"; MODEL="$ROOT/model/nvidia--Cosmos3-Edge"; LOG="$ROOT/logs/setup"
[[ "$ROOT" = /* && "$PROJECT" = /* ]] || { echo "Roots must be absolute." >&2; exit 2; }
[[ ${COSMOS3_EDGE_EXECUTION_APPROVED:-NO} == YES ]] || { echo "HOLD: curator_A approval is required." >&2; exit 2; }
[[ "$ROOT" != / && "$ROOT" != "$HOME" && "$ROOT" != "$PROJECT" && "$ROOT" == */videogear-models/cosmos3-edge ]] || { echo "Unsafe artifact root." >&2; exit 2; }
# A rerun reuses the clone, the environment, and the downloads instead of failing on them.
mkdir -p "$ROOT"/{code,model,cache/pip,cache/huggingface,logs/setup,logs/slurm,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
# The pinned snapshot is 9.18 GB in 54 files (Hugging Face tree API, 2026-09-25); 40 GiB
# leaves room for the environment and outputs next to the judge in the 100 GB HPC quota.
(( avail_kb >= 41943040 )) || { echo "Need at least 40 GiB free." >&2; exit 2; }
[[ -d "$CODE/.git" ]] || git clone https://github.com/NVIDIA/cosmos-framework.git "$CODE"
git -C "$CODE" checkout --detach 9f008aeaaa1ee7dcb623a0319799c4aba72e8058
test "$(git -C "$CODE" rev-parse HEAD)" = 9f008aeaaa1ee7dcb623a0319799c4aba72e8058
# CUDA 12.8 inference group: the HPC driver ran CUDA 12.8 builds before, while CUDA 13.0
# needs a driver not yet confirmed there. Same model code and torch 2.10; the official
# README and FAQ list cu128 as supported and the inference-only group as sufficient.
uv sync --project "$CODE" --all-extras --group=cu128 --python 3.13 2>"$LOG/uv_sync.stderr.log"
ENV="$CODE/.venv"; export HF_HOME="$ROOT/cache/huggingface"
"$ENV/bin/python" - "$MODEL" <<'PY' | tee "$LOG/model_download.log"
import sys
from huggingface_hub import snapshot_download
print(snapshot_download(repo_id="nvidia/Cosmos3-Edge", revision="a9d944e2c6a1bf9f48b92ad16348e70c5f1836ba", local_dir=sys.argv[1]))
PY
"$ENV/bin/python" - "$ROOT" "$PROJECT" <<'PY'
import hashlib, json, pathlib, sys
root, project = map(pathlib.Path, sys.argv[1:])
m = json.loads((project / "pipeline/models/cosmos3_edge/weights.json").read_text())
base = root / "model/nvidia--Cosmos3-Edge"
for name, expected in m["lfs_objects"].items():
    path = base / name
    assert path.stat().st_size == expected["bytes"], path
    with path.open("rb") as stream: assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], path
PY
# The framework does not use the checkpoint's own vae/ folder: at start it asks the Hugging
# Face cache for Wan2.2_VAE.pth of Wan-AI/Wan2.2-TI2V-5B at this revision. A call runs
# offline, so the file must be in the cache that the adapter names (model/hf-home). Without
# it the first call failed after 29 s (Modal, 2026-10-07).
HF_HOME="$ROOT/model/hf-home" "$ENV/bin/python" - "$PROJECT" <<'PY' | tee "$LOG/vae_download.log"
import hashlib, json, pathlib, sys
from huggingface_hub import hf_hub_download
revision = "921dbaf3f1674a56f47e83fb80a34bac8a8f203e"
path = pathlib.Path(hf_hub_download("Wan-AI/Wan2.2-TI2V-5B", "Wan2.2_VAE.pth", revision=revision))
m = json.loads((pathlib.Path(sys.argv[1]) / "pipeline/models/wan2_2_ti2v_5b/weights.json").read_text())
assert m["revision"] == revision
expected = next(v for k, v in m["lfs_objects"].items() if k == "Wan2.2_VAE.pth")
assert path.stat().st_size == expected["bytes"], path
with path.open("rb") as stream: assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], path
print("Wan2.2_VAE.pth verified:", path)
PY
uv pip freeze --python "$ENV/bin/python" | sort > "$LOG/environment.lock.txt"
find "$MODEL" -type f -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
