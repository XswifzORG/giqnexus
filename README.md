## ติดตั้งบน Arch (แล็ปท็อป 8 GB)

ถ้ายังไม่มี `git` ให้ติดตั้งก่อนด้วย `sudo pacman -S git` แล้วพิมพ์ทีละบรรทัด:

```bash
git clone https://github.com/XswifzORG/giqnexus
cd giqnexus
bash setup_arch.sh
bash run.sh --ask "ทำไมท้องฟ้าถึงเป็นสีฟ้า"
```

`setup_arch.sh` จะติดตั้ง Python, NumPy และ Ollama แล้วดาวน์โหลดโมเดล `qwen2.5:3b` (ประมาณ 1.9 GB) ถ้า `setup_arch.sh` ถามรหัสผ่าน ให้ใส่รหัสผ่านของผู้ใช้ `pisut`
`bash run.sh` เฉยๆ (ไม่ใส่ `--ask`) จะเข้าโหมดโต้ตอบ พิมพ์ `/quit` เพื่อออก
ส่วนด้านล่างที่พูดถึง llama.cpp และโมเดล Typhoon2 7B เป็นการตั้งค่าสำหรับเครื่องที่แรมเยอะ ไม่ต้องทำบนแล็ปท็อป 8 GB

---

# GIQNEXUS UNIFIED

รันไทม์ซอฟต์แวร์ไฟล์เดียว (`giqnexus_unified.py`, เวอร์ชัน **2.4**) รวมเคอร์เนลจำลอง V400 กับชั้นตอบคำถามที่ใช้โมเดลภาษาจริงผ่าน API แบบ OpenAI Chat Completions

ถ้าไม่ได้ตั้ง `GIQ_LLM_BASE_URL` ระบบจะลอง **llama-server ที่ `http://127.0.0.1:8080/v1`** ก่อน ถ้าไม่เจอจะลอง Ollama ที่ `http://localhost:11434/v1` ถ้าเชื่อมต่อไม่ได้ทั้งคู่ ระบบจะใช้คำตอบจำลองและติดป้าย `answer_source=simulated_fallback`

ต้องใช้ Python 3 และ NumPy ส่วนฮาร์ดแวร์ analog / neuromorphic / quantum / ZK / seL4 ในระบบนี้เป็นการจำลองบนคอมพิวเตอร์ธรรมดา ไม่ใช่ชิปจริง ไม่ต้องใช้ API key และไม่ต้องสมัครบริการใด

## การตั้งค่าที่ดีที่สุด (v2.4)

โมเดลหลักคือ **Typhoon2-Qwen2.5-7B-Instruct** (จูนภาษาไทยโดย SCB 10X) ควอนไทซ์ **Q4_0** บน llama.cpp ที่คอมไพล์แบบ native (AVX-512 + AMX) ใช้ speculative decoding โดยมี Qwen2.5-0.5B เป็น draft (ไฟล์ที่ปะคำศัพท์ให้เข้ากับ Typhoon) 8 เธรด เปิด flash attention context 4096

### v2.4: สองโหมด และผลล่าสุด

| โหมด | วิธีเปิด | ตอบถูก (56 ข้อ) | ภาษาถูก | tok/s (eval) | เวลารวม |
|---|---|---|---|---|---|
| **ค่าเริ่มต้น** Typhoon2 7B Q4_0 + draft 0.5B Q4_0 | `/home/box/start_giqnexus_best.sh` (พอร์ต 8080) | **55/56** | **56/56** | **23.54** | **196.0 s** |
| **fast** Typhoon2-Llama3.2 3B Q4_0 | `/home/box/start_giqnexus_fast.sh` (พอร์ต 8081) + `GIQ_MODE=fast` | 42/56 | 55/56 | 23.32 | 207.8 s |

ชุดวัดความเร็ว decode (6 ข้อ, 128 โทเคน): v2.3 = 19.95 tok/s (วัดซ้ำได้ 18.51) → **v2.4 = 21.33 tok/s** โหมด fast = 23.72 tok/s

ใช้โหมด fast (แม่นน้อยกว่ามาก เหมาะกับงานที่ต้องการโทเคนแรกเร็ว):

```bash
/home/box/start_giqnexus_fast.sh          # ใช้ RAM ~2.5 GB; ถ้าเปิดคู่กับ 7B ต้องมี RAM ว่าง ~8 GB
GIQ_MODE=fast python3 giqnexus_unified.py --ask "ดาวเคราะห์ที่ใหญ่ที่สุดคืออะไร"
```

