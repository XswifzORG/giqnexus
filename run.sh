#!/bin/bash
# GIQNEXUS v2.4 — รันด้วย Ollama บนเครื่อง (qwen2.5:3b)
#   bash run.sh                      -> โหมดโต้ตอบ (พิมพ์ /quit เพื่อออก)
#   bash run.sh --ask "คำถาม"        -> ถามคำถามเดียวแล้วออก
#   bash run.sh --benchmark          -> วัดความเร็วเคอร์เนลจำลอง
# เปลี่ยนโมเดลได้ เช่น GIQ_LLM_MODEL=qwen2.5:7b bash run.sh
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

export GIQ_LLM_BASE_URL="${GIQ_LLM_BASE_URL:-http://localhost:11434/v1}"
export GIQ_LLM_MODEL="${GIQ_LLM_MODEL:-qwen2.5:3b}"

if [ "$#" -eq 0 ]; then
  exec python3 giqnexus_unified.py --interactive
fi
exec python3 giqnexus_unified.py "$@"
