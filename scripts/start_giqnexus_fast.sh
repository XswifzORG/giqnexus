#!/bin/bash
# GIQNEXUS fast mode (v2.4): Typhoon2-Llama3.2-3B-Instruct Q4_0 on http://127.0.0.1:8081/v1
# Use with GIQ_MODE=fast. Stops only an existing :8081 server. Uses ~2.5 GB RAM.
# Running it next to the 7B (:8080) needs ~8 GB total; check `free -m` first.
pkill -f 'llama-server.*--port 8081' 2>/dev/null; sleep 1
nohup /home/box/llama.cpp/build-native/bin/llama-server \
  -m /home/box/models/llama3.2-typhoon2-3b-instruct-q4_0.gguf \
  --host 127.0.0.1 --port 8081 -t 8 -c 4096 -fa on --jinja --alias typhoon2-3b \
  --cpu-strict 1 -C ff -lm none "$@" > /home/box/llama-server-fast.log 2>&1 &
for i in $(seq 1 120); do curl -sf http://127.0.0.1:8081/health >/dev/null && { echo "fast up after ${i}s"; break; }; sleep 1; done
