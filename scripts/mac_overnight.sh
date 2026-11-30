#!/usr/bin/env bash
# Overnight, unattended: training, then the full benchmark.
#
#   nohup caffeinate -i bash scripts/mac_overnight.sh > /dev/null 2>&1 &
#
# The benchmark reads the gold set (gold_review_edited.xlsx + gold_corrections.xlsx)
# when it starts, after training, so corrections saved in between are included.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONUNBUFFERED=1
mkdir -p logs

bash scripts/mac_train.sh

# If the new training gave no clean checkpoint, fall back to checkpoint 100 of the
# first run, checked free of NaN on 2 Nov.
if ! uv run python scripts/check_adapter.py adapters/qwen3-1.7b-reprochem; then
  echo "=== $(date) · nouvel entraînement inutilisable : retour au checkpoint 100 du run 1" | tee -a logs/train.log
  cp adapters/run1-nan-after-it100/0000100_adapters.safetensors \
     adapters/qwen3-1.7b-reprochem/adapters.safetensors
fi

bash scripts/mac_bench.sh
echo "=== $(date) · nuit terminée" | tee -a logs/bench.log
