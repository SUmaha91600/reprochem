#!/usr/bin/env bash
# Trains the student (Qwen3-1.7B + LoRA) on data/sft with MLX. Apple Silicon Mac.
#
#   bash scripts/mac_train.sh            # 30 to 60 min depending on the Mac
#
# Everything goes to logs/train.log; the adapter to adapters/qwen3-1.7b-reprochem/.
set -euo pipefail
cd "$(dirname "$0")/.."
# Without this, Python buffers its output through tee and the log stays silent.
export PYTHONUNBUFFERED=1
mkdir -p logs adapters
exec > >(tee -a logs/train.log) 2>&1
echo "=== $(date) · entraînement du student ==="

[[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] || { echo "MLX demande un Mac Apple Silicon."; exit 1; }
command -v uv >/dev/null || { echo "uv introuvable : curl -LsSf https://astral.sh/uv/install.sh | sh"; exit 1; }

# 1. Dependencies: mlx-lm (training and local inference), openpyxl (gold set).
grep -q 'mlx-lm' pyproject.toml || uv add --optional train "mlx-lm; sys_platform == 'darwin'"
grep -q 'openpyxl' pyproject.toml || uv add openpyxl
uv sync --extra train

# 2. Base model. Up to 16 GB of unified memory: 4-bit (QLoRA) and batch 1. With a
#    152k-token vocabulary, the logits of a 2 x 3,072-token batch take about 4 GB in
#    float32 and a 16 GB Mac swaps (2 Nov: 30 s per batch, then it stalled).
MEM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
BASE="Qwen/Qwen3-1.7B"
if (( MEM_GB <= 16 )); then
  if [[ ! -d models/qwen3-1.7b-4bit ]]; then
    uv run python -m mlx_lm convert --hf-path "$BASE" -q --mlx-path models/qwen3-1.7b-4bit \
      || uv run mlx_lm.convert --hf-path "$BASE" -q --mlx-path models/qwen3-1.7b-4bit
  fi
  BASE="models/qwen3-1.7b-4bit"; BATCH=1
else
  BATCH=2
fi
echo "mémoire ${MEM_GB} Go · base ${BASE} · batch ${BATCH}"
echo "$BASE" > adapters/BASE_MODEL

# 3. LoRA, loss on the answer only (--mask-prompt), as in the SFT class.
#    510 examples, 2 epochs: 1,020 examples seen, i.e. 1,020 / BATCH iterations.
ITERS=$(( 1020 / BATCH ))
ARGS=(--model "$BASE" --train --data data/sft --iters "$ITERS" --batch-size "$BATCH"
      --num-layers 16 --learning-rate 1e-4 --max-seq-length 4608 --mask-prompt
      --grad-checkpoint --steps-per-eval 200 --val-batches 25 --save-every 100
      --adapter-path adapters/qwen3-1.7b-reprochem --seed 0)
# Max length 4,608: the longest example has 4,551 tokens. A truncated example loses
# its answer, its loss is 0/0 = NaN and every weight is poisoned (first run, 2 Nov:
# NaN first logged at iteration 110, logs/train.log).
uv run python -m mlx_lm lora "${ARGS[@]}" || echo "entraînement interrompu"

# 4. Keep the last checkpoint without NaN as adapters.safetensors.
uv run python scripts/check_adapter.py adapters/qwen3-1.7b-reprochem


echo "=== $(date) · terminé : adapters/qwen3-1.7b-reprochem ==="
