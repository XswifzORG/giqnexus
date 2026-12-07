#!/bin/bash
# GIQNEXUS v2.4 — ติดตั้งบน Arch Linux (ASUS Vivobook, Ryzen 5 7520U, RAM 8 GB)
# ใช้ Ollama (CPU) + โมเดล qwen2.5:3b (~1.9 GB)
set -euo pipefail

MODEL="qwen2.5:3b"
OLLAMA_URL="http://localhost:11434"
cd "$(dirname "$(readlink -f "$0")")"

if [ "$(id -u)" -eq 0 ]; then
  echo "กรุณารันด้วยผู้ใช้ปกติ (ไม่ใช่ root): bash setup_arch.sh"
  exit 1
fi

if ! command -v pacman >/dev/null 2>&1; then
  echo "สคริปต์นี้สำหรับ Arch Linux เท่านั้น (ไม่พบคำสั่ง pacman)"
  exit 1
fi

echo "==> [1/4] ติดตั้ง python, python-numpy, python-openai และ ollama"
sudo pacman -S --needed --noconfirm python python-numpy python-openai ollama

echo "==> [2/4] เปิดบริการ Ollama (เปิดเองทุกครั้งที่บูต)"
sudo systemctl enable --now ollama

echo "==> [3/4] รอให้ Ollama พร้อมที่ ${OLLAMA_URL}"
ok=0
for i in $(seq 1 60); do
  if curl -sf "${OLLAMA_URL}/" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  echo "Ollama ไม่ตอบสนองภายใน 60 วินาที ลองดูสถานะด้วย: systemctl status ollama"
  exit 1
fi
echo "    Ollama พร้อมแล้ว"

echo "==> [4/4] ดาวน์โหลดโมเดล ${MODEL} (ประมาณ 1.9 GB อาจใช้เวลาสักพัก)"
ollama pull "$MODEL"

echo
echo "=============================================="
echo " ติดตั้ง GIQNEXUS เสร็จแล้ว!"
echo "=============================================="
echo " ถามคำถามเดียว:"
echo '   bash run.sh --ask "ทำไมท้องฟ้าถึงเป็นสีฟ้า"'
echo
echo " คุยแบบโต้ตอบ (พิมพ์ /quit เพื่อออก):"
echo "   bash run.sh"
echo
echo " โมเดลที่ใช้: ${MODEL} ผ่าน Ollama (${OLLAMA_URL})"
echo "=============================================="
