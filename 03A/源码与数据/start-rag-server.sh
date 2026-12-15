#!/usr/bin/env bash
set -euo pipefail

lab_dir="$(cd "$(dirname "$0")" && pwd)"
server="${LLAMA_SERVER:-$lab_dir/../lab2/tools/llama-b12774/llama-server}"
model="${RAG_MODEL_PATH:-$lab_dir/../lab2/models/Qwen3.5-2B-Q4_K_M.gguf}"
alias="${RAG_MODEL:-qwen3.5-2b}"

if [[ ! -x "$server" ]]; then
  echo "找不到可执行的 llama-server：$server" >&2
  exit 1
fi
if [[ ! -f "$model" ]]; then
  echo "找不到 GGUF 模型：$model" >&2
  exit 1
fi

exec "$server" -m "$model" --alias "$alias" --host 127.0.0.1 --port "${RAG_PORT:-8080}" \
  -c 4096 --jinja --reasoning off