`GIQ_MODE=fast` จะลอง :8081 ก่อน ถ้าไม่มีจะใช้ 7B ที่ :8080 แล้วจึง Ollama

สิ่งที่เปลี่ยนใน v2.4 (ฝั่งเซิร์ฟเวอร์):
- draft เปลี่ยนเป็น Qwen2.5-0.5B **Q4_0** (ปะโทเคน 151665 เหมือนเดิม) เร็วกว่า Q4_K_M เพราะ CPU นี้เร่ง Q4_0 ได้
- `-lm none` โหลดน้ำหนักเข้าแรมทั้งหมด (ไม่ใช้ mmap) กันอาการดิสก์ทำงานหนักเมื่อ page cache ถูกล้าง

สิ่งที่ลองแล้วไม่ดีขึ้น: n-gram lookup (`ngram-simple` 14.01, draft+`ngram-mod` 12.67), `-td 4` (14.46) และไม่มี Typhoon2 ที่ใช้ tokenizer ของ Qwen ขนาดเล็กให้ใช้เป็น draft (Typhoon2 1B/3B ใช้ tokenizer ของ Llama)

### v2.3: เร่งความเร็วสร้างโทเคน (decode)

- แบนด์วิดท์หน่วยความจำที่วัดได้ ~89.6 GB/s (8 เธรด) ซึ่งเป็นตัวจำกัดความเร็ว โมเดล 7B Q4_0 อ่านน้ำหนัก ~4.1 GB ต่อโทเคน จึงมีเพดานทางทฤษฎี ~21.8 tok/s (ถ้าไม่ใช้ speculative decoding)
- draft จะเดาเฉพาะโทเคนที่มั่นใจ (`--spec-draft-p-min 0.45`) และปักเธรดไว้กับคอร์ (`--cpu-strict 1 -C ff`)
- ชุดวัดความเร็ว (ไทย 3 + อังกฤษ 3 ข้อ ข้อละ 128 โทเคน): **14.08 → 19.95 tok/s**
- สิ่งที่ลองแล้วไม่ดีขึ้น: ไม่ใช้ draft (16.98), p-min 0.3/0.6/0.75, n-max 16, `--poll 100` (ส่วน `--prio 2` ใช้ไม่ได้เพราะไม่มีสิทธิ์ root), Q3_K_S (9.72 เพราะไม่มีเส้นทางเร่ง AMX), IQ4_NL
- สคริปต์วัด: `python3 r3/probe.py <label>`  รายละเอียดอยู่ใน `tuning_log.md` (Round 3)

ชุดทดสอบใหม่ 56 ข้อ (เข้มกว่าชุด 13 ข้อเดิม) เทียบกับ v2.1 บนชุดเดียวกัน (รันละ 2 ครั้ง):

| | ก่อน (v2.1 / B0) | หลัง (R3, ค่าเริ่มต้น 2.2) |
|---|---|---|
| ตอบถูก | 52/56 และ 50/56 | **55/56 และ 55/56** |
| ตอบถูกภาษา | 52/56 และ 53/56 | **56/56 และ 56/56** |
| ความเร็วสร้างโทเคน | 14.1 และ 15.6 tok/s | 19.7 และ 20.1 tok/s |
| เวลารวมทั้งชุด | 285.5 s และ 259.7 s | 226.1 s และ 225.6 s |
| TTFT มัธยฐาน | 1733 และ 1817 ms | 1786 และ 1861 ms |

ข้อที่ยังพลาดหลัง R3 คือโจทย์ไก่–วัว (โปรแกรมสลับจำนวนขา) รายละเอียดทุกรอบอยู่ใน `tuning_log.md`

### 1) คอมไพล์ llama.cpp (ทำครั้งเดียว)

```bash
git clone https://github.com/ggml-org/llama.cpp /home/box/llama.cpp
cd /home/box/llama.cpp
cmake -B build-native -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGGML_NATIVE=ON -DGGML_AVX512=ON -DGGML_AMX_INT8=ON -DLLAMA_CURL=OFF
cmake --build build-native -j8 --target llama-server llama-bench llama-cli llama-quantize
```

### 2) โหลดและควอนไทซ์โมเดล (ไฟล์ GGUF จาก Hugging Face ไม่ต้องมีบัญชี)

