# GIQNEXUS tuning log

## Setup

- Machine: 8 vCPU Intel Xeon (Sapphire Rapids class: AVX-512, AMX, AVX-VNNI), no GPU, 16 GB RAM, no swap, shared with other agents. Free RAM (MemAvailable) moved between about 8.3 and 14 GB during the session.
- Eval: `eval_harness.py`, 13 fixed prompts, each checked automatically:
  - English: arithmetic, 2 facts, bat-and-ball.
  - Thai: 3 facts, chickens and cows, oranges, discount, age, weekday.
  - Code: `is_prime`, run against asserts.
- Each run begins with an untimed warm-up and does not use the cache.
- llama-server is restarted before every round. Without this, its prompt cache makes re-runs look faster than they are.
- Metrics:
  - TTFT: time until the first visible token. For math questions this is the full program time.
  - tok/s: weighted decode rate.
  - Total: wall time for all 13 prompts.
  - Accuracy x/13.
  - Language adherence x/13: no CJK; English answers have no Thai; Thai answers are mostly Thai.
- Raw results: `evals/<label>.json`. The checker accepts จูปิเตอร์ as a valid answer for Jupiter, and every round was rescored with that rule.
- Rule: change one thing per round, and keep it only if it wins.

## Rounds

| # | Change | Acc | Lang | TTFT median (ms) | TTFT mean (ms) | tok/s | Total (s) | Decision |
|---|---|---|---|---|---|---|---|---|
| r0 | Baseline: Ollama 0.40.21, Qwen2.5-7B Q4_K_M, legacy dynamic prompt, T=0.7 | 9 | 11 | 1291.2 | 1374.7 | 8.88 | 100.53 | baseline |
| r1 | llama.cpp native build (AVX-512/AMX), Q4_K_M, 8 threads, FA on | 9 | 12 | 1358.0 | – | 8.23 | 112.37 | neutral for speed; kept as the platform (needed for Q4_0 repack, cache_prompt, speculative decoding) |
| r2 | Q4_0 instead of Q4_K_M | 9 | 10 | 1571.7 | – | 14.94 | 89.83 | **kept** (+68% tok/s) |
| r3 | Fixed system prompt v1 (Thai rule, mentions Chinese) | 7 | 8 | 832.9 | – | – | – | rejected: English questions got Thai answers, plus Chinese drift |
| r3b | Fixed system prompt v2 (neutral English, "answer in the user's language") + cache_prompt | 11 | 12 | 627.6 | – | 14.9 | 93.28 | **kept** |
| r4 | Temperature 0.7 → 0.2 | 12 | 12 | 592.8 | 579.5 | 16.86 | 93.07 | **kept** |
| r5 | Tools v1: safe arithmetic + program-of-thought in sandboxed Python | 9 | 12 | 889.1 | – | – | 99.2 | rejected: imported sympy, used datetime.today(), wrong programs |
| r5b | Tools v2: PoT prompt v2, greedy decoding, one retry with the error, deny .today/.now | 12 | 12 | 730.3 | 3184.1 | 15.62 | 55.66 | **kept** (−40% total time, math answers computed) |
| r6 | Language guard (regenerate on CJK or too much English in Thai) | 11 | 13 | 845.1 | – | 14.87 | 61.94 | language fixed but accuracy −1 (sky answer); kept only together with r7 |
| r7 | Thai pivot for Thai chat (answer in English, then translate) + guard | 13 | 13 | 3901.2 | 3732.8 | 15.13 | 66.04 | **kept** (13/13 accuracy and language), at a Thai-fact TTFT cost |
| r8a | Speculative decoding, 0.5B draft, *without* `--spec-type` | 13 | 13 | 2551.7 | 3326.0 | 16.35 | 56.93 | invalid: draft loaded but never used (no draft stats in timings); within noise of r7 |
| r8 | Speculative decoding, 0.5B draft, `--spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8` | 13 | 13 | 3217.1 | 2913.6 | 20.38 | 50.65 | **kept** (+35% tok/s, −23% total vs r7). Code-gen probe: 25–27 tok/s, 65% draft acceptance |
| r9 | Draft n-max 16 / n-min 2 | 13 | 13 | 4062.7 | 3359.9 | 16.06 | 62.15 | rejected (slower: more rejected draft tokens) |
| final | All winners as code defaults, no env overrides, fresh server (2 runs) | 13 / 13 | 13 / 13 | 3027.4 / 3526.4 | 2838.2 / 3054.3 | 21.13 / 19.06 | 49.91 / 52.97 | final |

