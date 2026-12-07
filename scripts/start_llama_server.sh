#!/bin/bash
# usage: start_llama_server.sh MODEL_GGUF [extra llama-server args...]
pkill -f '/home/box/llama.cpp/build-native/bin/llama-server' 2>/dev/null; sleep 1
M="$1"; shift
nohup /home/box/llama.cpp/build-native/bin/llama-server -m "$M" --host 127.0.0.1 --port 8080 -t 8 -c 4096 -fa on --jinja --alias qwen2.5:7b "$@" > /home/box/llama-server.log 2>&1 &
for i in $(seq 1 120); do curl -sf http://127.0.0.1:8080/health >/dev/null && { echo "up after ${i}s"; break; }; sleep 1; done
