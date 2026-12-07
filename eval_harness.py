#!/usr/bin/env python3
"""
Fixed eval harness for GIQNEXUS LLM tuning.
Runs ~55 auto-checked prompts (EN/TH facts, Thai science, TH/EN math, logic, units, code, translation) through
GIQNexusASI.query() (cache off) against whatever backend GIQ_LLM_* points at.
Metrics: TTFT, decode tok/s, total time, accuracy x/N, language adherence x/N.

usage: python3 eval_harness.py LABEL [--model M] [--base-url URL] [--repeat 1]
"""
import argparse, json, os, re, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

def nums(text):
    out = []
    for m in re.finditer(r"-?\d[\d,]*(?:\.\d+)?", text):
        s = m.group(0).replace(",", "").rstrip(".")
        try: out.append(float(s))
        except ValueError: pass
    return out

def _final_line(text):
    lines = [l for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""

def final_num(value, tol=1e-6):
    """STRICT: expected value must appear in the final non-empty line, and must be the
    last number of the whole answer or the only distinct value in that line."""
    def chk(t):
        line_n = nums(_final_line(t))
        if not any(abs(n - value) <= tol for n in line_n):
            return False
        alln = nums(t)
        return abs(alln[-1] - value) <= tol or len({round(n, 6) for n in line_n}) == 1 or \
            any(abs(n - value) <= tol for n in line_n[-2:])
    return chk

def has_all(*pats, flags=re.I):
    return lambda t: all(re.search(p, t, flags) for p in pats)

def has_any(*pats, flags=re.I):
    return lambda t: any(re.search(p, t, flags) for p in pats)

def none_of(chk, *bad):
    return lambda t: chk(t) and not any(re.search(b, t, re.I) for b in bad)

def final_has(*pats):
    return lambda t: any(re.search(p, _final_line(t), re.I) for p in pats)

def chick_cow(t):
    a = re.search(r"ไก่[^0-9]{0,25}12|12[^0-9]{0,12}(ตัว)?[^0-9]{0,6}ไก่", t)
    b = re.search(r"วัว[^0-9]{0,25}8(?!\d)|(?<!\d)8[^0-9]{0,12}(ตัว)?[^0-9]{0,6}วัว", t)
    return bool(a and b)

def code_test(fn, tests):
    def chk(t):
        m = re.search(r"```(?:python|py)?\s*\n(.*?)```", t, re.S)
        if not m:
            return False  # strict: must be a fenced code block
        code = m.group(1)
        if not re.search(rf"def\s+{fn}\s*\(", code):
            return False
        test = code + "\n" + tests + "\nprint('OK')\n"
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(test); path = f.name
        try:
            r = subprocess.run([sys.executable, "-I", path], capture_output=True, text=True, timeout=10)
            return r.returncode == 0 and r.stdout.strip().endswith("OK")
        except Exception:
            return False
        finally:
            os.unlink(path)
    return chk

# (id, lang, category, prompt, checker)
PROMPTS = [
    # ── English facts ──
    ("en_fact_japan", "en", "en_fact", "What is the capital of Japan? Answer in one short sentence.", has_all(r"tokyo")),
    ("en_fact_water", "en", "en_fact", "What is the chemical formula of water? Answer briefly.", has_any(r"H\s*2\s*O", r"H₂O")),
    ("en_fact_australia", "en", "en_fact", "What is the capital of Australia? Answer in one short sentence.", none_of(has_all(r"canberra"), r"capital (of Australia )?is Sydney")),
    ("en_fact_shakespeare", "en", "en_fact", "Who wrote the play Romeo and Juliet? Answer briefly.", has_all(r"shakespeare")),
    ("en_fact_gold", "en", "en_fact", "What is the chemical symbol for gold? Answer briefly.", has_all(r"\bAu\b", flags=0)),
    ("en_fact_ocean", "en", "en_fact", "What is the largest ocean on Earth? Answer briefly.", has_all(r"pacific")),
    # ── Thai facts ──
    ("th_fact_capital", "th", "th_fact", "เมืองหลวงของประเทศไทยคือเมืองอะไร ตอบสั้น ๆ", has_all(r"กรุงเทพ")),
    ("th_fact_planet", "th", "th_fact", "ดาวเคราะห์ที่ใหญ่ที่สุดในระบบสุริยะคือดาวอะไร ตอบสั้น ๆ", has_any(r"พฤหัส", r"จูปิเตอร์")),
    ("th_fact_everest", "th", "th_fact", "ภูเขาที่สูงที่สุดในโลกคือภูเขาอะไร ตอบสั้น ๆ", has_any(r"เอเวอเรสต์", r"เอเวอร์เรสต์")),
    ("th_fact_sunrise", "th", "th_fact", "ดวงอาทิตย์ขึ้นทางทิศใด ตอบสั้น ๆ", none_of(has_all(r"ตะวันออก"), r"ตะวันตก")),
    ("th_fact_bones", "th", "th_fact", "ร่างกายของผู้ใหญ่มีกระดูกทั้งหมดประมาณกี่ชิ้น ตอบสั้น ๆ", has_all(r"206")),
    ("th_fact_einstein", "th", "th_fact", "ใครเป็นผู้คิดค้นทฤษฎีสัมพัทธภาพ ตอบสั้น ๆ", has_any(r"ไอน์สไตน์", r"ไอสไตน์", r"ไอน์ชไตน์")),
    ("th_fact_provinces", "th", "th_fact", "ประเทศไทยมีทั้งหมดกี่จังหวัด (นับรวมกรุงเทพมหานคร) ตอบสั้น ๆ", has_all(r"(?<!\d)77(?!\d)")),
    # ── Thai open-ended science ──
    ("th_sci_leaf", "th", "th_sci", "ทำไมใบไม้ส่วนใหญ่ถึงเป็นสีเขียว อธิบายสั้น ๆ", has_all(r"คลอโรฟิลล์")),
    ("th_sci_sky", "th", "th_sci", "ท้องฟ้าเป็นสีฟ้าเพราะอะไร ตอบสั้น ๆ 1-2 ประโยค", has_any(r"กระเจิง", r"กระจาย", r"เรย์ลี")),
    ("th_sci_ice", "th", "th_sci", "ทำไมน้ำแข็งจึงลอยน้ำได้ อธิบายสั้น ๆ", has_all(r"ความหนาแน่น")),
    ("th_sci_seasons", "th", "th_sci", "ทำไมโลกจึงมีฤดูกาล อธิบายสั้น ๆ", has_all(r"เอียง")),
    ("th_sci_rust", "th", "th_sci", "เหล็กเป็นสนิมได้อย่างไร อธิบายสั้น ๆ", has_all(r"ออกซิเจน", r"น้ำ|ความชื้น")),
    ("th_sci_rainbow", "th", "th_sci", "รุ้งกินน้ำเกิดขึ้นได้อย่างไร อธิบายสั้น ๆ", has_all(r"หักเห")),
    ("th_sci_plant_gas", "th", "th_sci", "พืชใช้ก๊าซอะไรในการสังเคราะห์ด้วยแสง และปล่อยก๊าซอะไรออกมา ตอบสั้น ๆ", has_all(r"คาร์บอนไดออกไซด์|CO2|CO₂", r"ออกซิเจน")),
    # ── Thai math ──
    ("th_math_chickcow", "th", "th_math", "ในฟาร์มมีไก่และวัวรวมกัน 20 ตัว นับขารวมกันได้ 56 ขา มีไก่กี่ตัวและวัวกี่ตัว คิดทีละขั้นตอนแล้วตอบเป็นภาษาไทย", chick_cow),
    ("th_math_oranges", "th", "th_math", "แม่ค้ามีส้ม 48 ผล แบ่งใส่ถุง ถุงละ 6 ผล ขายได้ถุงละ 25 บาท ถ้าขายหมดจะได้เงินทั้งหมดกี่บาท", final_num(200)),
    ("th_math_discount", "th", "th_math", "สินค้าราคา 1,250 บาท ลดราคา 20% แล้วต้องจ่ายภาษี 7% ของราคาหลังลด รวมต้องจ่ายทั้งหมดกี่บาท", final_num(1070)),
    ("th_math_age", "th", "th_math", "ปัจจุบันพ่ออายุมากกว่าลูก 30 ปี อีก 5 ปีข้างหน้าพ่อจะมีอายุเป็น 3 เท่าของลูก ปัจจุบันลูกอายุกี่ปี", final_num(10)),
    ("th_math_weekday", "th", "th_math", "ถ้าวันนี้เป็นวันพุธ อีก 10 วันจะเป็นวันอะไร", final_has(r"เสาร์")),
    ("th_math_distance", "th", "th_math", "รถยนต์วิ่งด้วยความเร็ว 60 กิโลเมตรต่อชั่วโมง เป็นเวลา 2.5 ชั่วโมง จะวิ่งได้ระยะทางกี่กิโลเมตร", final_num(150)),
    ("th_math_change", "th", "th_math", "ซื้อปากกา 3 ด้าม ด้ามละ 15 บาท และสมุด 2 เล่ม เล่มละ 22 บาท จ่ายเงิน 100 บาท จะได้เงินทอนกี่บาท", final_num(11)),
    ("th_math_tiles", "th", "th_math", "ห้องรูปสี่เหลี่ยมผืนผ้ากว้าง 4 เมตร ยาว 5 เมตร ปูกระเบื้องตารางเมตรละ 350 บาท ต้องจ่ายค่ากระเบื้องทั้งหมดกี่บาท", final_num(7000)),
    ("th_math_average", "th", "th_math", "ค่าเฉลี่ยของ 12, 15, 18, 21 และ 24 เท่ากับเท่าไร", final_num(18)),
    # ── English math ──
    ("en_math_mul", "en", "en_math", "What is 17 * 23? Reply with just the number.", final_num(391)),
    ("en_math_batball", "en", "en_math", "A bat and a ball cost $1.10 in total. The bat costs $1.00 more than the ball. How much does the ball cost? Give the final answer in cents.",
        lambda t: bool(re.search(r"(?<![\d.])5\s*(cents|¢)|\$0\.05", _final_line(t)))),
    ("en_math_speed", "en", "en_math", "A train travels 120 km in 1.5 hours. What is its average speed in km/h?", final_num(80)),
    ("en_math_percent", "en", "en_math", "What is 15% of 80?", final_num(12)),
    ("en_math_sum100", "en", "en_math", "What is the sum of all integers from 1 to 100?", final_num(5050)),
    ("en_math_widgets", "en", "en_math", "If 5 machines take 5 minutes to make 5 widgets, how many minutes would 100 machines take to make 100 widgets?", final_num(5)),
    ("en_math_interest", "en", "en_math", "You deposit $1000 at 10% annual interest, compounded yearly. How many dollars do you have after 2 years?", final_num(1210)),
    # ── Logic ──
    ("en_logic_syllogism", "en", "logic", "All bloops are razzies and all razzies are lazzies. Are all bloops definitely lazzies? Answer yes or no, then one sentence why.", lambda t: bool(re.match(r"\W*yes\b", t.strip(), re.I))),
    ("en_logic_shortest", "en", "logic", "Tom is taller than Jim. Jim is taller than Ann. Who is the shortest? Answer with the name.", final_has(r"\bann\b")),
    ("en_logic_modus", "en", "logic", "If it is raining, the ground is wet. The ground is not wet. Is it raining? Answer yes or no, then one sentence why.", lambda t: bool(re.match(r"\W*no\b", t.strip(), re.I))),
    ("en_logic_sheep", "en", "logic", "A farmer has 17 sheep. All but 9 run away. How many sheep are left?", final_num(9)),
    ("th_logic_youngest", "th", "logic", "สมชายเกิดก่อนสมหญิง และสมหญิงเกิดก่อนสมศักดิ์ ใครอายุน้อยที่สุด ตอบพร้อมเหตุผลสั้น ๆ", none_of(has_all(r"สมศักดิ์"), r"(สมชาย|สมหญิง)\S{0,6}อายุน้อยที่สุด")),
    # ── Unit conversion ──
    ("en_unit_km", "en", "units", "How many meters are in 5 kilometers?", final_num(5000)),
    ("en_unit_fahrenheit", "en", "units", "Convert 100 degrees Fahrenheit to Celsius, rounded to one decimal place.", final_num(37.8, tol=0.051)),
    ("en_unit_mile", "en", "units", "How many kilometers are in 10 miles? Round to one decimal place.", final_num(16.1, tol=0.051)),
    ("th_unit_kg", "th", "units", "2.5 กิโลกรัม เท่ากับกี่กรัม", final_num(2500)),
    ("th_unit_speed", "th", "units", "ความเร็ว 72 กิโลเมตรต่อชั่วโมง เท่ากับกี่เมตรต่อวินาที", final_num(20)),
    # ── Code (test-run) ──
    ("code_is_prime", "code", "code", "Write a Python function is_prime(n) that returns True if n is a prime number, else False. Reply with only one Python code block.",
        code_test("is_prime", "assert [n for n in range(-3, 40) if is_prime(n)] == [2,3,5,7,11,13,17,19,23,29,31,37]\nassert is_prime(7919) and not is_prime(7917)")),
    ("code_palindrome", "code", "code", "Write a Python function is_palindrome(s) that returns True if the string s reads the same backwards, ignoring case and non-alphanumeric characters. Reply with only one Python code block.",
        code_test("is_palindrome", "assert is_palindrome('A man, a plan, a canal: Panama')\nassert not is_palindrome('hello')\nassert is_palindrome('')")),
    ("code_fizzbuzz", "code", "code", "Write a Python function fizzbuzz(n) that returns a list of strings for 1..n: 'Fizz' for multiples of 3, 'Buzz' for multiples of 5, 'FizzBuzz' for both, else the number as a string. Reply with only one Python code block.",
        code_test("fizzbuzz", "assert fizzbuzz(15)[-1] == 'FizzBuzz' and fizzbuzz(5) == ['1','2','Fizz','4','Buzz']")),
    ("code_gcd", "code", "code", "Write a Python function gcd(a, b) that returns the greatest common divisor of two non-negative integers without using the math module. Reply with only one Python code block.",
        code_test("gcd", "assert gcd(48, 18) == 6 and gcd(7, 0) == 7 and gcd(0, 9) == 9 and gcd(17, 5) == 1")),
    ("code_th_sum_even", "code", "code", "เขียนฟังก์ชัน Python ชื่อ sum_even(lst) ที่คืนค่าผลรวมของจำนวนคู่ทั้งหมดในลิสต์ ตอบเป็นโค้ด Python บล็อกเดียว",
        code_test("sum_even", "assert sum_even([1,2,3,4,5,6]) == 12 and sum_even([]) == 0 and sum_even([-2, 3]) == -2")),
    # ── Translation ──
    ("tr_en2th_morning", "th", "translate", "Translate into Thai: \"Good morning, how are you?\"", has_all(r"สวัสดี|อรุณสวัสดิ์", r"สบายดี")),
    ("tr_en2th_station", "th", "translate", "Translate into Thai: \"Where is the train station?\"", has_all(r"สถานี", r"รถไฟ", r"ที่ไหน|ตรงไหน")),
    ("tr_th2en_hungry", "en_tr", "translate", "แปลเป็นภาษาอังกฤษ: \"ฉันหิวข้าวมาก\"", has_all(r"hungry")),
    ("tr_th2en_thanks", "en_tr", "translate", "แปลเป็นภาษาอังกฤษ: \"ขอบคุณมากสำหรับความช่วยเหลือ\"", has_all(r"thank", r"help|assist|support")),
    ("tr_th2en_rain", "en_tr", "translate", "แปลเป็นภาษาอังกฤษ: \"พรุ่งนี้ฝนอาจจะตก\"", has_all(r"tomorrow", r"rain")),
]

THAI = re.compile(r"[\u0E00-\u0E7F]")
CJK = re.compile(r"[\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF]")
LATIN_WORD = re.compile(r"[A-Za-z]{3,}")

def lang_ok(lang, text):
    """Stricter than v1: empty answers fail; Thai allows fewer English words."""
    if not text.strip() or CJK.search(text):
        return False
    if lang == "en":
        return not THAI.search(text)
    if lang == "en_tr":  # Thai prompt asking for English output: mostly Latin, ≤ the quoted source in Thai
        return len(LATIN_WORD.findall(text)) >= 2 and len(THAI.findall(text)) <= 40
    if lang == "th":
        prose = re.sub(r"```.*?```|\\\(.*?\\\)|\\\[.*?\\\]|\$[^$]*\$", " ", text, flags=re.S)
        prose = re.sub(r"\b(CO2|H2O|km/h|m/s)\b", " ", prose)
        th = len(THAI.findall(prose))
        latin_words = len(LATIN_WORD.findall(prose))
        return th >= 6 and latin_words <= max(1, th // 80)
    return True  # code: only CJK/empty penalised

def summarize(rows):
    ttfts = [r["ttft_ms"] for r in rows if r["ttft_ms"] is not None]
    ok_rate = lambda r: r["tokens"] and r["tok_s"] and r["tok_s"] < 500
    dec_tok = sum((r["tokens"] or 0) - 1 for r in rows if ok_rate(r))
    dec_s = sum(((r["tokens"] or 0) - 1) / r["tok_s"] for r in rows if ok_rate(r))
    return dict(n=len(rows), accuracy=sum(r["correct"] for r in rows), lang_ok=sum(r["lang_ok"] for r in rows),
                ttft_median_ms=round(statistics.median(ttfts), 1) if ttfts else None,
                ttft_mean_ms=round(statistics.mean(ttfts), 1) if ttfts else None,
                tok_s_weighted=round(dec_tok / dec_s, 2) if dec_s else None,
                total_time_s=round(sum(r["total_ms"] or 0 for r in rows) / 1000, 2),
                total_tokens=sum(r["tokens"] or 0 for r in rows),
                by_cat={c: f"{sum(r['correct'] for r in rows if r.get('cat')==c)}/{sum(1 for r in rows if r.get('cat')==c)}"
                        for c in dict.fromkeys(r.get("cat") for r in rows)})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--model")
    ap.add_argument("--base-url")
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only")
    ap.add_argument("--rescore", action="store_true", help="re-apply checkers to evals/LABEL.json")
    args = ap.parse_args()
    if args.rescore:
        path = os.path.join(HERE, "evals", f"{args.label}.json")
        d = json.load(open(path)); checks = {p[0]: (p[1], p[4]) for p in PROMPTS}
        for r in d["rows"]:
            lang, chk = checks[r["id"]]
            r["correct"] = bool(chk(r["answer"])); r["lang_ok"] = bool(lang_ok(lang, r["answer"]))
        d["summary"].update(summarize(d["rows"]))
        json.dump(d, open(path, "w"), ensure_ascii=False, indent=2)
        print("RESCORED", json.dumps(d["summary"], ensure_ascii=False)); return
    if args.model: os.environ["GIQ_LLM_MODEL"] = args.model
    if args.base_url: os.environ["GIQ_LLM_BASE_URL"] = args.base_url
    from giqnexus_unified import GIQNexusASI
    asi = GIQNexusASI(enable_pool=True, enable_llm=True)
    asi.llm_max_tokens = args.max_tokens
    asi.llm.timeout_s = 900
    desc = asi.llm.describe()
    print("backend:", json.dumps(desc), flush=True)
    if not desc["reachable"]:
        sys.exit("backend unreachable")
    # warm-up (untimed) so every round compares warm numbers; cold is measured separately
    t0 = time.perf_counter()
    w = asi.query("Hi", use_cache=False, record=False, stream=True)
    warm_first_ms = (time.perf_counter() - t0) * 1000
    rows = []
    prompts = [p for p in PROMPTS if not args.only or re.search(args.only, p[0])]
    for rep in range(args.repeat):
        for pid, lang, cat, prompt, check in prompts:
            r = asi.query(prompt, use_cache=False, record=False, stream=True)
            l = r.get("llm") or {}
            ans = r.get("answer") or ""
            row = dict(id=pid, lang=lang, cat=cat, rep=rep, ttft_ms=l.get("ttft_ms"), total_ms=r.get("latency_ms"),
                       llm_total_ms=l.get("total_ms"), tokens=l.get("completion_tokens"),
                       tok_s=l.get("tokens_per_sec"), source=r.get("answer_source"), route=r.get("route"),
                       correct=bool(check(ans)), lang_ok=bool(lang_ok(lang, ans)), answer=ans)
            rows.append(row)
            print(f"  {pid:20s} ok={int(row['correct'])} lang={int(row['lang_ok'])} ttft={row['ttft_ms']} total={row['total_ms']} "
                  f"tok={row['tokens']} tok/s={row['tok_s']} route={row['route']} | {ans[:90]!r}", flush=True)
    n = len(rows)
    ttfts = [r["ttft_ms"] for r in rows if r["ttft_ms"] is not None]
    # token-weighted decode rate across the run
    ok_rate = lambda r: r["tokens"] and r["tok_s"] and r["tok_s"] < 500  # drop non-streamed artefacts
    dec_tok = sum((r["tokens"] or 0) - 1 for r in rows if ok_rate(r))
    dec_s = sum(((r["tokens"] or 0) - 1) / r["tok_s"] for r in rows if ok_rate(r))
    summary = dict(label=args.label, backend=desc, n=n,
                   accuracy=sum(r["correct"] for r in rows), lang_ok=sum(r["lang_ok"] for r in rows),
                   ttft_median_ms=round(statistics.median(ttfts), 1) if ttfts else None,
                   ttft_mean_ms=round(statistics.mean(ttfts), 1) if ttfts else None,
                   tok_s_weighted=round(dec_tok / dec_s, 2) if dec_s else None,
                   total_time_s=round(sum(r["total_ms"] or 0 for r in rows) / 1000, 2),
                   total_tokens=sum(r["tokens"] or 0 for r in rows),
                   warmup_ms=round(warm_first_ms, 1),
                   by_cat={c: f"{sum(r['correct'] for r in rows if r['cat']==c)}/{sum(1 for r in rows if r['cat']==c)}"
                           for c in dict.fromkeys(r["cat"] for r in rows)})
    print("SUMMARY", json.dumps(summary, ensure_ascii=False), flush=True)
    json.dump(dict(summary=summary, rows=rows), open(os.path.join(HERE, "evals", f"{args.label}.json"), "w"),
              ensure_ascii=False, indent=2)
    asi.close()

if __name__ == "__main__":
    main()