```bash
cd /home/box/models
# โมเดลหลัก: Typhoon2 Q8_0 แล้วแปลงเป็น Q4_0 (Q4_0 จากแหล่งอื่นอาจไม่ตรงรูปแบบที่ AMX เร่งได้ดี)
curl -fL -o typhoon2-qwen2.5-7b-instruct.Q8_0.gguf \
  https://huggingface.co/mradermacher/typhoon2-qwen2.5-7b-instruct-GGUF/resolve/main/typhoon2-qwen2.5-7b-instruct.Q8_0.gguf
/home/box/llama.cpp/build-native/bin/llama-quantize --allow-requantize \
  typhoon2-qwen2.5-7b-instruct.Q8_0.gguf \
  typhoon2-qwen2.5-7b-instruct.Q4_0-from-Q8.gguf Q4_0 8

# draft: Qwen2.5-0.5B
curl -fL -O https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_0.gguf
# โหมด fast (ไม่บังคับ)
curl -fL -O https://huggingface.co/Float16-cloud/llama3.2-typhoon2-3b-instruct-gguf/resolve/main/llama3.2-typhoon2-3b-instruct-q4_0.gguf

# ปะคำศัพท์ของ draft: Typhoon ใช้โทเคน 151665 เป็น <|eot_id|> ในขณะที่ Qwen เป็น [PAD151665]
# llama.cpp จะปฏิเสธ speculative decoding ถ้าไม่ปะ (ดู gguf_patch_token.py)
python3 gguf_patch_token.py qwen2.5-0.5b-instruct-q4_0.gguf \
  qwen2.5-0.5b-instruct-q4_0.typhoon-vocab.gguf 151665 '<|eot_id|>'
```

ไฟล์ `gguf_patch_token.py` อยู่ที่ `scripts/gguf_patch_token.py` (และ `/home/box/models/gguf_patch_token.py`) (เขียนส่วนหัวใหม่ คัดลอกเทนเซอร์ตามเดิม)

### 3) เปิดเซิร์ฟเวอร์

```bash
/home/box/start_giqnexus_best.sh
# เท่ากับ /home/box/start_typhoon_spec.sh :
# llama-server -m typhoon2-qwen2.5-7b-instruct.Q4_0-from-Q8.gguf -lm none \
#   --host 127.0.0.1 --port 8080 -t 8 -c 4096 -fa on --jinja --alias qwen2.5:7b \
#   --override-kv tokenizer.ggml.eos_token_id=int:151645,tokenizer.ggml.bos_token_id=int:151643 \
#   -md qwen2.5-0.5b-instruct-q4_0.typhoon-vocab.gguf \
#   --spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8 \
#   --spec-draft-p-min 0.45 --cpu-strict 1 -C ff
# log: /home/box/llama-server.log   ใช้ RAM ประมาณ 5–6 GB
```

ต้องใส่ `--spec-type draft-simple` เสมอ ถ้าไม่ใส่ llama.cpp รุ่นนี้จะโหลด draft แต่ไม่ใช้
และต้องทับค่า EOS เป็น `<|im_end|>` (151645) เพราะเทมเพลตของ Typhoon เป็น ChatML

ถ้าต้องการโมเดล Qwen2.5-7B เดิมอีกครั้ง (ไม่จูนภาษาไทย):

```bash
/home/box/start_llama_server.sh /home/box/models/Qwen2.5-7B-Instruct-Q4_0.gguf \
  -md /home/box/models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
  --spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8
```

### 4) ใช้งาน

```bash
cd /workspace/giqnexus
python3 giqnexus_unified.py --ask "ทำไมใบไม้ถึงเป็นสีเขียว"
python3 giqnexus_unified.py --ask "ไก่กับวัวรวมกัน 20 ตัว มีขา 56 ขา มีไก่กี่ตัว"
python3 giqnexus_unified.py --interactive     # วอร์มแคช system prompt ให้ตอนเริ่ม
python3 giqnexus_unified.py --benchmark
```

ใช้จาก Python แบบพร้อมกันหลายคำถาม:

```python
import asyncio, giqnexus_unified as g
asi = g.GIQNexusASI()
print(asi.query("What is the capital of Japan?", stream=False)["answer"])
print(asyncio.run(asi.aquery("2+2*3 เท่ากับเท่าไร"))["answer"])
print([r["answer"] for r in asi.query_many(["Q1", "Q2"], max_workers=4)])
```

ชุดทดสอบ 56 ข้อ: `python3 eval_harness.py <label>` (ผลอยู่ใน `evals/`)

### ระบบที่เพิ่มเข้ามา (เปิดเป็นค่าเริ่มต้น)

