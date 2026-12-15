#!/bin/sh
set -eu
mode=${1:-gpu}
set -- -ngl 99
if [ "$mode" = cpu ]; then set -- -ngl 0 --no-mmproj-offload --device none; fi
echo $$ > evidence/model.pid
exec "${LLAMA_SERVER:-../../lab2/tools/llama-b12774/llama-server}" -m ../models/Qwen3-VL-2B-Instruct-Q4_K_M.gguf --mmproj ../models/mmproj-F16.gguf --host 127.0.0.1 --port 18085 --alias qwen3-vl-2b -c 4096 -np 1 "$@"