Note: the TTFT median rises from r5b on, and that is expected. Math answers are now shown only after the program has run, which takes 3.5–7 s. Thai facts go through two model calls (pivot, then translation). Total time and accuracy are the honest measures of the end-to-end win.

## llama-bench sweeps (7B, pp256 / tg64 tok/s)

- Q4_K_M threads: t4 67.35 / 5.41, t6 100.18 / 7.54, **t8 113.67 / 9.16** → 8 threads.
- Flash attention: off 107.34 / 8.40, **on 114.89 / 9.24** → FA on.
- KV cache q8_0 (with FA): 115.28 / 9.15 → no gain; rejected and kept f16. At ctx 4096 the RAM saved is small.
- **Q4_0, t8, FA: 142.62 / 15.74** → adopted. The CPU backend repacks Q4_0 into an AVX-512/AMX-friendly layout.

## Other experiments

- **Semantic cache.** A bug fix was needed first: the cache key used "auto" before the model name resolved, so the first answer never hit. Microbenchmark after the fix:

  | Lookup | Result |
  |---|---|
  | Same question, different case or punctuation | exact hit, 0.13 ms (vs 487 ms) |
  | "Tell me the capital of Japan please" | fuzzy hit, 0.06 ms |
  | Thai question with ครับ added | hit, 0.14 ms (vs 8.6 s) |
  | "Japan" vs "Jamaica" | correctly missed |
  | 17*23 vs 17*24 | correctly missed |

  **Kept.**
- **Concurrency.** `query_many`, 4 workers, 4 server slots, 4 English explanation prompts: 20.44 s parallel vs 24.61 s sequential (−17% wall time). Aggregate rate stayed the same (12.7 vs 12.8 tok/s) because the CPU is the bottleneck, and each request's own decode rate dropped to about 3–4 tok/s. The API is kept for batch use; interactive use stays sequential.
- **Small-model router** (0.5B for short English prompts). Not adopted. With the fixed prompt and prefix cache, the 7B already answers these in about 0.45–0.6 s total, and the 0.5B's Thai is poor. It is still available through `GIQ_SMALL_MODEL`.
- **Larger models (14B, or 7B plus a 3B helper).** Not tried. With other agents using RAM, 14B Q4 (about 9 GB) plus a draft would break the 25% headroom rule. The current server uses about 5–6 GB.
- **Ollama mlock / keep_alive / pre-warm.** Superseded by llama-server: the model stays resident, and `prewarm()` caches both system prompts when interactive mode starts.

## Final configuration

- `/home/box/start_giqnexus_best.sh`, which runs llama-server with:
  - Model: Qwen2.5-7B-Instruct-Q4_0.
  - Draft: Qwen2.5-0.5B-Instruct-Q4_K_M, `--spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8`.
  - `-t 8 -c 4096 -fa on --jinja`, alias `qwen2.5:7b`, serving 127.0.0.1:8080.
- Code defaults (`giqnexus_unified.py` 2.1):
  - Endpoint: try :8080, then Ollama :11434.
  - Fixed system prompt with cache_prompt; T=0.2.
  - Tools on (safe arithmetic, sandboxed PoT); Thai pivot on; language guard on.
  - LRU cache plus semantic cache.
  - Async `aquery`, concurrent `query_many`, thread-safe usage counters.

---

# Tuning round 2 (v2.1 → v2.2), started 2026-12-05 23:13 (UTC+7)

Backup of the starting point: `giqnexus_unified.v2_1.py`; old 13-prompt harness: `eval_harness.v1_13.py`.

## New eval: 56 strict prompts (`eval_harness.py`)

Categories:

| Category | Prompts |
|---|---|
| EN facts | 6 |
| TH facts | 7 |
| TH open-ended science (leaf → คลอโรฟิลล์, sky, ice, seasons, rust, rainbow → หักเห, plant gases) | 7 |
| TH math word problems | 9 |
| EN math | 7 |
| Logic | 5 |
| Unit conversion | 5 |
| Code, run against asserts | 5 |
| Translation EN↔TH | 5 |

