#!/bin/bash
# Best GIQNEXUS backend (v2.4): Typhoon2-Qwen2.5-7B Instruct Q4_0
# + patched Qwen2.5-0.5B Q4_0 draft, n-max 8, p-min 0.45, pinned threads, -lm none, 8 threads, FA, ctx 4096.
# Serves http://127.0.0.1:8080/v1  (alias qwen2.5:7b)
# To run the previous Qwen-only config instead:
#   /home/box/start_llama_server.sh /home/box/models/Qwen2.5-7B-Instruct-Q4_0.gguf \
#     -md /home/box/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
#     --spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8
exec /home/box/start_typhoon_spec.sh "$@"