- **System prompt คงที่**: ทำให้ใช้ `cache_prompt` ของ llama-server ได้ `GIQ_PROMPT_MODE=legacy` ใช้ prompt แบบเดิม
- **เครื่องมือ** (`GIQ_TOOLS=1`): นิพจน์เลขล้วน เช่น `17*23` คำนวณด้วยตัวประเมิน AST ที่ปลอดภัย โจทย์ปัญหาให้โมเดลเขียน Python แล้วรันใน sandbox (`python -I`, จำกัด import, CPU 3 วินาที, RAM 512 MB, ห้ามเขียนไฟล์) ถ้าโปรแกรมผิดหรือคำตอบผิดภาษาจะส่ง error กลับให้แก้ 1 ครั้ง
- **Thai pivot** (`GIQ_THAI_PIVOT=1`, ค่าเริ่มต้น): คำถามสนทนา/ข้อเท็จจริงภาษาไทยให้โมเดลตอบเป็นภาษาอังกฤษก่อน แล้วแปลเป็นภาษาไทย (แม่นขึ้น โดยเฉพาะวิทยาศาสตร์ แต่โทเคนแรกช้าลง) ปิดด้วย `GIQ_THAI_PIVOT=0` ถ้าต้องการความเร็ว
- **เส้นทางแปลภาษา**: ตรวจจับ "Translate into …" / "แปลเป็น…" แล้วใช้พรอมต์นักแปลโดยเฉพาะ (ไม่ผ่าน Thai pivot)
- **จัดรูปโค้ด**: ถ้าคำตอบโค้ดไม่มีรั้ว ` ```python ` จะใส่ให้ และตรวจไวยากรณ์ด้วย `compile()` ถ้าผิดจะให้โมเดลแก้หนึ่งครั้ง
- **Language guard** (`GIQ_LANG_GUARD=1`): ถ้าคำตอบภาษาไทยมีอักษรจีนหรือคำอังกฤษปนมาก จะสร้างคำตอบใหม่
- **แคช 2 ชั้น**: LRU แบบตรงตัว และแคชเชิงความหมาย (ไม่สนตัวพิมพ์ใหญ่-เล็ก เครื่องหมาย คำสุภาพ) ตัวเลขต้องตรงกันทุกตัว
- `GIQ_LLM_TEMPERATURE` ค่าเริ่มต้น 0.2 (โจทย์คณิตและโค้ดใช้ 0)
- ตัวเลือกเสริม: `GIQ_SMALL_MODEL` / `GIQ_SMALL_BASE_URL` (ปิดอยู่) และ `GIQ_MATH_VOTE=1` (โหมดโหวตโปรแกรมคณิต ยังไม่ได้วัดผล จึงปิดเป็นค่าเริ่มต้น)

## ทางเลือกสำรอง: Ollama (ช้ากว่า)

โมเดลเริ่มต้นคือ **`qwen2.5:7b`** (Qwen2.5-7B-Instruct, Q4_K_M ไฟล์ GGUF ประมาณ 4.7 GB) เป็นโมเดลที่ใหญ่ที่สุดที่เครื่องนี้ (CPU 8 คอร์, RAM 16 GB, ไม่มี GPU) รันได้โดยเหลือหน่วยความจำว่างพอ ถ้าไม่ตั้ง `GIQ_LLM_MODEL` ระบบจะเลือกโมเดลที่ใหญ่ที่สุดที่ Ollama มี ตามลำดับ `qwen2.5:7b` → `3b` → `1.5b` → `0.5b` ... และเลือก `qwen2.5:0.5b` (เร็วกว่ามาก แต่คุณภาพต่ำกว่า) ได้ด้วย `GIQ_LLM_MODEL=qwen2.5:0.5b`

ติดตั้ง Ollama แล้วดึงโมเดล:

```bash
ollama pull qwen2.5:7b
# ถ้า pull ไม่ได้ (เช่นเครือข่ายบล็อกรีจิสทรี) ให้โหลดไฟล์ GGUF เดี่ยวจาก Hugging Face แล้วนำเข้า:
#   curl -fL -o Qwen2.5-7B-Instruct-Q4_K_M.gguf \
#     https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf
#   ollama create qwen2.5:7b -f Modelfile      # Modelfile: FROM ./Qwen2.5-7B-Instruct-Q4_K_M.gguf + เทมเพลต ChatML
# (ollama create ไม่รับไฟล์ GGUF ที่แยกเป็นหลายส่วน ให้ใช้ไฟล์เดี่ยว)
```

จากนั้นชี้ไปที่ Ollama (ถ้า llama-server ไม่ได้รัน ระบบจะลอง Ollama ให้เองอยู่แล้ว):

```bash
export GIQ_LLM_BASE_URL=http://localhost:11434/v1
export GIQ_LLM_MODEL=qwen2.5:7b        # หรือ qwen2.5:0.5b ถ้าต้องการให้เร็ว
export GIQ_LLM_TIMEOUT=600             # วินาที (ค่าเริ่มต้น 600 เพราะโหลดโมเดล 7B ครั้งแรกบน CPU ใช้เวลานาน)
# GIQ_LLM_API_KEY ไม่จำเป็นสำหรับ Ollama แต่ตั้งได้ถ้าเซิร์ฟเวอร์ต้องการ
```

คำสั่งที่ใช้บ่อย:

```bash
cd /workspace/giqnexus
python3 giqnexus_unified.py --ask "สรุป GIQNEXUS ในหนึ่งประโยค"
python3 giqnexus_unified.py --interactive
python3 giqnexus_unified.py --benchmark
```

`--ask` และโหมดโต้ตอบจะสตรีมโทเคน (ปิดได้ด้วย `--no-stream`) แล้วรายงานเวลาถึงโทเคนแรก (`ttft_ms`) เวลาสร้างคำตอบของโมเดล (`llm_total_ms`) จำนวนโทเคนและความเร็ว (`tokens`, `tok/s`) และเวลาทั้งคำสั่ง `query()` (`query_latency_ms`) ความยาวคำตอบสูงสุดตั้งด้วย `--max-tokens` (ค่าเริ่มต้น 512) คำถามซ้ำใช้แคช LRU คำตอบจากโมเดลจริงจะถูกแคช ส่วนคำตอบสำรองเมื่อโมเดลไม่ติดจะไม่ถูกแคช เพื่อให้ลองใหม่ได้เมื่อเซิร์ฟเวอร์พร้อม

## รันด้วยคลาวด์หรือเซิร์ฟเวอร์ที่เข้ากันได้กับ OpenAI

ตั้งสามตัวแปรนี้แล้วรันคำสั่งเดิมพวก `--ask` / `--interactive` ไม่ต้องสมัครบริการจากสคริปต์นี้ ให้ใส่คีย์ที่คุณมีอยู่แล้วเอง

```bash
export GIQ_LLM_BASE_URL=https://api.openai.com/v1
export GIQ_LLM_API_KEY=sk-...          # อย่าแปะคีย์ลงในไฟล์โค้ด
export GIQ_LLM_MODEL=gpt-4o-mini
python3 giqnexus_unified.py --ask "Hello"
```

`GIQ_LLM_BASE_URL` ใช้ได้กับเซิร์ฟเวอร์ใดที่เปิด `/chat/completions` แบบ OpenAI รวมถึง llama.cpp server (`http://127.0.0.1:8080/v1`) ไลบรารีมาตรฐาน `urllib` เพียงพอ ถ้าติดตั้งแพ็กเกจ `openai` ไว้แล้ว ตั้ง `GIQ_LLM_SDK=openai` เพื่อใช้ SDK นั้นแทน

