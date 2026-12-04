#!/usr/bin/env bash
# SANA-Streaming, bidirectional short model: pinned code, the official installer inside an
# isolated environment, pinned weights (D188).
#   bash setup.sh <base>/videogear-models/sana-streaming
# Needs python3.11 on PATH, or PYTHON=<interpreter>. Safe to run again after a failure.
# On a host where the prebuilt flash-attn wheel cannot load (glibc below 2.32), set CUDA_HOME,
# FLASH_ATTN_ARCH, and a compiler of GCC 9 or later first (see build_flash_attn.sh).
set -euo pipefail

ROOT=${1:?usage: setup.sh MODEL_ARTIFACT_ROOT}
[[ "$ROOT" == */videogear-models/sana-streaming ]] || { echo "Unsafe artifact root." >&2; exit 2; }
CODE="$ROOT/code/Sana"
ENV="$ROOT/env"
MODEL="$ROOT/model"
LOG="$ROOT/logs/setup"
COMMIT=f9178744c096dcf2a2ea773da183e341bcbeb044
PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
mkdir -p "$ROOT"/{code,model/hf-home,logs/setup,outputs,results,manifests,failures}
df -h "$ROOT" | tee "$LOG/storage_before.txt"
# Build on the same disk as the environment (flash-attn moves its wheel with a rename).
export TMPDIR=${TMPDIR:-$ROOT/tmp}
mkdir -p "$TMPDIR"
avail_kb=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
(( avail_kb >= 41943040 )) || { echo "Need at least 40 GiB free." >&2; exit 2; }

[[ -d "$CODE/.git" ]] || git clone https://github.com/NVlabs/Sana.git "$CODE"
git -C "$CODE" checkout --detach "$COMMIT"
git -C "$CODE" rev-parse HEAD | tee "$LOG/code_commit.txt"
[[ -x "$ENV/bin/python" ]] || "${PYTHON:-python3.11}" -m venv "$ENV"
sha256sum "$CODE/pyproject.toml" "$CODE/environment_setup.sh" > "$LOG/requirements.sha256"

# The official installer is environment_setup.sh; with no argument it installs into the active
# environment, and pyproject.toml is its "single source of truth" (torch 2.9.1, triton 3.5.1,
# transformers 4.57.3). docs/sana_streaming.md also names a second set that the V2V checkpoints
# were validated with (torch 2.10.0, triton 3.6.0, transformers 4.57.1, a Diffusers commit) and
# then says to use the pins of pyproject.toml; this setup follows the installer.
export VIRTUAL_ENV="$ENV" PATH="$ENV/bin:$PATH"
# Its first two steps, repeated here so that flash-attn can go in before the installer runs:
# the installer's own flash-attn step fetches a prebuilt wheel (not loadable below glibc 2.32)
# or compiles every kernel for four GPU generations.
pip install -U pip wheel
pip install "setuptools<80" ninja psutil packaging
pip install --upgrade --index-url https://download.pytorch.org/whl/cu128 \
  torch==2.9.1 torchvision==0.24.1 torchaudio==2.9.1
bash "$PROJECT/pipeline/shared/build_flash_attn.sh" "$ENV" 2.8.3 | tee "$LOG/flash_attn.log"
# SANA_SKIP_TE=1: Transformer Engine is for the fp8 and fp4 SANA-WM paths only (installer comment).
(cd "$CODE" && SANA_SKIP_TE=1 bash ./environment_setup.sh) 2>"$LOG/pip_requirements.stderr.log"
python -c "import torch; assert torch.__version__.startswith('2.9.1'), torch.__version__; print(torch.__version__)" | tee "$LOG/torch_version.txt"
python -c "import flash_attn, flash_attn_2_cuda; print('flash-attn', flash_attn.__version__)" | tee "$LOG/flash_attn_version.txt"
pip freeze --all | sort > "$LOG/environment.lock.txt"
pip check > "$LOG/pip_check.txt" 2>&1 || true
cat "$LOG/pip_check.txt"
(cd "$CODE" && PYTHONPATH="$CODE" python inference_video_scripts/v2v/inference_sana_streaming.py --help > "$LOG/entry_help.txt")
echo "entry script imports"

