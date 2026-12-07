#!/bin/bash
# Typhoon2-Qwen2.5-7B (Q4_0 requantized from Q8_0) + patched Qwen2.5-0.5B draft.
# v2.4: Q4_0 draft, draft only when confident (p-min 0.45), threads pinned, weights loaded into RAM (-lm none).
# EOS/BOS override: Typhoon's template is ChatML; <|im_end|> keeps the Qwen draft compatible.
exec /home/box/start_llama_server.sh /home/box/models/typhoon2-qwen2.5-7b-instruct.Q4_0-from-Q8.gguf \
  --override-kv tokenizer.ggml.eos_token_id=int:151645,tokenizer.ggml.bos_token_id=int:151643 \
  -md /home/box/models/qwen2.5-0.5b-instruct-q4_0.typhoon-vocab.gguf \
  --spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8 \
  --spec-draft-p-min 0.45 --cpu-strict 1 -C ff -lm none "$@"