## หมายเหตุ

- `--benchmark` วัดความหน่วงของเคอร์เนลจำลองเท่านั้น (`use_llm=False`) ไม่รวมเวลาโมเดลภาษา
- พลังงานเป็นจูลที่ผนังไฟไม่ได้ถูกวัด (ไม่มีวัตต์มิเตอร์)
- บน Ollama (Q4_K_M) โมเดล 7B ได้ราว 8–9 โทเคน/วินาที บน llama-server ที่จูนแล้ว (Q4_0 + draft 0.5B) ได้ราว 19–21 โทเคน/วินาที โมเดลยังผิดพลาดได้ ใช้เป็นชั้นภาษา ไม่ใช่ระบบอัจฉริยะระดับ ASI
- คำถามคณิต: `ttft_ms` เท่ากับเวลาเขียนและรันโปรแกรมทั้งหมด (ราว 3.5–7 วินาที) เพราะจะแสดงคำตอบหลังคำนวณเสร็จ และคำตอบจะสั้น เป็นประโยคเดียว
- คำถามข้อเท็จจริงภาษาไทยผ่าน pivot ต้องเรียกโมเดล 2 รอบ จึงมีโทเคนแรกช้าลงราว 1.2–3 วินาที ปิดได้ด้วย `GIQ_THAI_PIVOT=0`
- รายละเอียดการจูนทุกรอบ: `tuning_log.md`  ชุดทดสอบ: `python3 eval_harness.py <label>` (ผลอยู่ใน `evals/`)
- สคริปต์วัดผล: `python3 measure_llm.py qwen2.5:7b` (ผลบันทึกเป็น `measure_*.json`)
