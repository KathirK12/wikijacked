#!/bin/bash
# Waits for OPENROUTER_API_KEY in .env, then runs a 3-item smoke test per model and the full B5 runs (cap $20).
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
until grep -q '^OPENROUTER_API_KEY=..' .env 2>/dev/null; do sleep 120; done
export LLM_MODELS="anthropic/claude-sonnet-5.5,openai/gpt-6.3-astra,google/gemini-4-neon,qwen/qwen4-max,meta-llama/llama-4-maverick,deepseek/deepseek-v4.1-flash-1017"
LLM_LIMIT=3 .venv/bin/python scripts/llm_judge.py || exit 1
.venv/bin/python scripts/llm_judge.py
CUTOFF=2025-07-01 .venv/bin/python scripts/bench_eval.py > /dev/null
echo "$(date) llm runs finished"
