#!/bin/bash
exec /home/box/start_llama_server.sh /home/box/models/typhoon2-qwen2.5-7b-instruct.Q4_0-from-Q8.gguf \
  --override-kv tokenizer.ggml.eos_token_id=int:151645,tokenizer.ggml.bos_token_id=int:151643 "$@"
