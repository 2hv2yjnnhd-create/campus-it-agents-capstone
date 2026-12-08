#!/usr/bin/env bash
# Step 2: re-run the evaluation with a REAL model (the numbers we present).
# Before running: copy .env.example to .env and put your own key in it
#   (OPENAI_API_KEY=..., or LLM_PROVIDER=anthropic + ANTHROPIC_API_KEY=...).
# Usage (from the repo root, venv active):  bash scripts/run_real_eval.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo "No .env file. Run: cp .env.example .env  and add your API key, then try again." >&2
  exit 1
fi
set -a; source .env; set +a
if [ "${LLM_PROVIDER:-openai}" = "mock" ]; then
  echo "LLM_PROVIDER is 'mock' in .env. Set it to openai or anthropic for real numbers." >&2
  exit 1
fi

echo "== Rebuilding the vector store with ${EMBEDDINGS_PROVIDER:-openai} embeddings"
python -m app.rag --rebuild

echo "== Running 25 scenarios with LLM_PROVIDER=${LLM_PROVIDER:-openai}"
python -m eval.run_eval | tee eval/results/real_model_run.txt

echo
echo "Done. Share these with the team:"
echo "  eval/results/report.md        (metrics table for the slides/design doc)"
echo "  eval/results/results.csv      (per-scenario results)"
echo "  eval/results/real_model_run.txt"