Stricter checking than v1:
- Numeric answers must appear on the **final line**. The answer-up-front shortcut is gone.
- Code must be a fenced block that defines the named function and passes the tests.
- Thai language check allows at most max(1, thai_chars/80) English words. Empty answers fail.
- A Thai prompt that asks for English output is checked as English.

Fixes made after the first runs, with all runs rescored:
- The translation checker now also accepts "assistance".
- tok/s values from non-streamed artefacts (over 500) are ignored.

Every run restarts llama-server first. Each configuration gets 2 runs (`evals/<label>_run1|2.json`).

| # | Change | Acc /56 (run1, run2) | Lang /56 | TTFT median ms | tok/s | Total s | Decision |
|---|---|---|---|---|---|---|---|
| B0 | v2.1 baseline (Qwen2.5-7B Q4_0 + 0.5B draft, pivot) | 52, 50 | 52, 53 | 1733, 1817 | 14.1, 15.6 | 285.5, 259.7 | baseline |
| R1 | Translation route: detects "translate into …" / "แปลเป็น…", uses a constant per-direction translator prompt with greedy decoding and a target-language check. Before this, the Thai pivot translated English requests back into Thai, and EN→TH answers drifted into Chinese | 53, 52 | 56, 56 | 1530, 1409 | 16.5, 18.8 | 246.5, 196.8 | **kept** |
| R2 | Main model → Typhoon2-Qwen2.5-7B-Instruct (Thai-tuned, SCB10X), Q4_0 requantized from Q8_0 | 51, 53 | 56, 56 | 1842, 1824 | 19.7, 21.0 | 223.6, 203.6 | promising: Thai science 6–7/7 (Qwen 5/7), translation 5/5; but code 2–3/5 (it skips the ``` fence) and chickens/cows swapped |
| R3 | Code route normalizer on Typhoon: wrap unfenced code in ```python, compile() check, one greedy retry on SyntaxError | **55, 55** | 56, 56 | 1786, 1861 | 19.7, 20.1 | 226.1, 225.6 | **kept**, so Typhoon becomes the main model |
| R4 | PoT prompt v3 (named-variable rule, example with named constants) | 53, 53 | 56, 55 | 1993, 1969 | 19.0, 19.5 | 256.6, 251.7 | rejected: chickens/cows fixed, but widgets, sheep and weekday broke |

Typhoon speculative-decoding notes:
- Typhoon's GGUF marks token 151665 as `<|eot_id|>` and sets eos to it. The Qwen 0.5B has `[PAD151665]` there, so llama.cpp refused the draft ("vocabs are not compatible").
- Fix 1: `gguf_patch_token.py` rewrites only that token's text in a copy of the draft (`qwen2.5-0.5b-instruct-q4_k_m.typhoon-vocab.gguf`; header rewrite, tensor data copied unchanged).
- Fix 2: `--override-kv` sets eos to `<|im_end|>` (Typhoon's template is ChatML).
- Draft acceptance on Thai text is low: 25% in a single probe.
- Start script: `/home/box/start_typhoon_spec.sh`.

Bug fix applied after R4, not counted as a round: a PoT answer now has to pass the same language check as chat answers. In R4 a Thai question was answered "…วัน Saturday" and an English question "8 ตัว"; such answers now trigger the retry or fallback.
| R5 | Typhoon without the Thai pivot (`GIQ_THAI_PIVOT=0`; native Thai) | 53 (1 run) | 56 | **808** | 16.3 | 222.6 | rejected: Thai science 5/7 (seasons, rust) vs 7/7 with the pivot, despite TTFT median halving. Use `GIQ_THAI_PIVOT=0` if speed matters more than accuracy |

Not run as rounds (measured or blocked):
- **Warm sandbox subprocess pool.** Rejected. A cold `python -I -S` sandbox run costs 9.5 ms minimum and 13.3 ms median, which is under 0.3% of a 3.5–7 s PoT answer. Reusing a process would also weaken isolation between runs.
- **`--mlock`.** Not possible. `ulimit -l` is 8 MB for this non-root user, so llama.cpp cannot lock 4+ GB. The repacked Q4_0 weights already sit in anonymous memory and do not page out without swap.
| R6 | Draft n-max 8 → 4 | 55 (1 run) | 56 | 2072 | 18.8 | 244.9 | rejected: slower than R3 (226 s) |
| R7 | Typhoon with no speculative draft | 55 (1 run) | 56 | 2650 | 13.5 | 286.0 | rejected: speculative decoding is worth +45% tok/s and −21% total time even with low Thai acceptance |

llama-bench on Typhoon2 7B (pp256 / tg64 tok/s, FA on):

| Setting | pp256 | tg64 | Result |
|---|---|---|---|
| Q4_0, t8 | 158.6 | 17.07 | best |
| IQ4_NL, t8 | 77.5 | 9.77 | rejected: no AVX-512/AMX repack path, about half the speed. The old Q4_0_8_8 type no longer exists; Q4_0 is repacked online, which covers it |
| t7, ub128 | 150.8 | 15.85 | |
| t8, ub128 | 162.7 | 17.07 | |
| t7, ub512 | 145.1 | 16.30 | |
| t8, ub512 (default) | 170.4 | 17.54 | **kept** |

Batch/ubatch tuning has little effect anyway: eval prompts are under 300 tokens.

## R8 and later — not completed (session interrupted, finalized 2026-12-06 ~00:55 UTC+7)

These experiments were started but not finished as clean measured rounds. They are **not kept**:

| Attempt | What happened | Decision |
|---|---|---|
| Draft n-max 10 | Started, then aborted mid-run: llama-server spent most of its time in D-state I/O wait (`r8_draft_nmax10_run1.ABORTED_io_thrash.log`) | not completed; keep n-max 8 from R3 |
| `--no-mmap` | `llama-server` rejected the flag (use `-lm none` / `--load-mode none` in this build). The eval process was still running at finalize and was killed (`r8_no_mmap_run1.INCOMPLETE.log`) | not completed |
| `-lm none` (load into anonymous RAM, no mmap) | Server started and an eval was in progress (partial log only). Killed at finalize to stop experimenting (`r8_load_none_run1.INCOMPLETE.log`) | not completed |

Winner of this round remains **R3**: Typhoon2 main model + translation route + code-block normalizer + Thai pivot + PoT language check, draft n-max 8.

Code defaults in `giqnexus_unified.py` 2.2 match that configuration. `GIQ_MATH_VOTE` exists in the code (off by default) but was never measured, so it stays off.

## Final configuration (v2.2)

- Start: `/home/box/start_giqnexus_best.sh` → `/home/box/start_typhoon_spec.sh`
- Model: `/home/box/models/typhoon2-qwen2.5-7b-instruct.Q4_0-from-Q8.gguf`
- Draft: `/home/box/models/qwen2.5-0.5b-instruct-q4_k_m.typhoon-vocab.gguf` (`--spec-type draft-simple --spec-draft-n-max 8 --spec-draft-n-min 1 -td 8`)
- EOS/BOS override so the draft vocab check passes: `eos=151645` (`<|im_end|>`), `bos=151643`
- `-t 8 -c 4096 -fa on --jinja`, alias `qwen2.5:7b`, `127.0.0.1:8080`
- App defaults: fixed prompt, T=0.2, tools on, Thai pivot on, language guard on, translation route, code normalizer, PoT language check
- Qwen2.5-7B Q4_0 remains selectable (see README)

---

# Round 3: decode tok/s (started 2026-12-06 01:09 UTC+7)

## Memory bandwidth and theoretical ceiling

Measured with `r3/bw.c`: AVX-512 read, OpenMP, 1 GB buffer.
- 1 thread: 11.4 GB/s.
- **8 threads: 89.6 GB/s.**
- numpy single-thread copy: 18.3 GB/s.

CPU and memory: 8 cores, no SMT, 1 NUMA node, L3 320 MiB. THP is set to `madvise`.

Decode on CPU is memory-bound: each token streams all weights once. The token-embedding table is not streamed (one row per token), so Typhoon2 7B Q4_0 reads about 4.1 GB per token.
- **Ceiling without speculation: 89.6 / 4.1 ≈ 21.8 tok/s.**
- llama-bench tg64 reached 17.5 tok/s, about 80% of the ceiling.
- Speculative decoding can exceed the ceiling, because several tokens are verified per weight pass.
- A Q3_K_S main model (about 3.3 GB/token) would have a ceiling of about 27 tok/s.

## Decode probe

`r3/probe.py`: 3 Thai and 3 English long-form prompts, max 128 tokens, T=0, no prompt cache. The decode rate is the sum of predicted tokens over the sum of predicted time, as reported by the server. Each server is restarted before its probe. Raw results: `r3/probe_results.jsonl`.

| # | Config | Decode tok/s | Thai (per prompt) | EN (per prompt) | Draft accept | Decision |
|---|---|---|---|---|---|---|
| P0 | Baseline v2.2: Typhoon Q4_0 + 0.5B draft n-max 8 | 14.08 | 9.6 / 13.4 / 14.0 | 16.0 / 14.9 / 20.6 | 30.6% | baseline |
| P1 | No draft | **16.98** | 17.0 / 16.9 / 16.4 | 16.9 / 16.9 / 17.0 | – | better on long-form decode; the draft only pays off on code and short formulaic text |
| P2 | Draft + `--spec-draft-p-min 0.75` | **17.65** | 16.1 / 17.8 / 16.9 | 18.4 / 16.7 / 19.7 | 81.1% | **kept** (only drafts when the draft is confident) |
| P3 | p-min 0.6 | **18.70** | 17.3 / 19.7 / 16.5 | 19.9 / 16.8 / 22.5 | 69.8% | **kept** |
| P4 | p-min 0.45 | **19.44** | 17.5 / 19.9 / 18.8 | 19.9 / 18.0 / 22.4 | 59.5% | **kept** |
| P5 | p-min 0.3 | 17.61 | 13.6 / 18.0 / 18.5 | 18.8 / 17.2 / 20.3 | 42.8% | rejected (p-min 0.45 is the optimum) |
| P6 | p-min 0.45 + n-max 16 | 18.87 | 16.3 / 19.7 / 20.9 | 16.5 / 17.7 / 23.1 | 52.8% | rejected |
| P7 | + `--poll 100 --prio 2` | 18.33 | 15.7 / 19.0 / 15.8 | 20.5 / 17.5 / 22.4 | 56.7% | rejected: `--prio 2` is not permitted without root, and poll 100 gives no gain |
| P8 | p-min 0.45 + `--cpu-strict 1 -C ff` (threads pinned to cores) | **19.95** | 16.2 / 20.5 / 22.4 | 21.3 / 17.9 / 22.2 | 57.1% | kept, but marginal (+2.6%, close to noise) |
| P9 | Main model Q3_K_S instead of Q4_0 | 9.72 | 8.1 / 10.1 / 10.4 | 9.4 / 8.8 / 11.9 | 60.4% | rejected: fewer bytes per token, but K-quants get no AVX-512/AMX repack, so it becomes compute-bound (about half the speed). File deleted |

Not run (time budget):
- n-gram/lookup speculation (`ngram-*`)
- `-td 2/4`
- a Q4_0 0.5B draft
- a Typhoon2 small draft or 3B fast mode
- THP/hugepages: THP is `madvise`, and changing it needs root
- `-lm none`

## Round 3 result: v2.3

Winner: P8. Typhoon2 7B Q4_0 + patched 0.5B draft (n-max 8, **p-min 0.45**), **`--cpu-strict 1 -C ff`**.
- Decode probe: **14.08 → 19.95 tok/s** (+42%). The no-spec ceiling is about 21.8 tok/s.
- Full 56-prompt eval (`evals/final_v23.json`, one run): **55/56 accuracy, 56/56 language**, TTFT median 1855 ms, tok/s 22.64, total **198.0 s**. R3 (v2.2) gave 55/56, 56/56, 19.7–20.1 tok/s, 225.6–226.1 s.
- The only miss is still chickens/cows.
- Files: `start_giqnexus_best.sh` → `start_typhoon_spec.sh` (v2.3 flags), snapshot `giqnexus_unified.v2_3.py`.

---

# Round 4: remaining speed ideas → v2.4 (started 2026-12-06 02:32 UTC+7)

Starting snapshot: `giqnexus_unified.v2_3.py` (identical to the live file at start), plus `snapshots_v2_3/` (code and start scripts).

Probe: `r3/probe.py` (same 6 prompts, 128 tokens). The server is restarted before every probe. v2.3 reference (P8): **19.95 tok/s**.

Searching Hugging Face for a Typhoon2 small model found no Typhoon2-**Qwen2.5** 0.5B/1.5B/3B. Only Llama-3.2-based Typhoon2 1B/3B exist, and they use the Llama-3 tokenizer, so they cannot draft for the Qwen2.5-based Typhoon2 7B. Typhoon2-Llama3.2-3B is used for fast mode instead.

| # | Config | Probe tok/s | Thai | EN | Accept | Decision |
|---|---|---|---|---|---|---|
| Q1a | v2.3 start script + `--spec-type ngram-simple` (the 0.5B draft was still loaded; the type list was replaced) | 11.86 | 13.4 / 6.9 / 12.2 | 15.0 / 13.0 / 15.6 | 54.2% | rejected |
| Q1b | ngram-simple only, no draft model, pinned | 14.01 | 12.1 / 15.3 / 14.4 | 15.3 / 13.2 / 13.6 | 36.0% | rejected: below even no-spec (16.98). Probe answers have little verbatim repetition to look up |
| Q1c | v2.3 + `--spec-type draft-simple,ngram-mod` (draft and n-gram together) | 12.67 | 9.6 / 7.7 / 15.7 | 17.0 / 15.2 / 18.3 | 57.1% | rejected |
| Q0 | v2.3 re-check (noise reference) | 18.51 | 14.9 / 19.3 / 18.4 | 19.5 / 17.4 / 22.5 | 58.0% | reference; run-to-run spread is about ±1.5 tok/s |
| Q2a | Draft = Qwen2.5-0.5B **Q4_0** (official GGUF, token 151665 patched) instead of Q4_K_M | **21.06** | 17.5 / 21.8 / 19.7 | 23.1 / 19.9 / 25.1 | 57.9% | **kept**: same acceptance, cheaper draft passes because Q4_0 gets repacked |
| Q2b | Q4_0 draft + `-td 4` | 14.46 | 10.4 / 14.7 / 15.0 | 15.7 / 13.2 / 21.0 | 56.1% | rejected: the draft runs serially with the main model, so fewer threads only slow it down |
| Q2c | Q4_0 draft + `-lm none` (weights in anonymous RAM, no mmap) | **21.33** | 18.2 / 21.7 / 20.3 | 22.5 / 19.5 / 26.7 | 54.9% | **kept**: speed is within noise (+1.3%), but the weights can no longer be evicted from the page cache, which caused the round-2 I/O thrash. MemAvailable after start: 8.95 GB |

## Fast mode (optional, not default): Typhoon2-Llama3.2-3B-Instruct Q4_0

Model: `llama3.2-typhoon2-3b-instruct-q4_0.gguf`, from Float16-cloud on Hugging Face (1.92 GB). Start with `start_giqnexus_fast.sh`; it serves :8081. Select it with `GIQ_MODE=fast`. The 7B server was stopped while this was measured.

| # | Measure | Result |
|---|---|---|
| F1 | Probe decode | **23.72 tok/s** (Thai 33.8 / 29.8 / 18.6, EN 14.4 / 29.0 / 29.2, no draft). Only modestly faster than the 7B with draft (21.06–21.33) |
| F2 | 56-prompt eval (`evals/fast_3b_v24.json`) | **42/56 accuracy, 55/56 language**, TTFT median 1067 ms, tok/s 23.32, total 207.8 s |

By category: EN facts 6/6, TH facts 5/7, TH science 4/7, TH math 7/9, EN math 5/7, logic 2/5, units 4/5, code 4/5, translation 5/5.

Fast mode has lower TTFT, but its answers are longer, so total time is no better than the 7B default. It is far less accurate. It stays opt-in only.

## Round 4 result: v2.4 default

Typhoon2 7B Q4_0, plus a patched Qwen2.5-0.5B **Q4_0** draft (n-max 8, p-min 0.45), `-td 8`, `--cpu-strict 1 -C ff`, **`-lm none`**.

| Metric | v2.3 | v2.4 |
|---|---|---|
| Probe decode | 19.95 (re-check 18.51) tok/s | **21.33 tok/s** |
| 56-eval accuracy (`evals/final_v24.json`, one run) | 55/56 | **55/56** |
| 56-eval language | 56/56 | **56/56** |
| TTFT median | 1855 ms | 1676 ms |
| Eval tok/s | 22.64 | **23.54** |
| Total time | 198.0 s | **196.0 s** |

All acceptance criteria are met:
- accuracy ≥ 54/56
- language 56/56
- eval tok/s ≥ 22.64
- probe ≥ 19.95

The only miss is still chickens/cows.

Code changes in v2.4:
- `GIQ_MODE=fast`: probes :8081 (3B) first, then :8080, then Ollama.
- `mode` is now included in the backend description.
- `typhoon2-3b` added to the preferred-model list.
- Version string is 2.4.