# Weights. The checkpoint goes to model/<repo>; the text encoder and the VAE are loaded by
# repository name, so their pinned revisions go into the Hugging Face cache model/hf-home, and
# refs/main names the pinned commit: a call runs offline and cannot take a newer revision.
HF_HOME="$MODEL/hf-home" python - "$MODEL" <<'PY' | tee "$LOG/model_download.log"
import pathlib, sys
from huggingface_hub import snapshot_download
base = sys.argv[1]
snapshot_download("Efficient-Large-Model/SANA-Streaming_bidirectional",
                  revision="62ca550e9bd8f63ee6cc32ed3c9a5489276179dd",
                  local_dir=f"{base}/Efficient-Large-Model--SANA-Streaming_bidirectional")
for repo, revision, options in (
    # the single-file copy of the same weights (5.2 GB) is not what from_pretrained loads
    ("Efficient-Large-Model/gemma-2-2b-it", "569d9809d0c8b6722d4d31b5a77a2ec7a400650a",
     {"ignore_patterns": ["gemma-2-2b-it.safetensors"]}),
    ("Lightricks/LTX-2", "dfcc2108383fe1aaa0584bdf55d368a4bdadd90c", {"allow_patterns": ["vae/*"]}),
):
    snapshot = pathlib.Path(snapshot_download(repo, revision=revision, **options))
    ref = snapshot.parents[1] / "refs" / "main"
    ref.parent.mkdir(exist_ok=True)
    ref.write_text(revision)
    print(repo, "->", snapshot)
PY
python - "$MODEL" "$PROJECT/pipeline/models/sana_streaming/weights.json" <<'PY'
import hashlib, json, pathlib, sys
base, manifest = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text())
for name, expected in manifest["lfs_objects"].items():
    found = [p for p in base.rglob(pathlib.Path(name).name) if p.as_posix().endswith("/" + name)]
    assert len(found) == 1, (name, found)
    assert found[0].stat().st_size == expected["bytes"], found[0]
    with found[0].open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], found[0]
print("weights match weights.json")
PY
# Transformers 4.57.3 queries Hub metadata even offline for repo-name tokenizers.
# Resolve the native relative name to the same pinned snapshot without changing code.
TEXT_SNAPSHOT="$MODEL/hf-home/hub/models--Efficient-Large-Model--gemma-2-2b-it/snapshots/569d9809d0c8b6722d4d31b5a77a2ec7a400650a"
mkdir -p "$CODE/Efficient-Large-Model"
TEXT_LINK="$CODE/Efficient-Large-Model/gemma-2-2b-it"
[[ -e "$TEXT_LINK" || -L "$TEXT_LINK" ]] || ln -s "$TEXT_SNAPSHOT" "$TEXT_LINK"
[[ "$(readlink -f "$TEXT_LINK")" == "$(readlink -f "$TEXT_SNAPSHOT")" ]] || { echo "Unexpected text encoder link." >&2; exit 2; }
# The same lookups and working directory as the entry script, offline.
(cd "$CODE" && HF_HOME="$MODEL/hf-home" HF_HUB_OFFLINE=1 python - <<'PY' | tee "$LOG/offline_lookup.txt"
from transformers import AutoTokenizer
from diffusers.models.autoencoders import AutoencoderKLLTX2Video
AutoTokenizer.from_pretrained("Efficient-Large-Model/gemma-2-2b-it")
AutoencoderKLLTX2Video.load_config("Lightricks/LTX-2", subfolder="vae")
print("text encoder and VAE resolve offline")
PY
)
find "$MODEL" -type f -not -path '*/.cache/*' -print0 | sort -z | xargs -0 sha256sum > "$LOG/model_files.sha256"
df -h "$ROOT" | tee "$LOG/storage_after.txt"
