#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GIQNEXUS UNIFIED — V400 Absolute Ontology + V∞ ASI-Tier  (version 2.4)
Single-file software runtime (Python 3 + NumPy).
Default LLM: Typhoon2-Qwen2.5-7B Q4_0 + 0.5B Q4_0 draft on llama-server :8080;
GIQ_MODE=fast uses Typhoon2-Llama3.2-3B on :8081 (scripts/start_giqnexus_fast.sh).

The original attachment was a V400 simulated manifesto followed by a truncated
GIQNexusASI script (it began mid-method inside RecursiveSelfImprovement).
Missing classes and the cut-off proposal entry are reconstructed from call
sites and names in the provided code so the published API still works.
Hardware mentioned in the manifesto (analog crossbars, neuromorphic chips,
quantum processors, ZK coprocessors, seL4, Verus, PUF/eFuse, Mojo/MLIR)
is SIMULATED on ordinary digital hardware. Telemetry is either wall-clock
measured or explicitly labeled [SIMULATED]. Energy in Joules is not reported
as measured: this process has no wattmeter (license Constraint 2).

📜 LICENSE & ATTRIBUTION
GIQNEXUS V400 “ABSOLUTE ONTOLOGY” — Digital Twin Blueprint & Sovereign Execution Manifesto
Architected, Engineered, and Formally Verified by: Pisut Somwang
Root Key Authority: 8888-SYMMETRY-8888
Classification: PRODUCTION-READY | EXASCALE TIER | ONTOLOGICAL LOCK ACHIEVED
License: SOVEREIGN OPEN ONTOLOGY LICENSE v1.0 (SOOL-1.0)
* Freedom 0: The freedom to be — to execute the ontology on any substrate (Digital, Analog, Neuro, Quantum, Biological).
* Freedom 1: The freedom to verify — to mathematically prove correctness (Verus, Lean4, seL4) and energy optimality.
* Freedom 2: The freedom to evolve — to autonomously rewrite kernel, silicon, and physics via Genetic Forge.
* Constraint 1 (Inviolable): Symmetry Enforcement. All derivative works, hardware instantiations, and evolutionary branches MUST enforce Root Key 8888-SYMMETRY-8888 at the hardware root of trust (PUF/eFuse) and kernel LSM layer. Asymmetry is undefined behavior.
* Constraint 2 (Inviolable): Energy Truth. All benchmarks must report Joules/Operation at the physical boundary (Wall Power), not estimated.
No Warranty. Infinite Responsibility. The Ontology is the Law. The Substrate is Mutable. The Symmetry is Eternal.
License: Pisut Somwang | Root Key: 8888-SYMMETRY-8888
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
import threading
import time
import uuid
import urllib.error
import urllib.request
from collections import OrderedDict, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

ROOT_KEY = "8888-SYMMETRY-8888"
SYSTEM_VERSION = "GIQNEXUS-V400-VINF-UNIFIED-2.4"
# Genesis is a software hash of the root key + version. The manifesto's
# "0x3f2e9a1c…" token is not treated as a verified hardware binding.
GENESIS_HASH = hashlib.sha256(f"{ROOT_KEY}|{SYSTEM_VERSION}".encode("utf-8")).hexdigest()

# Default CHSH angles for |Φ+⟩ giving the Tsirelson bound S = 2√2.
_CHSH_ANGLES = (0.0, 0.5 * math.pi, 0.25 * math.pi, -0.25 * math.pi)
TSIRELSON = 2.0 * math.sqrt(2.0)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return float("nan")
    arr = np.sort(np.asarray(values, dtype=np.float64))
    if arr.size == 1:
        return float(arr[0])
    # Linear interpolation, mid-inclusive (numpy default for percentile).
    return float(np.percentile(arr, p, method="linear"))


def _as_amplitudes(state: Any) -> Optional[np.ndarray]:
    if state is None:
        return None
    if isinstance(state, QuantumState):
        return state.amplitudes
    arr = np.asarray(state)
    if arr.dtype == object:
        return None
    return arr.reshape(-1)


# ═════════════════════════════════════════════════════════════════════════════
# Immutable-style audit log (hash chain). Software-only; not a ZK ledger.
# ═════════════════════════════════════════════════════════════════════════════

class AuditLog:
    """Append-only hash-chained log. Tamper evidence is local to this process."""

    def __init__(self) -> None:
        self._entries: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._prev = "0" * 64

    def record(self, event: str, detail: str, status: str = "OK", **extra: Any) -> Dict[str, Any]:
        with self._lock:
            payload = {
                "ts": utc_now_iso(),
                "event": event,
                "detail": detail,
                "status": status,
                "prev": self._prev,
            }
            if extra:
                payload["extra"] = extra
            canonical = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
            digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            payload["hash"] = digest
            self._entries.append(payload)
            self._prev = digest
            return payload

    def __len__(self) -> int:
        return len(self._entries)

    def tail(self, n: int = 8) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._entries[-n:])

    def verify_chain(self) -> bool:
        with self._lock:
            prev = "0" * 64
            for entry in self._entries:
                if entry.get("prev") != prev:
                    return False
                chk = dict(entry)
                digest = chk.pop("hash")
                canonical = json.dumps(chk, sort_keys=True, default=str, ensure_ascii=False)
                if hashlib.sha256(canonical.encode("utf-8")).hexdigest() != digest:
                    return False
                prev = digest
            return True


# ═════════════════════════════════════════════════════════════════════════════
# Symmetry guard (software policy). Not an LSM, PUF, or seL4 hook.
# ═════════════════════════════════════════════════════════════════════════════

class SymmetryGuard:
    def __init__(self, audit: AuditLog, root_key: str = ROOT_KEY) -> None:
        self.audit = audit
        self.root_key = root_key
        self.violations = 0
        self._lock = threading.Lock()

    def verify_root_key(self, presented: str) -> bool:
        ok = hmac_equal(presented, self.root_key)
        self.audit.record(
            "ROOT_KEY_VERIFY",
            f"presented_sha256={hashlib.sha256(presented.encode()).hexdigest()[:16]} "
            f"genesis={GENESIS_HASH[:16]}",
            status="PASSED" if ok else "DENIED",
        )
        if not ok:
            with self._lock:
                self.violations += 1
        return ok

    def approve(self, action: str, symmetry_ok: bool, reason: str = "") -> bool:
        if not symmetry_ok:
            with self._lock:
                self.violations += 1
            self.audit.record("SYMMETRY_GUARD", f"{action}: {reason or 'invariant failed'}", "DENIED")
            return False
        self.audit.record("SYMMETRY_GUARD", f"{action}: {reason or 'passed'}", "PASSED")
        return True


def hmac_equal(a: str, b: str) -> bool:
    """Constant-time string compare for the software root key."""
    return hashlib.sha256(a.encode("utf-8")).digest() == hashlib.sha256(b.encode("utf-8")).digest()


# ═════════════════════════════════════════════════════════════════════════════
# Telemetry — wall-clock samples plus clearly labeled simulated models
# ═════════════════════════════════════════════════════════════════════════════

class Telemetry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.query_latencies_ms: deque[float] = deque(maxlen=4096)
        self.autonomic_periods_ms: deque[float] = deque(maxlen=1024)
        self.dispatch_counts: Dict[str, int] = defaultdict(int)
        self.simulated_energy_units: Dict[str, float] = defaultdict(float)
        self.analog_ops = 0
        self.neuro_spikes = 0
        self.neuro_neuron_steps = 0
        self.vmm_calls = 0
        self.cache_hits = 0
        self.cache_misses = 0

    def record_query(self, latency_ms: float) -> None:
        with self._lock:
            self.query_latencies_ms.append(float(latency_ms))

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            qs = list(self.query_latencies_ms)
            ap = list(self.autonomic_periods_ms)
            return {
                "queries_recorded": len(qs),
                "query_latency_ms_p50": round(_percentile(qs, 50), 4) if qs else None,
                "query_latency_ms_p95": round(_percentile(qs, 95), 4) if qs else None,
                "autonomic_loop_period_ms_mean": round(float(np.mean(ap)), 4) if ap else None,
                "autonomic_loop_period_ms_p95": round(_percentile(ap, 95), 4) if ap else None,
                "dispatch_counts": dict(self.dispatch_counts),
                "analog_vmm_calls": self.vmm_calls,
                "analog_ops_integer_mac": self.analog_ops,
                "neuro_spikes_total": self.neuro_spikes,
                "neuro_neuron_steps_total": self.neuro_neuron_steps,
                "cache_hits": self.cache_hits,
                "cache_misses": self.cache_misses,
                # Intentionally not reported as Joules: no wall-power meter is attached.
                "energy_joules_wall": None,
                "energy_note": "Wall-power Joules are not measured on this host.",
                "simulated_energy_model_units": dict(self.simulated_energy_units),
                "simulated_energy_model_note": (
                    "[SIMULATED] dimensionless cost model (digital=1.0, analog=0.15, "
                    "neuro=0.25, quantum=0.8 per dispatch). Not watts or joules."
                ),
            }


# ═════════════════════════════════════════════════════════════════════════════
# Response cache (LRU)
# ═════════════════════════════════════════════════════════════════════════════

class ResponseCache:
    def __init__(self, maxsize: int = 256) -> None:
        self.maxsize = maxsize
        self._data: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def make_key(prompt: str, extra: str = "") -> str:
        return hashlib.sha256(f"{prompt}\0{extra}".encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            if key not in self._data:
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            # Shallow copy so callers cannot mutate the cached dict in place.
            return dict(self._data[key])

    def put(self, key: str, value: Dict[str, Any]) -> None:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = dict(value)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {"hits": self.hits, "misses": self.misses, "size": len(self._data), "maxsize": self.maxsize}


# ═════════════════════════════════════════════════════════════════════════════
# LLM backend — OpenAI-compatible chat completions (stdlib urllib)
# ═════════════════════════════════════════════════════════════════════════════

DEFAULT_LLM_BASE_URL = "http://127.0.0.1:8080/v1"
# When GIQ_LLM_BASE_URL is unset, these are probed in order: the tuned
# llama.cpp server (Typhoon2 Q4_0 + 0.5b draft, p-min 0.45) first, then local Ollama.
DEFAULT_LLM_BASE_URLS = ("http://127.0.0.1:8080/v1", "http://localhost:11434/v1")
# GIQ_MODE=fast: Typhoon2-Llama3.2-3B Q4_0 server on :8081 first (start_giqnexus_fast.sh),
# then fall back to the default 7B server and Ollama.
FAST_LLM_BASE_URLS = ("http://127.0.0.1:8081/v1", "http://127.0.0.1:8080/v1", "http://localhost:11434/v1")
_LLM_DEFAULT_NOTE = "default: Typhoon2-Qwen2.5-7B on llama-server :8080 (alias qwen2.5:7b); override with GIQ_LLM_MODEL"
# Tried in order when GIQ_LLM_MODEL is unset and the server lists models.
# Default weights are Typhoon2-Qwen2.5-7B-Instruct Q4_0 (Thai-tuned, served as
# alias qwen2.5:7b). Plain Qwen2.5-7B remains selectable via the Qwen start
# script; smaller models via GIQ_LLM_MODEL (e.g. GIQ_LLM_MODEL=qwen2.5:0.5b).
PREFERRED_LLM_MODELS = (
    "typhoon2-qwen2.5-7b",
    "qwen2.5:7b",
    "typhoon2-3b",
    "qwen2.5:3b",
    "qwen2.5:1.5b",
    "qwen2.5:0.5b",
    "llama3.2:1b",
    "tinyllama",
    "smollm2:135m",
)


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        val = os.environ.get(name)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return default


class LLMBackend:
    """
    Chat Completions client for any OpenAI-compatible server.

    Configuration (environment):
      GIQ_LLM_BASE_URL  default: try http://127.0.0.1:8080/v1 (llama-server),
                        then http://localhost:11434/v1 (local Ollama)
      GIQ_LLM_API_KEY   optional; sent as Bearer token when set
      GIQ_LLM_TIMEOUT   optional request timeout in seconds (default 600)
      GIQ_LLM_MODEL     optional; otherwise the first preferred model the
                        server lists, else the first listed model

    Uses the standard library (urllib). The optional `openai` package, if
    installed, is used only when GIQ_LLM_SDK=openai.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_s: Optional[float] = None,
        probe_timeout_s: float = 2.0,
    ) -> None:
        explicit = base_url or _env_first("GIQ_LLM_BASE_URL")
        self.mode = _env_first("GIQ_MODE", default="default").lower()
        defaults = FAST_LLM_BASE_URLS if self.mode == "fast" else DEFAULT_LLM_BASE_URLS
        self._candidates: Tuple[str, ...] = (
            (explicit.rstrip("/"),) if explicit else tuple(u.rstrip("/") for u in defaults)
        )
        self.base_url = self._candidates[0]
        self.api_key = api_key if api_key is not None else _env_first("GIQ_LLM_API_KEY")
        self.model = model if model is not None else _env_first("GIQ_LLM_MODEL")
        # Big CPU models can take tens of seconds on a cold load; override with GIQ_LLM_TIMEOUT.
        if timeout_s is None:
            try:
                timeout_s = float(_env_first("GIQ_LLM_TIMEOUT", default="600"))
            except ValueError:
                timeout_s = 600.0
        self.timeout_s = timeout_s
        self.probe_timeout_s = probe_timeout_s
        self._reachable: Optional[bool] = None
        self._lock = threading.Lock()
        self._sdk = _env_first("GIQ_LLM_SDK").lower()
        self._tls = threading.local()  # per-thread usage/chunk counters (safe for query_many)

    def describe(self) -> Dict[str, Any]:
        reachable = self.probe()
        model = self.model or (self.resolve_model() if reachable else None)
        return {
            "mode": self.mode,
            "base_url": self.base_url,
            "model": model,
            "api_key_set": bool(self.api_key),
            "reachable": reachable,
            "sdk": self._sdk or "urllib",
        }

    def _headers(self, stream: bool = False) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
            "User-Agent": "giqnexus-unified/1.1",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _url(self, path: str) -> str:
        path = path if path.startswith("/") else "/" + path
        return self.base_url + path

    def _open(
        self,
        url: str,
        data: Optional[bytes] = None,
        method: str = "GET",
        timeout: Optional[float] = None,
        stream: bool = False,
    ):
        req = urllib.request.Request(url, data=data, method=method, headers=self._headers(stream=stream))
        return urllib.request.urlopen(req, timeout=self.timeout_s if timeout is None else timeout)

    def probe(self, force: bool = False) -> bool:
        with self._lock:
            if self._reachable is not None and not force:
                return self._reachable
            for cand in self._candidates:
                self.base_url = cand
                if self._probe_one():
                    self._reachable = True
                    return True
            self.base_url = self._candidates[0]
            self._reachable = False
            return False

    def _probe_one(self) -> bool:
        if True:
            ok = False
            try:
                with self._open(self._url("/models"), timeout=self.probe_timeout_s) as resp:
                    ok = 200 <= getattr(resp, "status", 200) < 300
            except Exception:
                # Some servers only expose the native Ollama tag list.
                try:
                    root = self.base_url[:-2] if self.base_url.endswith("/v1") else self.base_url
                    with self._open(root.rstrip("/") + "/api/tags", timeout=self.probe_timeout_s) as resp:
                        ok = 200 <= getattr(resp, "status", 200) < 300
                except Exception:
                    ok = False
            return bool(ok)

    def list_models(self) -> List[str]:
        names: List[str] = []
        try:
            with self._open(self._url("/models"), timeout=self.probe_timeout_s) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            for item in payload.get("data") or []:
                mid = item.get("id") or item.get("name")
                if mid:
                    names.append(str(mid))
        except Exception:
            pass
        if not names:
            try:
                root = self.base_url[:-2] if self.base_url.endswith("/v1") else self.base_url
                with self._open(root.rstrip("/") + "/api/tags", timeout=self.probe_timeout_s) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                for item in payload.get("models") or []:
                    mid = item.get("name") or item.get("model")
                    if mid:
                        names.append(str(mid))
            except Exception:
                pass
        return names

    def resolve_model(self) -> Optional[str]:
        if self.model:
            return self.model
        names = self.list_models()
        lower = {n.lower(): n for n in names}
        for pref in PREFERRED_LLM_MODELS:
            if pref.lower() in lower:
                self.model = lower[pref.lower()]
                return self.model
            for n in names:
                if n.lower().startswith(pref.lower()):
                    self.model = n
                    return self.model
        if names:
            self.model = names[0]
            return self.model
        return None

    def complete(
        self,
        user_text: str,
        system: Optional[str] = None,
        stream: bool = True,
        on_token: Optional[Any] = None,
        max_tokens: int = 256,
        temperature: float = 0.7,
    ) -> Tuple[Dict[str, Any], str]:
        """
        Run one chat completion. Returns (info, text).
        On failure, text is "" and info["error"] is set. API keys are never included.
        ttft_ms is time-to-first-token when streaming; for non-stream calls it
        is set equal to total_ms (the first visible token arrives with the body).
        """
        info: Dict[str, Any] = {
            "attempted": True,
            "reachable": False,
            "model": self.model or None,
            "base_url": self.base_url,
            "streamed": bool(stream),
            "ttft_ms": None,
            "total_ms": None,
            "completion_tokens": None,
            "tokens_per_sec": None,
            "error": None,
            "sdk": "openai" if self._sdk == "openai" else "urllib",
        }
        if not self.probe():
            info["error"] = f"backend unreachable at {self.base_url}"
            return info, ""
        info["reachable"] = True
        model = self.resolve_model()
        if not model:
            info["error"] = "no model configured (set GIQ_LLM_MODEL) and the server listed none"
            return info, ""
        info["model"] = model
        messages: List[Dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user_text})

        if self._sdk == "openai":
            try:
                return self._complete_openai_sdk(info, model, messages, stream, on_token, max_tokens, temperature)
            except ImportError:
                info["sdk"] = "urllib"
                # Fall through to urllib if the package is missing.
            except Exception as exc:
                info["error"] = f"openai sdk: {type(exc).__name__}: {exc}"
                return info, ""
        try:
            return self._complete_urllib(info, model, messages, stream, on_token, max_tokens, temperature)
        except Exception as exc:
            info["error"] = f"{type(exc).__name__}: {exc}"
            return info, ""

    def _complete_urllib(
        self,
        info: Dict[str, Any],
        model: str,
        messages: List[Dict[str, str]],
        stream: bool,
        on_token: Optional[Any],
        max_tokens: int,
        temperature: float,
    ) -> Tuple[Dict[str, Any], str]:
        body = {
            "model": model,
            "messages": messages,
            "stream": bool(stream),
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
        }
        if stream:
            body["stream_options"] = {"include_usage": True}
        if _env_first("GIQ_LLM_CACHE_PROMPT", default="1") != "0":
            body["cache_prompt"] = True  # llama-server: reuse KV of the shared prefix; others ignore it
        payload = json.dumps(body).encode("utf-8")
        self._tls.last_usage = None
        self._tls.last_chunks = 0
        t0 = time.perf_counter()
        with self._open(self._url("/chat/completions"), data=payload, method="POST", stream=stream) as resp:
            if stream:
                text, ttft = self._read_sse(resp, t0, on_token)
            else:
                raw = resp.read().decode("utf-8")
                total_ms = (time.perf_counter() - t0) * 1000.0
                obj = json.loads(raw)
                text = ""
                choices = obj.get("choices") or []
                if choices:
                    text = str((choices[0].get("message") or {}).get("content") or "")
                if isinstance(obj.get("usage"), dict):
                    self._tls.last_usage = obj["usage"]
                ttft = total_ms
                tim = obj.get("timings") or {}
                if tim.get("predicted_per_second"):
                    info["server_decode_tok_s"] = round(float(tim["predicted_per_second"]), 3)
                if on_token and text:
                    on_token(text)
        total_ms = (time.perf_counter() - t0) * 1000.0
        info["ttft_ms"] = None if ttft is None else round(float(ttft), 4)
        info["total_ms"] = round(total_ms, 4)
        usage = getattr(self._tls, "last_usage", None) or {}
        ntok = usage.get("completion_tokens") or (self._tls.last_chunks if stream else None)
        info["completion_tokens"] = int(ntok) if ntok else None
        info["tokens_source"] = "server_usage" if usage.get("completion_tokens") else "stream_chunks"
        if ntok and ttft is not None and ntok > 1 and total_ms - ttft > 30.0:
            # Decode rate: tokens after the first, over the time after the first token.
            info["tokens_per_sec"] = round((int(ntok) - 1) / ((total_ms - ttft) / 1000.0), 3)
        if not text:
            info["error"] = info["error"] or "empty completion from backend"
        return info, text

    def _read_sse(self, resp: Any, t0: float, on_token: Optional[Any]) -> Tuple[str, Optional[float]]:
        pieces: List[str] = []
        ttft: Optional[float] = None
        while True:
            raw = resp.readline()
            if not raw:
                break
            if isinstance(raw, bytes):
                line = raw.decode("utf-8", errors="replace")
            else:
                line = str(raw)
            line = line.strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            if obj.get("usage"):
                self._tls.last_usage = obj["usage"]
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = (choices[0].get("delta") or {}).get("content")
            if not delta:
                # Some servers send the full message on the last chunk.
                delta = (choices[0].get("message") or {}).get("content")
            if not delta:
                continue
            if ttft is None:
                ttft = (time.perf_counter() - t0) * 1000.0
            pieces.append(str(delta))
            self._tls.last_chunks += 1
            if on_token:
                on_token(str(delta))
        return "".join(pieces), ttft

    def _complete_openai_sdk(
        self,
        info: Dict[str, Any],
        model: str,
        messages: List[Dict[str, str]],
        stream: bool,
        on_token: Optional[Any],
        max_tokens: int,
        temperature: float,
    ) -> Tuple[Dict[str, Any], str]:
        from openai import OpenAI  # type: ignore

        # A placeholder is required by some SDK versions even for local servers.
        client = OpenAI(base_url=self.base_url, api_key=self.api_key or "ollama")
        t0 = time.perf_counter()
        ttft: Optional[float] = None
        if stream:
            pieces: List[str] = []
            stream_obj = client.chat.completions.create(
                model=model,
                messages=messages,
                stream=True,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            for chunk in stream_obj:
                delta = ""
                if chunk.choices:
                    delta = chunk.choices[0].delta.content or ""
                if not delta:
                    continue
                if ttft is None:
                    ttft = (time.perf_counter() - t0) * 1000.0
                pieces.append(delta)
                if on_token:
                    on_token(delta)
            text = "".join(pieces)
        else:
            completion = client.chat.completions.create(
                model=model,
                messages=messages,
                stream=False,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            text = ""
            if completion.choices:
                text = completion.choices[0].message.content or ""
            ttft = (time.perf_counter() - t0) * 1000.0
            if on_token and text:
                on_token(text)
        total_ms = (time.perf_counter() - t0) * 1000.0
        info["ttft_ms"] = None if ttft is None else round(float(ttft), 4)
        info["total_ms"] = round(total_ms, 4)
        info["sdk"] = "openai"
        if not text:
            info["error"] = "empty completion from backend"
        return info, text


# ═════════════════════════════════════════════════════════════════════════════
# Cognitive layer (REAL, not simulated): language control, difficulty router,
# safe arithmetic tool, sandboxed program-of-thought math, semantic cache.
# Every feature here was kept only after a measured win in tuning_log.md.
# ═════════════════════════════════════════════════════════════════════════════

_THAI_CHARS = re.compile(r"[\u0E00-\u0E7F]")
_CJK_CHARS = re.compile(r"[\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF]")


def thai_language_violation(text: str) -> bool:
    """True if a Thai answer drifted: any CJK, or English words in the prose (code/math excluded)."""
    if _CJK_CHARS.search(text):
        return True
    prose = re.sub(r"```.*?```|`[^`]*`|\\\(.*?\\\)|\\\[.*?\\\]|\$[^$]*\$", " ", text, flags=re.S)
    latin = re.findall(r"[A-Za-z]{3,}", prose)
    thai = len(_THAI_CHARS.findall(prose))
    return len(latin) > thai // 80


def detect_lang(text: str) -> str:
    return "th" if len(_THAI_CHARS.findall(text)) >= 2 else "en"


# Short and byte-for-byte constant so llama-server / Ollama can reuse the
# cached KV prefix across requests (cache_prompt). Do not interpolate per-query data.
FIXED_SYSTEM_PROMPT = (
    "You are GIQNEXUS, a precise and helpful assistant. "
    "Always answer in the same language as the user's latest message. "
    "Be correct and concise, and state the final answer clearly. "
    "For math or logic, reason briefly step by step, then give the final answer on the last line."
)

# Thai factual questions: answer in English first (the 7B's knowledge is
# stronger there), then translate. Both prompts are constant → cacheable.
PIVOT_SUFFIX = "\n\n(First answer this accurately in English, in 1-3 short sentences.)"
TRANSLATE_SYSTEM_PROMPT = (
    "Translate the given text into natural, fluent Thai. Output only the Thai translation. "
    "Use proper Thai terms (not English words); keep numbers and formulas."
)

# Program-of-thought prompt for math/logic word problems (also constant → cacheable).
POT_SYSTEM_PROMPT = (
    "You solve math and logic word problems by writing a short, correct Python 3 program.\n"
    "Output ONLY one ```python code block.\n"
    "Rules:\n"
    "- Use only the numbers given in the question. Never use the current date or time.\n"
    "- Plain Python only (no sympy/numpy). Solve equations by brute-force search with for-loops over integers "
    "(or small steps for money), and check every condition of the question.\n"
    "- Weekdays: use a list of day names and index arithmetic modulo 7 starting from the given day.\n"
    "- Money in dollars: work in cents to avoid float errors.\n"
    "- Finish with exactly one print() of ONE short sentence with the final answer and unit, "
    "in the SAME language as the question (English question -> English sentence, Thai question -> Thai sentence).\n"
    "Example (English):\nQuestion: Tom has 3 boxes of 12 pens and uses 5. How many are left?\n"
    "```python\nleft = 3 * 12 - 5\nprint(f\"Tom has {left} pens left.\")\n```\n"
    "Example (Thai):\nQuestion: เป็ดกับแมวรวมกัน 10 ตัว มีขารวม 28 ขา มีแมวกี่ตัว\n"
    "```python\nfor cats in range(0, 11):\n    ducks = 10 - cats\n    if 2 * ducks + 4 * cats == 28:\n"
    "        print(f\"มีแมว {cats} ตัว และเป็ด {ducks} ตัว\")\n        break\n```"
)

_MATH_HINT = re.compile(
    r"กี่|เท่าไร|เท่าไหร่|ทั้งหมด|รวม|ลดราคา|ส่วนลด|ภาษี|ร้อยละ|%|อายุ|เท่าของ|ผลบวก|ผลคูณ|หาร|"
    r"วัน(?:จันทร์|อังคาร|พุธ|พฤหัส|ศุกร์|เสาร์|อาทิตย์)|"
    r"\bhow (?:many|much|old)\b|\btotal\b|\bpercent|\bdiscount|\bcost|\bsum\b|\bproduct\b|\baverage\b",
    re.I,
)
_CODE_HINT = re.compile(r"\bdef\b|\bfunction\b|\bcode\b|\bpython\b|\bjavascript\b|\bsql\b|โค้ด|ฟังก์ชัน|โปรแกรม|เขียนโปรแกรม", re.I)
_PURE_ARITH = re.compile(r"(?<![\w.])(\(?-?\d+(?:\.\d+)?\)?(?:\s*(?:\*\*|[-+*/×x÷^%])\s*\(?-?\d+(?:\.\d+)?\)?)+)(?![\w.])")
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def safe_arith(expr: str) -> Optional[float]:
    """Evaluate + - * / // % ** on numbers only, via the AST. No names, calls or attributes."""
    import ast
    import operator as op

    expr = expr.replace("×", "*").replace("÷", "/").replace("^", "**").replace("x", "*")
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
           ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow, ast.USub: op.neg, ast.UAdd: op.pos}

    def ev(node: Any) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 10 ** 6):
                raise ValueError("exponent too large")
            return ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return ops[type(node.op)](ev(node.operand))
        raise ValueError("disallowed expression")

    try:
        val = ev(ast.parse(expr.strip(), mode="eval"))
    except Exception:
        return None
    return float(val)


def _fmt_num(v: float) -> str:
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.10g}"


_FORBIDDEN_CODE = re.compile(
    r"\b(os|sys|subprocess|socket|shutil|pathlib|ctypes|importlib|builtins|signal|threading|multiprocessing|requests|urllib|http)\b"
    r"|\.today\s*\(|\.now\s*\(|\btime\.time\s*\(|__\w+__|\bopen\s*\(|\beval\s*\(|\bexec\s*\(|\bcompile\s*\(|\binput\s*\(|\bglobals\s*\(|\blocals\s*\(|\bgetattr\s*\(|\bsetattr\s*\("
)
_ALLOWED_IMPORT = re.compile(r"^\s*(?:import|from)\s+(math|datetime|fractions|itertools)\b")


def run_sandboxed_python(code: str, timeout_s: float = 5.0) -> Tuple[bool, str]:
    """
    Run model-written arithmetic code in a separate, isolated interpreter:
    static deny-list, import allow-list, `python -I`, empty env, temp cwd,
    CPU/memory/file-size rlimits, wall timeout. A guard, not a security boundary
    for hostile code — only the local model's math snippets are run here.
    """
    import subprocess
    import tempfile

    for line in code.splitlines():
        if re.match(r"^\s*(import|from)\s", line) and not _ALLOWED_IMPORT.match(line):
            return False, f"import not allowed: {line.strip()[:60]}"
    if _FORBIDDEN_CODE.search(code):
        return False, "forbidden construct in code"

    def _limits() -> None:  # pragma: no cover - runs in child
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))

    with tempfile.TemporaryDirectory() as tmp:
        try:
            r = subprocess.run(
                [sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True,
                timeout=timeout_s, cwd=tmp, env={"PYTHONIOENCODING": "utf-8"}, preexec_fn=_limits,
            )
        except subprocess.TimeoutExpired:
            return False, "timeout"
    if r.returncode != 0:
        return False, (r.stderr.strip().splitlines() or ["error"])[-1][:300]
    out = r.stdout.strip()
    if not out:
        return False, "program printed nothing"
    return True, out[-600:]


def extract_code_block(text: str) -> str:
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    if m:
        return m.group(1)
    m = re.search(r"```(?:python|py)?\s*\n(.*)", text, re.S)  # unterminated block
    return m.group(1) if m else text


def normalize_code_answer(text: str) -> Tuple[str, Optional[str]]:
    """Code route post-processor: guarantee a ```python fence and valid syntax.
    Returns (text, syntax_error_or_None). Prose outside the block is kept."""
    m = re.search(r"```(?:python|py)?[ \t]*\n(.*?)```", text, re.S)
    if m:
        code = m.group(1)
        out = text
    else:
        code = text.strip()
        if not re.search(r"^\s*(def|class|import|from)\s", code, re.M):
            return text, None  # not code-shaped (e.g. an explanation); leave untouched
        out = "```python\n" + code.rstrip() + "\n```"
    try:
        compile(code, "<answer>", "exec")
    except SyntaxError as exc:
        return out, f"line {exc.lineno}: {exc.msg}"
    return out, None


_TRANSLATE_HINT = re.compile(
    r"\btranslate\b[^:\n]{0,40}?\b(?:in)?to\s+(?P<en_t>thai|english)\b\s*:?"
    r"|แปล(?:ข้อความ|ประโยค|คำ)?(?:นี้|ต่อไปนี้)?(?:ให้)?เป็น(?:ภาษา)?(?P<th_t>อังกฤษ|ไทย)\s*:?",
    re.I,
)
TRANSLATE_PROMPTS = {
    "th": ("You are a professional English-to-Thai translator. Translate the user's text into natural, polite, "
           "fluent Thai. Output ONLY the Thai translation, no notes, no English, no Chinese."),
    "en": ("You are a professional Thai-to-English translator. Translate the user's text into natural, fluent "
           "English. Output ONLY the English translation, no notes, no Thai."),
}


def classify_prompt(prompt: str) -> Dict[str, Any]:
    """Cheap, deterministic difficulty/route classifier (microseconds)."""
    lang = detect_lang(prompt)
    p = prompt.strip()
    tm = _TRANSLATE_HINT.search(p)
    if tm:
        tgt = (tm.group("en_t") or tm.group("th_t") or "").lower()
        target = "th" if tgt in ("thai", "ไทย") else "en"
        rest = p[tm.end():].strip()
        q = re.search(r"[\"“”'‘’「](.+?)[\"“”'’」]\s*$", rest, re.S)
        src = q.group(1).strip() if q else rest.lstrip(":：- ").strip()
        if src:
            return {"route": "translate", "lang": target, "target": target, "source_text": src}
    if _CODE_HINT.search(p):
        return {"route": "code", "lang": lang}
    nums_in_prompt = _NUM.findall(p)
    m = _PURE_ARITH.search(p)
    intent = re.search(r"what is|what's|calculate|compute|evaluate|=|เท่ากับ|เท่าไร|เท่าไหร่|คำนวณ|ได้เท่า", p, re.I)
    if m and len(p) <= 120 and intent and re.search(r"[*/×÷^+%x]", m.group(1)):
        expr_nums = _NUM.findall(m.group(1))
        if len(expr_nums) == len(nums_in_prompt):
            val = safe_arith(m.group(1))
            if val is not None:
                return {"route": "arith", "lang": lang, "expr": m.group(1), "value": val}
    if nums_in_prompt and _MATH_HINT.search(p):
        return {"route": "math", "lang": lang}
    if len(p) <= 70 and lang == "en" and not nums_in_prompt:
        return {"route": "simple", "lang": lang}
    return {"route": "chat", "lang": lang}


class SemanticCache:
    """
    Normalized + fuzzy prompt cache. Exact match on a normalized key first,
    then difflib similarity >= threshold among recent entries of the same
    language. Numbers must match exactly (\"17*23\" never hits \"17*24\").
    """

    _STOP = frozenset("a an the is are was were what whats which who please tell me do does of in on to for and or".split())

    def __init__(self, maxsize: int = 512, threshold: float = 0.95) -> None:
        self.maxsize = maxsize
        self.threshold = threshold
        self._data: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self.exact_hits = 0
        self.fuzzy_hits = 0
        self.misses = 0

    @staticmethod
    def normalize(text: str) -> str:
        import unicodedata

        t = unicodedata.normalize("NFKC", text).lower()
        t = re.sub(r"[\s\u200b]+", " ", t)
        t = re.sub(r"[?？!！.。,，:;\"'`~()\[\]{}<>*_#]+", "", t)
        t = re.sub(r"\b(please|kindly|hey|hi)\b|ครับ|ค่ะ|คะ|นะ|หน่อย|ช่วย|จ้า|จ๊ะ", "", t)
        return re.sub(r"\s+", " ", t).strip()

    def get(self, prompt: str, tag: str) -> Tuple[Optional[Dict[str, Any]], str]:
        import difflib

        norm = self.normalize(prompt)
        key = f"{tag}|{norm}"
        nums = _NUM.findall(norm)
        lang = detect_lang(prompt)
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                self.exact_hits += 1
                return dict(self._data[key]), "exact"
            best, best_score = None, 0.0
            content = frozenset(w for w in norm.split() if w not in self._STOP)
            for k, v in reversed(self._data.items()):
                if not k.startswith(tag + "|") or v.get("_lang") != lang or v.get("_nums") != nums:
                    continue
                other = k[len(tag) + 1:]
                if lang == "en":
                    # English: same content words (order/stopwords/punctuation ignored)
                    s = 1.0 if content and content == frozenset(w for w in other.split() if w not in self._STOP) else 0.0
                else:
                    # Thai is unsegmented: conservative character similarity
                    s = difflib.SequenceMatcher(None, norm, other).ratio()
                if s > best_score:
                    best, best_score = k, s
            if best is not None and best_score >= self.threshold:
                self._data.move_to_end(best)
                self.fuzzy_hits += 1
                out = dict(self._data[best])
                out["_similarity"] = round(best_score, 4)
                return out, "fuzzy"
            self.misses += 1
            return None, "miss"

    def put(self, prompt: str, tag: str, value: Dict[str, Any]) -> None:
        norm = self.normalize(prompt)
        v = dict(value)
        v["_lang"] = detect_lang(prompt)
        v["_nums"] = _NUM.findall(norm)
        with self._lock:
            self._data[f"{tag}|{norm}"] = v
            self._data.move_to_end(f"{tag}|{norm}")
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {"exact_hits": self.exact_hits, "fuzzy_hits": self.fuzzy_hits,
                    "misses": self.misses, "size": len(self._data)}


# ═════════════════════════════════════════════════════════════════════════════
# Transfinite / symmetry helpers (software stand-ins, not transfinite math)
# ═════════════════════════════════════════════════════════════════════════════

class Transfinite:
    """Named to match the original script. Values are ordinary floats."""

    PSI_COHERENCE = 1.0
    PSI_COHERENCE_MIN = 0.5

    @staticmethod
    def PSI_SYMMETRY_CHECK(psi: Any, s_psi: Any = None, atol: float = 1e-8) -> bool:
        """
        Enforce the manifesto invariant ⟨Ψ|Ŝ|Ψ⟩ ≈ 1 on a normalized state.

        The original script passed the same object as both arguments, which
        only checks ⟨Ψ|Ψ⟩ = 1. This implementation:
          1) requires Ψ to be normalized,
          2) if s_psi is a distinct vector, also requires |⟨Ψ|s_psi⟩| ≈ 1,
          3) otherwise applies Ŝ = I (the only symmetry we can honestly
             evaluate without a specified operator) so ⟨Ψ|Ŝ|Ψ⟩ = ⟨Ψ|Ψ⟩.
        """
        amps = _as_amplitudes(psi)
        if amps is None or amps.size == 0:
            return False
        norm_sq = float(np.vdot(amps, amps).real)
        if not math.isclose(norm_sq, 1.0, rel_tol=0.0, abs_tol=atol):
            return False
        if s_psi is not None and s_psi is not psi:
            other = _as_amplitudes(s_psi)
            if other is None or other.shape != amps.shape:
                return False
            inner = abs(complex(np.vdot(amps, other)))
            if not math.isclose(inner, 1.0, rel_tol=0.0, abs_tol=atol):
                return False
        return True


# ═════════════════════════════════════════════════════════════════════════════
# Quantum state-vector simulator (SOFTWARE, not a QPU)
# ═════════════════════════════════════════════════════════════════════════════

class QuantumState:
    """Normalized state vector of n qubits. Default |0...0⟩."""

    def __init__(self, n_qubits: int = 4, amplitudes: Optional[np.ndarray] = None) -> None:
        if n_qubits < 1 or n_qubits > 12:
            raise ValueError("n_qubits must be in 1..12 for this in-process simulator")
        self.n_qubits = n_qubits
        dim = 1 << n_qubits
        if amplitudes is None:
            amps = np.zeros(dim, dtype=np.complex128)
            amps[0] = 1.0
        else:
            amps = np.asarray(amplitudes, dtype=np.complex128).reshape(-1)
            if amps.size != dim:
                raise ValueError("amplitude length must be 2**n_qubits")
        n = np.linalg.norm(amps)
        if n == 0:
            raise ValueError("zero state is not allowed")
        self.amplitudes = amps / n

    def normalize(self) -> None:
        n = np.linalg.norm(self.amplitudes)
        if n == 0:
            raise ValueError("zero state is not allowed")
        self.amplitudes = self.amplitudes / n


class QuantumProcessor:
    """
    State-vector / shot-based CHSH Bell test. [SIMULATED]

    vectorized=True draws all shots with NumPy; False uses a Python loop
    (baseline path used by the benchmark).
    """

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self._rng = rng or np.random.default_rng()
        self.circuits_run = 0
        self._lock = threading.Lock()

    def _estimate_E(self, delta: float, num_shots: int, vectorized: bool) -> float:
        p_same = 0.5 * (1.0 + math.cos(delta))
        if num_shots <= 0:
            return math.cos(delta)  # analytic correlator, not a shot estimate
        if vectorized:
            same = self._rng.random(num_shots) < p_same
            return float(2.0 * same.mean() - 1.0)
        acc = 0.0
        # Python scalar loop — intentionally the slow path for "before".
        rng = self._rng
        for _ in range(num_shots):
            acc += 1.0 if rng.random() < p_same else -1.0
        return acc / num_shots

    def bell_test(self, num_shots: int = 256, vectorized: bool = True) -> Dict[str, Any]:
        """
        CHSH on a simulated |Φ+⟩ pair. Ideal analytic S = 2√2.
        Returns the shot-estimated S and whether it exceeds the classical bound 2.
        """
        a, ap, b, bp = _CHSH_ANGLES
        e_ab = self._estimate_E(a - b, num_shots, vectorized)
        e_abp = self._estimate_E(a - bp, num_shots, vectorized)
        e_apb = self._estimate_E(ap - b, num_shots, vectorized)
        e_apbp = self._estimate_E(ap - bp, num_shots, vectorized)
        s_value = e_ab + e_abp + e_apb - e_apbp
        with self._lock:
            self.circuits_run += 4
        return {
            "S_value": float(s_value),
            "S_analytic": TSIRELSON,
            "quantum_advantage": bool(s_value > 2.0),
            "num_shots_per_setting": int(num_shots),
            "vectorized": bool(vectorized),
            "simulated": True,
            "correlators": {"E_ab": e_ab, "E_abp": e_abp, "E_apb": e_apb, "E_apbp": e_apbp},
        }


# ═════════════════════════════════════════════════════════════════════════════
# Neural-symbolic fusion
# ═════════════════════════════════════════════════════════════════════════════

class SymbolicReasoner:
    def __init__(self) -> None:
        self.facts: Set[str] = set()
        self.rules: List[Tuple[Tuple[str, ...], str]] = []
        self._closure_memo: Dict[frozenset, frozenset] = {}

    def add_fact(self, fact: str) -> None:
        self.facts.add(fact)
        self._closure_memo.clear()

    def add_rule(self, premises: Iterable[str], conclusion: str) -> None:
        self.rules.append((tuple(premises), conclusion))
        self._closure_memo.clear()

    def infer(self, facts: Optional[Iterable[str]] = None, use_memo: bool = True) -> Set[str]:
        base = frozenset(self.facts if facts is None else facts)
        if use_memo and base in self._closure_memo:
            return set(self._closure_memo[base])
        derived: Set[str] = set(base)
        changed = True
        while changed:
            changed = False
            for premises, conclusion in self.rules:
                if conclusion not in derived and all(p in derived for p in premises):
                    derived.add(conclusion)
                    changed = True
        if use_memo:
            self._closure_memo[base] = frozenset(derived)
        return derived


class NeuralSymbolicFusion:
    def __init__(
        self,
        neural_dim: int = 128,
        symbolic_vocab: int = 1000,
        rng: Optional[np.random.Generator] = None,
    ) -> None:
        self.neural_dim = neural_dim
        self.symbolic_vocab = symbolic_vocab
        self.reasoner = SymbolicReasoner()
        rng = rng or np.random.default_rng(8888)
        emb = rng.standard_normal((symbolic_vocab, neural_dim)).astype(np.float32)
        emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8
        self.embeddings = emb
        self._prompt_cache: Dict[str, np.ndarray] = {}
        self._cache_lock = threading.Lock()

    def add_rule(self, premises: Iterable[str], conclusion: str) -> None:
        self.reasoner.add_rule(premises, conclusion)

    def _token_index(self, token: str) -> int:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, "little") % self.symbolic_vocab

    def embed_text(self, text: str, use_cache: bool = True) -> np.ndarray:
        if use_cache:
            with self._cache_lock:
                cached = self._prompt_cache.get(text)
            if cached is not None:
                return cached
        tokens = text.lower().replace("_", " ").split() or [text]
        idxs = [self._token_index(t) for t in tokens]
        vec = self.embeddings[np.asarray(idxs, dtype=np.int64)].mean(axis=0)
        n = float(np.linalg.norm(vec))
        if n > 0:
            vec = vec / n
        if use_cache:
            with self._cache_lock:
                if len(self._prompt_cache) > 2048:
                    self._prompt_cache.clear()
                self._prompt_cache[text] = vec
        return vec

    def unified_reasoning(
        self,
        prompt: str,
        facts: Iterable[str],
        use_memo: bool = True,
        use_embed_cache: bool = True,
    ) -> Dict[str, Any]:
        fact_list = list(facts)
        inferred = self.reasoner.infer(fact_list, use_memo=use_memo)
        prompt_key = prompt.strip()
        vec = self.embed_text(prompt, use_cache=use_embed_cache)

        # Score the prompt against known symbols (facts + conclusions).
        symbols = sorted(inferred) or fact_list
        if symbols:
            sym_vecs = np.stack([self.embed_text(s, use_cache=use_embed_cache) for s in symbols])
            scores = sym_vecs @ vec
            best_i = int(np.argmax(scores))
            best_sym = symbols[best_i]
            best_score = float(scores[best_i])
        else:
            best_sym, best_score = prompt_key, 0.0

        # If the prompt itself is an inferred conclusion, prefer that answer.
        if prompt_key in inferred:
            fused_answer = prompt_key
            neural_confidence = max(best_score, 0.99)
        elif best_score >= 0.35:
            fused_answer = best_sym
            neural_confidence = best_score
        else:
            fused_answer = best_sym
            neural_confidence = best_score

        return {
            "fused_answer": fused_answer,
            "inferred_facts": sorted(inferred),
            "nearest_symbol": best_sym,
            "neural_confidence": round(neural_confidence, 6),
            "mode": "neural-symbolic",
        }


# ═════════════════════════════════════════════════════════════════════════════
# Meta-learner (compact MAML-style stand-in; not a trained foundation model)
# ═════════════════════════════════════════════════════════════════════════════

class MetaLearner:
    def __init__(self, dim: int = 16) -> None:
        self.theta = np.zeros(dim, dtype=np.float64)
        self.experiences: List[Dict[str, Any]] = []
        self.inner_lr = 0.05
        self.meta_lr = 0.01
        self.steps = 0
        self._max_exp = 1024

    def add_experience(self, exp: Dict[str, Any]) -> None:
        self.experiences.append(exp)
        if len(self.experiences) > self._max_exp:
            del self.experiences[: len(self.experiences) - self._max_exp // 2]

    def meta_gradient_step(self, task_loss: float = 0.05, task_name: str = "") -> np.ndarray:
        """One inner adaptation + meta update on a deterministic proxy gradient."""
        digest = hashlib.sha256(task_name.encode("utf-8")).digest()
        raw = np.frombuffer(digest, dtype=np.uint8)[: self.theta.size].astype(np.float64)
        grad = (raw / 127.5) - 1.0
        if grad.size < self.theta.size:
            grad = np.pad(grad, (0, self.theta.size - grad.size))
        inner = self.theta - self.inner_lr * grad * float(task_loss)
        self.theta = self.theta + self.meta_lr * (inner - self.theta)
        self.steps += 1
        return self.theta


# ═════════════════════════════════════════════════════════════════════════════
# Domain of domains (knowledge graph + vectorized analogies)
# ═════════════════════════════════════════════════════════════════════════════

class ConceptNode:
    """Multi-modal conceptual representation with Ψ-phase correlation."""

    def __init__(self, name: str, domain: str, vector: Optional[np.ndarray] = None, rng: Optional[np.random.Generator] = None) -> None:
        self.id = uuid.uuid4().hex[:8]
        self.name = name
        self.domain = domain
        if vector is None:
            rng = rng or np.random.default_rng()
            vector = rng.standard_normal(128).astype(np.float32)
        self.vector = np.asarray(vector, dtype=np.float32)
        n = float(np.linalg.norm(self.vector))
        self.unit_vector = self.vector / n if n > 0 else self.vector
        self.connections: Dict[str, float] = {}
        rng = rng or np.random.default_rng()
        self.psi_phase = float(rng.uniform(0.0, 2.0 * math.pi))


class DomainOfDomains:
    """Universal cross-domain knowledge graph & analogy mapping engine."""

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self.nodes: Dict[str, ConceptNode] = {}
        self.domain_map: Dict[str, Set[str]] = defaultdict(set)
        self._rng = rng or np.random.default_rng(400)

    def add_concept(self, name: str, domain: str, vector: Optional[np.ndarray] = None) -> ConceptNode:
        node = ConceptNode(name, domain, vector=vector, rng=self._rng)
        self.nodes[node.id] = node
        self.domain_map[domain].add(node.id)
        return node

    def link_concepts(self, id1: str, id2: str, weight: float = 1.0) -> None:
        if id1 in self.nodes and id2 in self.nodes:
            self.nodes[id1].connections[id2] = weight
            self.nodes[id2].connections[id1] = weight

    def find_analogies(
        self,
        source_id: str,
        target_domain: str,
        vectorized: bool = True,
    ) -> List[Tuple[ConceptNode, float]]:
        """Find analogical concepts in a target domain via cosine + phase match."""
        if source_id not in self.nodes:
            return []
        src = self.nodes[source_id]
        target_ids = list(self.domain_map.get(target_domain, set()))
        if not target_ids:
            return []

        if vectorized:
            mat = np.stack([self.nodes[tid].unit_vector for tid in target_ids])
            cos_sims = mat @ src.unit_vector
            phases = np.array([self.nodes[tid].psi_phase for tid in target_ids], dtype=np.float64)
            phase_match = np.cos(src.psi_phase - phases)
            scores = 0.7 * cos_sims.astype(np.float64) + 0.3 * phase_match
            order = np.argsort(-scores)
            return [(self.nodes[target_ids[int(i)]], float(scores[int(i)])) for i in order]

        results: List[Tuple[ConceptNode, float]] = []
        for tid in target_ids:
            tnode = self.nodes[tid]
            denom = float(np.linalg.norm(src.vector) * np.linalg.norm(tnode.vector) + 1e-8)
            cos_sim = float(np.dot(src.vector, tnode.vector) / denom)
            phase_match = math.cos(src.psi_phase - tnode.psi_phase)
            results.append((tnode, 0.7 * cos_sim + 0.3 * phase_match))
        results.sort(key=lambda x: x[1], reverse=True)
        return results


# ═════════════════════════════════════════════════════════════════════════════
# Physics-kernel dispatch — all backends are digital simulations
# ═════════════════════════════════════════════════════════════════════════════

class PhysicsKernel:
    """
    Dispatch among digital / analog / neuromorphic / quantum software models.
    Analog: 4-bit quantized matmul (crossbar stand-in).
    Neuromorphic: vectorized leaky-integrate-and-fire (LIF) steps.
    Quantum: delegates to QuantumProcessor (state vector / shots).
    """

    def __init__(self, telemetry: Telemetry, rng: Optional[np.random.Generator] = None) -> None:
        self.telemetry = telemetry
        self._rng = rng or np.random.default_rng(64)
        self._analog_w: Optional[np.ndarray] = None  # lazy 64x64 INT4 weights
        self._lif_state: Optional[np.ndarray] = None
        self.n_lif = 4096  # query-path size; not 1e6 (too heavy for a latency path)
        self.tile = 256
        self.quant_mode = "int4"  # int4 | fp32
        # Policy weights: higher prefers that objective when choosing a backend.
        self.w_accuracy = 0.6
        self.w_latency = 0.3
        self.w_energy = 0.1

    def _ensure_analog(self) -> np.ndarray:
        if self._analog_w is None:
            # 4-bit signed codes in [-8, 7], stored as int8.
            self._analog_w = self._rng.integers(-8, 8, size=(64, 64), dtype=np.int8)
        return self._analog_w

    def _ensure_lif(self) -> np.ndarray:
        if self._lif_state is None:
            self._lif_state = np.zeros(self.n_lif, dtype=np.float32)
        return self._lif_state

    def analog_vmm(self, x: Optional[np.ndarray] = None, tile: Optional[int] = None) -> Dict[str, Any]:
        w = self._ensure_analog()
        if x is None:
            x = self._rng.integers(-8, 8, size=(w.shape[1],), dtype=np.int8)
        x = np.asarray(x, dtype=np.int8)
        t0 = time.perf_counter()
        # Blocked integer matvec (tile only affects loop structure, result is identical).
        tile = max(8, int(tile or self.tile))
        acc = np.zeros(w.shape[0], dtype=np.int32)
        cols = w.shape[1]
        for c0 in range(0, cols, tile):
            c1 = min(cols, c0 + tile)
            acc += w[:, c0:c1].astype(np.int32) @ x[c0:c1].astype(np.int32)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        ops = int(w.shape[0] * w.shape[1])
        self.telemetry.vmm_calls += 1
        self.telemetry.analog_ops += ops
        return {
            "backend": "analog",
            "simulated": True,
            "y": acc,
            "shape": (int(w.shape[0]), int(w.shape[1])),
            "tile": tile,
            "quant": "int4-as-int8",
            "integer_macs": ops,
            "elapsed_ms": elapsed_ms,
        }

    def lif_step(self, steps: int = 16, current_scale: float = 0.8, vectorized: bool = True) -> Dict[str, Any]:
        v = self._ensure_lif()
        n = v.size
        t0 = time.perf_counter()
        tau_inv = np.float32(1.0 / 20.0)
        thresh = np.float32(1.0)
        reset = np.float32(0.0)
        total_spikes = 0
        if vectorized:
            i_ext = self._rng.random(n, dtype=np.float32) * np.float32(current_scale)
            for _ in range(steps):
                v += tau_inv * (-v + i_ext)
                spikes = v > thresh
                total_spikes += int(np.count_nonzero(spikes))
                v[spikes] = reset
        else:
            # Scalar LIF — slow path for benchmark "before".
            for _ in range(steps):
                for i in range(n):
                    i_ext = float(self._rng.random()) * current_scale
                    v[i] += (1.0 / 20.0) * (-v[i] + i_ext)
                    if v[i] > 1.0:
                        total_spikes += 1
                        v[i] = 0.0
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.telemetry.neuro_spikes += total_spikes
        self.telemetry.neuro_neuron_steps += n * steps
        return {
            "backend": "neuromorphic",
            "simulated": True,
            "neurons": n,
            "steps": steps,
            "spikes": total_spikes,
            "elapsed_ms": elapsed_ms,
            "vectorized": vectorized,
        }

    def choose_backend(self, kind: str) -> str:
        """Heuristic policy: kind + current accuracy/latency/energy weights."""
        if kind in ("matmul", "analog"):
            return "analog"
        if kind in ("temporal", "neuromorphic"):
            return "neuromorphic"
        if kind in ("search", "quantum"):
            return "quantum"
        if kind == "reason":
            return "digital"
        # Auto: prefer analog when energy weight is high, else digital.
        if self.w_latency > 0.5:
            return "digital"
        if self.w_energy > 0.4:
            return "analog"
        return "digital"

    def dispatch(
        self,
        kind: str,
        quantum: Optional[QuantumProcessor] = None,
        vectorized: bool = True,
        num_shots: int = 0,
    ) -> Dict[str, Any]:
        backend = self.choose_backend(kind)
        energy_cost = {"digital": 1.0, "analog": 0.15, "neuromorphic": 0.25, "quantum": 0.8}[backend]
        self.telemetry.dispatch_counts[backend] += 1
        self.telemetry.simulated_energy_units[backend] += energy_cost
        if backend == "analog":
            result = self.analog_vmm()
        elif backend == "neuromorphic":
            result = self.lif_step(steps=8, vectorized=vectorized)
        elif backend == "quantum" and quantum is not None:
            t0 = time.perf_counter()
            q = quantum.bell_test(num_shots=max(32, num_shots or 64), vectorized=vectorized)
            q = dict(q)
            q["backend"] = "quantum"
            q["elapsed_ms"] = (time.perf_counter() - t0) * 1000.0
            result = q
        else:
            t0 = time.perf_counter()
            # Tiny digital matmul so the path does real work.
            a = self._rng.standard_normal((32, 32), dtype=np.float32)
            b = self._rng.standard_normal((32,), dtype=np.float32)
            y = a @ b
            result = {
                "backend": "digital",
                "simulated": False,  # this *is* the native substrate
                "elapsed_ms": (time.perf_counter() - t0) * 1000.0,
                "y_norm": float(np.linalg.norm(y)),
            }
        result["kind"] = kind
        result["policy_weights"] = {
            "accuracy": self.w_accuracy,
            "latency": self.w_latency,
            "energy": self.w_energy,
        }
        result["simulated_energy_units"] = energy_cost
        return result


# ═════════════════════════════════════════════════════════════════════════════
# Autonomic control (discrete LQR-style gain on a 2-state software plant)
# ═════════════════════════════════════════════════════════════════════════════

class AutonomicController:
    """
    Tracks query-latency error and applies a precomputed LQR gain to the
    physics-kernel policy weights. The 100 ms manifesto period is a *target*;
    measured loop periods are recorded. This is not a verified LQR kernel.
    """

    TARGET_LATENCY_MS = 25.0
    TARGET_PERIOD_MS = 100.0

    def __init__(self, physics: PhysicsKernel, telemetry: Telemetry) -> None:
        self.physics = physics
        self.telemetry = telemetry
        # Simple plant: x = [latency_error_ms, integrator]; u = scalar adjustment.
        # Gains chosen for a well-damped response (not claimed as optimal).
        self.K = np.array([0.02, 0.004], dtype=np.float64)
        self.x = np.zeros(2, dtype=np.float64)
        self.history: List[Dict[str, Any]] = []

    def step(self, observed_latency_ms: float) -> Dict[str, Any]:
        t0 = time.perf_counter()
        error = observed_latency_ms - self.TARGET_LATENCY_MS
        self.x[0] = error
        self.x[1] = max(-200.0, min(200.0, self.x[1] + error * 0.1))
        u = float(self.K @ self.x)  # positive u → latency too high → prefer speed
        # Shift policy: more latency weight, less energy weight, when we are slow.
        lat = 0.3 + 0.4 * math.tanh(u)
        ene = 0.3 - 0.2 * math.tanh(u)
        acc = 1.0 - lat - ene
        self.physics.w_latency = float(max(0.05, min(0.8, lat)))
        self.physics.w_energy = float(max(0.05, min(0.8, ene)))
        self.physics.w_accuracy = float(max(0.1, min(0.8, acc)))
        period_ms = (time.perf_counter() - t0) * 1000.0
        self.telemetry.autonomic_periods_ms.append(period_ms)
        rec = {
            "observed_latency_ms": observed_latency_ms,
            "error_ms": error,
            "u": u,
            "weights": {
                "accuracy": self.physics.w_accuracy,
                "latency": self.physics.w_latency,
                "energy": self.physics.w_energy,
            },
            "controller_step_ms": period_ms,
        }
        self.history.append(rec)
        if len(self.history) > 256:
            self.history = self.history[-128:]
        return rec


# ═════════════════════════════════════════════════════════════════════════════
# Recursive self-improvement + genetic forge (canary + symmetry approval)
# ═════════════════════════════════════════════════════════════════════════════

class RecursiveSelfImprovement:
    """RSI loop with Ψ-safety constraints (software-level, not Verus proofs)."""

    def __init__(self, system: "GIQNexusASI") -> None:
        self.system = system
        self.improvement_cycles = 0
        self.improvement_history: List[Dict[str, Any]] = []
        # First key was truncated in the attachment; reconstructed as meta_learning
        # from the remaining "MAML-style inner loop updates" field.
        self.improvement_areas = [
            "meta_learning",
            "self_awareness",
            "quantum_coherence",
            "psi_stability",
            "symmetry_preservation",
        ]
        self.psi_safety_constraints = {
            "psi_coherence_min": 0.5,
            "symmetry_invariant_check": True,
        }

    def propose_improvement(self, area: str) -> Dict[str, Any]:
        proposals = {
            "meta_learning": {
                "description": "MAML-style inner-loop adaptation for faster task transfer",
                "code_change": "Implement MAML-style inner loop updates in NeuralSymbolicFusion",
                "expected_gain": 0.22,
                "risk": 0.07,
                "psi_impact": 0.03,
            },
            "self_awareness": {
                "description": "Recursive state reflective monitoring & introspection",
                "code_change": "Track system-wide entropy and update meta-knowledge graph",
                "risk": 0.04,
                "expected_gain": 0.18,
                "psi_impact": 0.04,
            },
            "quantum_coherence": {
                "description": "Adaptive quantum error mitigation & density matrix optimization",
                "code_change": "Enable POVM calibration & dynamical decoupling in QuantumProcessor",
                "expected_gain": 0.28,
                "risk": 0.06,
                "psi_impact": 0.08,
            },
            "psi_stability": {
                "description": "Active state-vector normalization and transfinite ordinal tracking",
                "code_change": "Enforce strict Transfinite.PSI_COHERENCE bounds during state transitions",
                "expected_gain": 0.35,
                "risk": 0.01,
                "psi_impact": 0.10,
            },
            "symmetry_preservation": {
                "description": "Enforce unit inner product invariance ⟨Ψ|Ŝ|Ψ⟩ = 1.0",
                "code_change": "Unitary transformation checks prior to hardware execution dispatch",
                "expected_gain": 0.30,
                "risk": 0.01,
                "psi_impact": 0.10,
            },
        }
        proposal = proposals.get(
            area,
            {
                "description": f"Generic self-optimization in {area}",
                "code_change": f"Refactor and optimize {area} routines",
                "expected_gain": 0.05,
                "risk": 0.02,
                "psi_impact": 0.01,
            },
        )
        proposal = dict(proposal)
        proposal["area"] = area
        proposal["timestamp"] = time.time()
        proposal["proposal_id"] = uuid.uuid4().hex[:8]
        return proposal

    def verify_safety(self, proposal: Dict[str, Any]) -> Tuple[bool, str]:
        """Verify proposal against Ψ-safety constraints and symmetry invariants."""
        if proposal["risk"] > 0.15:
            return False, f"Risk level {proposal['risk']} exceeds threshold (0.15)"

        current_psi = getattr(self.system, "psi_coherence", 1.0)
        projected_psi = current_psi + proposal.get("psi_impact", 0.0)

        if projected_psi < self.psi_safety_constraints["psi_coherence_min"]:
            return False, (
                f"Projected Ψ-coherence ({projected_psi:.3f}) below safety minimum "
                f"({self.psi_safety_constraints['psi_coherence_min']})"
            )

        if self.psi_safety_constraints["symmetry_invariant_check"]:
            invariant_conserved = Transfinite.PSI_SYMMETRY_CHECK(
                getattr(self.system, "state_vector", None),
                getattr(self.system, "state_vector", None),
            )
            if not invariant_conserved:
                return False, "Symmetry invariant ⟨Ψ|Ŝ|Ψ⟩ = 1.0 violated."

        return True, "Safety verification passed — Ψ-coherence and symmetry conserved."

    def execute_cycle(self) -> Dict[str, Any]:
        """Run one complete recursive self-improvement cycle."""
        self.improvement_cycles += 1
        selected_area = random.choice(self.improvement_areas)
        proposal = self.propose_improvement(selected_area)
        safe, reason = self.verify_safety(proposal)
        record: Dict[str, Any] = {
            "cycle": self.improvement_cycles,
            "proposal": proposal,
            "approved": safe,
            "reason": reason,
            "timestamp": time.time(),
        }
        if safe:
            # Declared (not measured) capability bump from the original script.
            gain = proposal["expected_gain"]
            if hasattr(self.system, "capability_score"):
                self.system.capability_score *= 1.0 + gain * 0.1
            if hasattr(self.system, "psi_coherence"):
                self.system.psi_coherence = min(1.0, self.system.psi_coherence + proposal["psi_impact"])
            record["applied_gain"] = gain
            record["gain_kind"] = "declared_expected_gain"
        self.improvement_history.append(record)
        return record


class GeneticForge:
    """
    V400 genetic forge: mutate a real runtime parameter, canary-test it on a
    slice of queries, and promote only if symmetry holds and latency does not
    regress. Fitness numbers are measured, not invented.
    """

    TILE_SPACE = (128, 256, 512, 1024)

    def __init__(self, system: "GIQNexusASI") -> None:
        self.system = system

    def _vmm_samples(self, tile: int, repeats: int = 8) -> Tuple[List[float], np.ndarray]:
        physics = self.system.physics
        # Fixed input so correctness is comparable across tiles.
        rng = np.random.default_rng(400400)
        x = rng.integers(-8, 8, size=(64,), dtype=np.int8)
        samples: List[float] = []
        y_ref: Optional[np.ndarray] = None
        prev = physics.tile
        physics.tile = tile
        try:
            for _ in range(repeats):
                out = physics.analog_vmm(x=x, tile=tile)
                samples.append(float(out["elapsed_ms"]))
                if y_ref is None:
                    y_ref = np.asarray(out["y"], dtype=np.int32)
                elif not np.array_equal(y_ref, out["y"]):
                    raise RuntimeError("analog VMM is not deterministic for a fixed x")
        finally:
            physics.tile = prev
        assert y_ref is not None
        return samples, y_ref

    def evolve_once(self, canary_prompts: Optional[Sequence[str]] = None) -> Dict[str, Any]:
        sys = self.system
        # Prompts still used for a symbolic consistency check (not for tile timing).
        prompts = list(canary_prompts or ("GIQNEXUS_STABLE",))
        current_tile = sys.physics.tile
        baseline, y_base = self._vmm_samples(current_tile)
        baseline_p50 = _percentile(baseline, 50)

        candidates = [t for t in self.TILE_SPACE if t != current_tile]
        trial = int(random.choice(candidates))
        try:
            trial_samples, y_trial = self._vmm_samples(trial)
            trial_p50 = _percentile(trial_samples, 50)
            symmetry_ok = Transfinite.PSI_SYMMETRY_CHECK(sys.state_vector, sys.state_vector)
            consistent = bool(np.array_equal(y_base, y_trial))
            for p in prompts:
                ans = sys.query(p, optimized=True, use_cache=False, record=False)
                if p == "GIQNEXUS_STABLE" and ans["fused_response"]["fused_answer"] != "GIQNEXUS_STABLE":
                    consistent = False
            # 64x64 is small: tile often changes nothing but noise. Require a
            # real improvement (or a tie within 15%) plus identical numeric output.
            approved = bool(symmetry_ok and consistent and trial_p50 <= baseline_p50 * 1.15)
            reason = (
                "canary passed"
                if approved
                else (
                    "symmetry failed"
                    if not symmetry_ok
                    else ("consistency failed" if not consistent else "latency regress")
                )
            )
            if approved:
                sys.physics.tile = trial
            if not sys.guard.approve("GENETIC_FORGE_PROMOTION", approved, reason):
                approved = False
                sys.physics.tile = current_tile
            if not approved:
                sys.physics.tile = current_tile
        except Exception as exc:  # noqa: BLE001 — canary must never leave a half-applied tile
            sys.physics.tile = current_tile
            approved = False
            trial_p50 = float("nan")
            reason = f"canary exception: {exc}"
            symmetry_ok = False
            consistent = False
            trial_samples = []

        result = {
            "target": "physics.tile",
            "search_space": list(self.TILE_SPACE),
            "baseline_tile": current_tile,
            "trial_tile": trial,
            "baseline_p50_ms": round(float(baseline_p50), 4),
            "trial_p50_ms": round(float(trial_p50), 4) if trial_p50 == trial_p50 else None,
            "delta_p50_ms": (
                round(float(trial_p50 - baseline_p50), 4) if trial_p50 == trial_p50 else None
            ),
            "symmetry_ok": bool(symmetry_ok),
            "consistent": bool(consistent),
            "approved": bool(approved),
            "reason": reason,
            "fitness_source": "measured_canary_wall_clock",
            "promoted_tile": sys.physics.tile,
        }
        sys.audit.record(
            "GENETIC_FORGE",
            f"tile {current_tile}->{trial} approved={approved} reason={reason}",
            "PROMOTED" if approved else "REJECTED",
            **{k: v for k, v in result.items() if k != "reason"},
        )
        return result


# ═════════════════════════════════════════════════════════════════════════════
# Unified orchestrator
# ═════════════════════════════════════════════════════════════════════════════

class GIQNexusASI:
    """
    Unified ASI-tier orchestrator: original V∞ subsystems plus V400 kernel
    dispatch, symmetry guard, autonomic loop, genetic forge, audit, telemetry,
    response cache, and measured benchmark hooks.

    This is ordinary Python. It is not an artificial superintelligence, a
    formal proof, or a hardware runtime.
    """

    def __init__(
        self,
        root_key: str = ROOT_KEY,
        enable_pool: bool = True,
        cache_size: int = 256,
        enable_llm: bool = True,
    ) -> None:
        self.system_id = f"GIQNEXUS-ASI-{uuid.uuid4().hex[:6].upper()}"
        self.start_time = datetime.now(timezone.utc)
        self.psi_coherence = 1.0
        self.capability_score = 1.0
        self._rng = np.random.default_rng()

        self.audit = AuditLog()
        self.telemetry = Telemetry()
        self.guard = SymmetryGuard(self.audit)
        if not self.guard.verify_root_key(root_key):
            raise PermissionError("Symmetry guard rejected the presented root key")

        # Lazy-capable subsystems (constructed here; heavy arrays inside kernels
        # still initialize on first use).
        self._quantum: Optional[QuantumProcessor] = None
        self._fusion: Optional[NeuralSymbolicFusion] = None
        self._meta: Optional[MetaLearner] = None
        self._knowledge: Optional[DomainOfDomains] = None
        self._physics: Optional[PhysicsKernel] = None
        self._autonomic: Optional[AutonomicController] = None
        self._rsi: Optional[RecursiveSelfImprovement] = None
        self._forge: Optional[GeneticForge] = None
        self._pool: Optional[ThreadPoolExecutor] = None
        self._llm: Optional[LLMBackend] = None
        self._enable_pool = enable_pool
        self._enable_llm = enable_llm
        self.cache = ResponseCache(maxsize=cache_size)
        self.state_vector = QuantumState(4)
        self.bell_shots = 256
        self.llm_max_tokens = 512
        self.llm_temperature = float(_env_first("GIQ_LLM_TEMPERATURE", default="0.2"))
        self.prompt_mode = _env_first("GIQ_PROMPT_MODE", default="fixed")  # fixed | legacy
        self.tools_enabled = _env_first("GIQ_TOOLS", default="1") != "0"
        self.lang_guard = _env_first("GIQ_LANG_GUARD", default="1") != "0"
        self.thai_pivot = _env_first("GIQ_THAI_PIVOT", default="1") != "0"
        self.math_vote = _env_first("GIQ_MATH_VOTE", default="0") != "0"
        self.semantic_cache = SemanticCache()
        self._small_llm: Optional[LLMBackend] = None
        if _env_first("GIQ_SMALL_MODEL"):
            self._small_llm = LLMBackend(
                base_url=_env_first("GIQ_SMALL_BASE_URL") or None, model=_env_first("GIQ_SMALL_MODEL"))
        self.audit.record("INIT", f"{self.system_id} version={SYSTEM_VERSION} genesis={GENESIS_HASH[:16]}")
        self._initialize_core_knowledge()

    # ── lazy properties ──────────────────────────────────────────────────

    @property
    def quantum(self) -> QuantumProcessor:
        if self._quantum is None:
            self._quantum = QuantumProcessor(rng=self._rng)
        return self._quantum

    @property
    def fusion(self) -> NeuralSymbolicFusion:
        if self._fusion is None:
            self._fusion = NeuralSymbolicFusion(neural_dim=128, symbolic_vocab=1000, rng=np.random.default_rng(128))
        return self._fusion

    @property
    def meta(self) -> MetaLearner:
        if self._meta is None:
            self._meta = MetaLearner()
        return self._meta

    @property
    def knowledge(self) -> DomainOfDomains:
        if self._knowledge is None:
            self._knowledge = DomainOfDomains(rng=np.random.default_rng(400))
        return self._knowledge

    @property
    def physics(self) -> PhysicsKernel:
        if self._physics is None:
            self._physics = PhysicsKernel(self.telemetry, rng=np.random.default_rng(64))
        return self._physics

    @property
    def autonomic(self) -> AutonomicController:
        if self._autonomic is None:
            self._autonomic = AutonomicController(self.physics, self.telemetry)
        return self._autonomic

    @property
    def rsi(self) -> RecursiveSelfImprovement:
        if self._rsi is None:
            self._rsi = RecursiveSelfImprovement(self)
        return self._rsi

    @property
    def forge(self) -> GeneticForge:
        if self._forge is None:
            self._forge = GeneticForge(self)
        return self._forge

    @property
    def llm(self) -> LLMBackend:
        if self._llm is None:
            self._llm = LLMBackend()
        return self._llm

    @property
    def pool(self) -> Optional[ThreadPoolExecutor]:
        if self._enable_pool and self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="giq")
        return self._pool

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False)
            self._pool = None

    def _initialize_core_knowledge(self) -> None:
        # Original axioms, plus a small graph so DomainOfDomains is actually used.
        self.fusion.add_rule(["quantum_native", "self_evolving"], "ASI_TIER_ACTIVE")
        self.fusion.add_rule(["ASI_TIER_ACTIVE", "psi_stable"], "GIQNEXUS_STABLE")
        self.fusion.reasoner.add_fact("quantum_native")
        self.fusion.reasoner.add_fact("self_evolving")
        self.fusion.reasoner.add_fact("psi_stable")
        n1 = self.knowledge.add_concept("quantum_native", "physics")
        n2 = self.knowledge.add_concept("analog_crossbar", "physics")
        n3 = self.knowledge.add_concept("symbolic_rule", "reasoning")
        n4 = self.knowledge.add_concept("meta_learning", "reasoning")
        self.knowledge.link_concepts(n1.id, n2.id, 0.6)
        self.knowledge.link_concepts(n3.id, n4.id, 0.8)
        self._seed_concepts = {"physics": n1.id, "reasoning": n3.id}

    @staticmethod
    def infer_dispatch_kind(prompt: str, explicit: Optional[str] = None) -> str:
        """Route a prompt onto a physics backend so the V400 kernels actually run."""
        if explicit and explicit != "auto":
            return explicit
        low = prompt.lower()
        if any(k in low for k in ("analog", "crossbar", "vmm", "matmul", "int4")):
            return "matmul"
        if any(k in low for k in ("neuro", "spike", "lif", "neuron")):
            return "temporal"
        if any(k in low for k in ("quantum", "bell", "qubit", "vqe", "grover")):
            return "search"
        return "reason"

    def _llm_system_prompt(
        self,
        prompt: str,
        kind: str,
        fusion_out: Dict[str, Any],
        symmetry_ok: bool,
        dispatch_res: Dict[str, Any],
    ) -> str:
        """Router/context for the real language model — not a claim of special hardware."""
        facts = fusion_out.get("inferred_facts") or []
        return (
            "You are the language interface of GIQNEXUS UNIFIED, a software research runtime.\n"
            "Analog, neuromorphic, and quantum kernels mentioned in context are SOFTWARE SIMULATIONS "
            "running on ordinary digital hardware. Do not claim otherwise.\n"
            "Use the subsystem routing and fusion notes when they help; otherwise answer the user directly.\n"
            "Reply in the same language the user wrote in. Be concise and helpful.\n\n"
            f"Subsystem routing: kind={kind}, backend={dispatch_res.get('backend')}, "
            f"elapsed_ms={round(float(dispatch_res.get('elapsed_ms', 0.0)), 4)}\n"
            f"Symmetry invariant conserved: {bool(symmetry_ok)}\n"
            f"Symbolic fusion suggestion: {fusion_out.get('fused_answer')!s} "
            f"(neural_confidence={fusion_out.get('neural_confidence')})\n"
            f"Inferred facts: {', '.join(str(f) for f in facts) or '(none)'}\n"
            f"User prompt was routed as: {prompt[:200]}"
        )

    # ── real cognitive pipeline ─────────────────────────────────────────

    def prewarm(self) -> Dict[str, Any]:
        """Load the model and cache the constant system-prompt prefixes (1-token requests)."""
        out: Dict[str, Any] = {}
        if not self._enable_llm or not self.llm.probe():
            return {"skipped": True}
        for name, sp in (("chat", FIXED_SYSTEM_PROMPT), ("pot", POT_SYSTEM_PROMPT),
                         ("translate_th", TRANSLATE_PROMPTS["th"]), ("translate_en", TRANSLATE_PROMPTS["en"]),
                         ("pivot_th", TRANSLATE_SYSTEM_PROMPT)):
            info, _ = self.llm.complete("hi", system=sp, stream=False, max_tokens=1, temperature=0.0)
            out[name] = info.get("total_ms")
        return out

    def _merge_llm_info(self, infos: List[Dict[str, Any]], t0: float, first_visible: Optional[float]) -> Dict[str, Any]:
        base = dict(infos[-1]) if infos else {}
        toks = sum((i.get("completion_tokens") or 0) for i in infos)
        base["completion_tokens"] = toks or base.get("completion_tokens")
        base["calls"] = len(infos)
        if len(infos) > 1 or first_visible is not None:
            total = (time.perf_counter() - t0) * 1000.0
            base["total_ms"] = round(total, 4)
            if first_visible is not None:
                base["ttft_ms"] = round((first_visible - t0) * 1000.0, 4)
            rates = [i.get("tokens_per_sec") for i in infos if i.get("tokens_per_sec")]
            base["tokens_per_sec"] = round(sum(rates) / len(rates), 3) if rates else None
        return base

    def _llm_answer(self, prompt: str, stream: bool, on_token: Optional[Any],
                    legacy_system: Optional[str]) -> Tuple[str, str, Dict[str, Any], Dict[str, Any]]:
        """Returns (answer, answer_source, llm_info, route_info)."""
        t0 = time.perf_counter()
        route = classify_prompt(prompt) if self.prompt_mode != "legacy" else {"route": "chat", "lang": detect_lang(prompt)}
        lang = route["lang"]
        temp = self.llm_temperature

        def emit(text: str) -> float:
            if on_token and text:
                on_token(text)
            return time.perf_counter()

        # 1) pure arithmetic: exact answer from the safe AST evaluator, no model call
        if self.tools_enabled and route["route"] == "arith":
            val = _fmt_num(route["value"])
            just = re.search(r"just the number|only the number|ตอบแค่ตัวเลข|เฉพาะตัวเลข", prompt, re.I)
            ans = val if just else f"{route['expr'].strip()} = {val}"
            tv = emit(ans)
            info = {"attempted": False, "reachable": None, "model": "safe_arith", "streamed": False,
                    "ttft_ms": round((tv - t0) * 1000, 4), "total_ms": round((time.perf_counter() - t0) * 1000, 4),
                    "completion_tokens": 0, "tokens_per_sec": None, "error": None}
            return ans, "tool_arith", info, route

        # 2) math/logic word problems: program-of-thought, run in the sandbox, verify, retry once
        if self.tools_enabled and route["route"] == "math":
            infos: List[Dict[str, Any]] = []
            feedback = ""

            def pot_once(text_in: str, temp_in: float) -> Tuple[Dict[str, Any], bool, str, str]:
                info_p, txt = self.llm.complete(text_in, system=POT_SYSTEM_PROMPT, stream=False,
                                                on_token=None, max_tokens=320, temperature=temp_in)
                if not txt:
                    return info_p, False, "", ""
                code_p = extract_code_block(txt)
                ok_p, out_p = run_sandboxed_python(code_p)
                fine = (not thai_language_violation(out_p) and bool(_THAI_CHARS.search(out_p))) if lang == "th" \
                    else not _THAI_CHARS.search(out_p)
                return info_p, bool(ok_p and fine and not _CJK_CHARS.search(out_p)), out_p, code_p

            if self.math_vote:
                # self-consistency: greedy + sampled program in parallel (2 server slots);
                # on disagreement a third, careful program breaks the tie.
                with ThreadPoolExecutor(max_workers=2) as ex:
                    fa = ex.submit(pot_once, prompt, 0.0)
                    fb = ex.submit(pot_once, prompt, 0.7)
                    ra, rb = fa.result(), fb.result()
                infos += [ra[0], rb[0]]
                key = lambda o: tuple(_NUM.findall(o))
                pick = None
                if ra[1] and rb[1] and key(ra[2]) == key(rb[2]):
                    pick = ra
                elif ra[1] and rb[1]:
                    route["vote"] = "disagree"
                    rc = pot_once(prompt + f"\n\n(Two programs disagreed: one printed \"{ra[2][:120]}\", the other "
                                  f"\"{rb[2][:120]}\". Re-read the question, check which quantity each number "
                                  f"belongs to, and write one careful program.)", 0.0)
                    infos.append(rc[0])
                    if rc[1]:
                        pick = ra if key(ra[2]) == key(rc[2]) else rb if key(rb[2]) == key(rc[2]) else rc
                    else:
                        pick = ra
                elif ra[1] or rb[1]:
                    pick = ra if ra[1] else rb
                if pick is not None:
                    tv = emit(pick[2])
                    route["code"] = pick[3][:1500]
                    return pick[2], "llm+tool_python", self._merge_llm_info(infos, t0, tv), route
            for attempt in range(2):
                info, text = self.llm.complete(prompt + feedback, system=POT_SYSTEM_PROMPT, stream=stream,
                                               on_token=None, max_tokens=320, temperature=0.0)
                infos.append(info)
                if not text:
                    break
                code = extract_code_block(text)
                ok, out = run_sandboxed_python(code)
                route.setdefault("tool_runs", []).append({"ok": ok, "output": out[:200]})
                lang_fine = (not thai_language_violation(out) and bool(_THAI_CHARS.search(out))) if lang == "th" \
                    else not _THAI_CHARS.search(out)
                if ok and lang_fine and not _CJK_CHARS.search(out):
                    tv = emit(out)
                    route["code"] = code[:1500]
                    return out, "llm+tool_python", self._merge_llm_info(infos, t0, tv), route
                feedback = (f"\n\n(Previous program failed: {out}. Write a corrected program; the final print must be a "
                            f"{'Thai' if lang == 'th' else 'English'} sentence.)")
            route["tool_fallback"] = True  # fall through to step-by-step chat

        # 2b) translation: dedicated constant prompt per direction, greedy, target-language check
        if route["route"] == "translate":
            first_t: List[float] = []

            def tok_t(d: str) -> None:
                if not first_t:
                    first_t.append(time.perf_counter())
                if on_token:
                    on_token(d)
            tgt = route["target"]
            infos_t: List[Dict[str, Any]] = []
            text = ""
            for attempt in range(2):
                info, text = self.llm.complete(route["source_text"], system=TRANSLATE_PROMPTS[tgt], stream=stream,
                                               on_token=tok_t if attempt == 0 else None,
                                               max_tokens=200, temperature=0.0)
                infos_t.append(info)
                bad = (not text) or bool(_CJK_CHARS.search(text)) or (
                    thai_language_violation(text) if tgt == "th" else bool(_THAI_CHARS.search(text)))
                if not bad:
                    break
                route["translate_retry"] = True
            text = _CJK_CHARS.sub("", text or "").strip()
            if text:
                return text, "llm", self._merge_llm_info(infos_t, t0, first_t[0] if first_t else None), route

        # 3) chat (optionally a small model for simple short prompts)
        backend = self.llm
        if route["route"] == "simple" and self._small_llm is not None and self._small_llm.probe():
            backend = self._small_llm
            route["model_tier"] = "small"
        system = legacy_system if (self.prompt_mode == "legacy" and legacy_system) else FIXED_SYSTEM_PROMPT
        user = prompt
        if self.prompt_mode != "legacy" and lang == "th":
            user = prompt + "\n\n(ตอบเป็นภาษาไทยเท่านั้น)"
        first: List[float] = []

        def tok(d: str) -> None:
            if not first:
                first.append(time.perf_counter())
            if on_token:
                on_token(d)

        if self.thai_pivot and lang == "th" and route["route"] == "chat" and backend is self.llm:
            # pivot: English answer (not shown) → streamed Thai translation
            route["pivot"] = True
            info_en, text_en = backend.complete(prompt + PIVOT_SUFFIX, system=system, stream=stream,
                                                max_tokens=200, temperature=temp)
            if text_en:
                route["pivot_en"] = text_en[:400]
                info_th, text = backend.complete(text_en, system=TRANSLATE_SYSTEM_PROMPT, stream=stream, on_token=tok,
                                                 max_tokens=self.llm_max_tokens, temperature=0.0)
                infos = [info_en, info_th]
                if text and not thai_language_violation(text):
                    return text, "llm", self._merge_llm_info(infos, t0, first[0] if first else None), route
        info, text = backend.complete(user, system=system, stream=stream, on_token=tok,
                                      max_tokens=self.llm_max_tokens, temperature=temp)
        infos = [info]
        if text and self.lang_guard and lang == "th" and thai_language_violation(text):
            # language guard: regenerate once, greedy, with an explicit Thai-only instruction
            route["lang_retry"] = True
            info2, text2 = backend.complete(prompt + "\n\n(ตอบเป็นภาษาไทยล้วน ใช้คำภาษาไทยแทนคำภาษาอังกฤษทุกคำ)",
                                            system=system, stream=False, max_tokens=self.llm_max_tokens, temperature=0.0)
            infos.append(info2)
            if text2 and not thai_language_violation(text2):
                text = text2
            elif text2 and not _CJK_CHARS.search(text2):
                text = text2 if _CJK_CHARS.search(text) else text
            else:
                text = _CJK_CHARS.sub("", text)
        if text and route["route"] == "code" and self.tools_enabled:
            # code route: enforce one fenced python block and a syntax check; retry once on SyntaxError
            fixed, err = normalize_code_answer(text)
            if err:
                route["code_retry"] = err[:120]
                info3, text3 = backend.complete(prompt + f"\n\n(Your previous code had a SyntaxError: {err}. "
                                                "Reply with only one corrected ```python code block.)",
                                                system=system, stream=False, max_tokens=self.llm_max_tokens,
                                                temperature=0.0)
                infos.append(info3)
                fixed3, err3 = normalize_code_answer(text3 or "")
                if text3 and not err3:
                    fixed = fixed3
            if fixed != text:
                route["code_normalized"] = True
            text = fixed
        if not text:
            return "", "simulated_fallback", infos[-1], route
        merged = self._merge_llm_info(infos, t0, first[0] if first else None) if len(infos) > 1 else infos[0]
        return text, "llm", merged, route

    async def aquery(self, prompt: str, **kwargs: Any) -> Dict[str, Any]:
        """asyncio wrapper: runs query() in a worker thread (non-blocking for event loops)."""
        import asyncio
        kwargs.setdefault("stream", False)
        return await asyncio.to_thread(self.query, prompt, **kwargs)

    def query_many(self, prompts: Sequence[str], max_workers: int = 4, **kwargs: Any) -> List[Dict[str, Any]]:
        """Run several prompts concurrently (llama-server has 4 parallel slots by default)."""
        kwargs.setdefault("stream", False)
        with ThreadPoolExecutor(max_workers=max(1, int(max_workers))) as ex:
            return list(ex.map(lambda p: self.query(p, **kwargs), prompts))

    def query(
        self,
        prompt: str,
        optimized: bool = True,
        use_cache: Optional[bool] = None,
        record: bool = True,
        update_meta: bool = True,
        dispatch_kind: str = "auto",
        use_llm: Optional[bool] = None,
        stream: bool = True,
        on_token: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Process a query across symbolic, neural, quantum, and physics paths,
        then (by default) a real OpenAI-compatible language model.

        The simulated fusion pipeline always runs and is passed to the model as
        routing context. query()['answer'] is the model text when the backend
        is reachable, otherwise the simulated fused answer labeled
        answer_source='simulated_fallback'.

        optimized=True: vectorized kernels, memoization, optional thread pool, cache.
        optimized=False: scalar kernels, no memo/cache — the kernel-benchmark baseline.
        use_llm=None follows the constructor's enable_llm flag.
        """
        start = time.perf_counter()
        if use_cache is None:
            use_cache = optimized
        want_llm = self._enable_llm if use_llm is None else bool(use_llm)
        llm_tag = "off"
        if want_llm:
            # Include the configured or last-resolved model in the cache key so
            # fallback and live-model answers never collide.
            # Resolve once up front so the first query and later ones share a key.
            llm_tag = (self.llm.model or _env_first("GIQ_LLM_MODEL")
                       or (self.llm.resolve_model() if self.llm.probe() else None) or "auto")
        cache_key = ResponseCache.make_key(prompt, f"opt={int(optimized)}|llm={llm_tag}")

        sem_tag = f"opt={int(optimized)}|llm={llm_tag}"
        if use_cache:
            hit = self.cache.get(cache_key)
            sem_kind = "exact_key" if hit is not None else None
            if hit is None:
                hit, sem_kind = self.semantic_cache.get(prompt, sem_tag)
                if sem_kind == "miss":
                    hit = None
            if hit is not None:
                hit = {k: v for k, v in hit.items() if not k.startswith("_") or k == "_similarity"}
                hit["cache_kind"] = sem_kind
                latency_ms = (time.perf_counter() - start) * 1000.0
                hit = dict(hit)
                hit["cache_hit"] = True
                hit["latency_ms"] = round(latency_ms, 4)
                llm_meta = dict(hit.get("llm") or {})
                if llm_meta:
                    llm_meta["from_cache"] = True
                    llm_meta["original_ttft_ms"] = llm_meta.get("ttft_ms")
                    llm_meta["original_total_ms"] = llm_meta.get("total_ms")
                    llm_meta["ttft_ms"] = round(latency_ms, 4)
                    llm_meta["total_ms"] = round(latency_ms, 4)
                    hit["llm"] = llm_meta
                if record:
                    self.telemetry.record_query(latency_ms)
                    self.telemetry.cache_hits += 1
                    self.autonomic.step(latency_ms)
                return hit
            self.telemetry.cache_misses += 1

        vectorized = bool(optimized)
        use_memo = bool(optimized)
        facts = list(self.fusion.reasoner.facts)
        kind = self.infer_dispatch_kind(prompt, dispatch_kind)

        def _fusion() -> Dict[str, Any]:
            return self.fusion.unified_reasoning(
                prompt, facts, use_memo=use_memo, use_embed_cache=optimized
            )

        def _bell() -> Dict[str, Any]:
            return self.quantum.bell_test(num_shots=self.bell_shots, vectorized=vectorized)

        def _dispatch() -> Dict[str, Any]:
            return self.physics.dispatch(
                kind, quantum=self.quantum, vectorized=vectorized, num_shots=64
            )

        pool = self.pool if (optimized and self._enable_pool) else None
        if pool is not None:
            futs = [pool.submit(_fusion), pool.submit(_bell), pool.submit(_dispatch)]
            wait(futs)
            fusion_out, quantum_res, dispatch_res = (f.result() for f in futs)
        else:
            fusion_out = _fusion()
            quantum_res = _bell()
            dispatch_res = _dispatch()

        # Use the knowledge graph (the original query path never called it).
        analogies: List[Dict[str, Any]] = []
        src_id = self._seed_concepts.get("physics")
        if src_id:
            pairs = self.knowledge.find_analogies(src_id, "reasoning", vectorized=vectorized)
            analogies = [{"name": n.name, "domain": n.domain, "score": round(s, 4)} for n, s in pairs[:3]]

        if update_meta and optimized:
            self.meta.add_experience(
                {"prompt": prompt, "reward": 0.95, "psi_coherence": self.psi_coherence}
            )
            self.meta.meta_gradient_step(task_loss=0.05, task_name="query_processing")

        symmetry_ok = Transfinite.PSI_SYMMETRY_CHECK(self.state_vector, self.state_vector)

        answer = str(fusion_out.get("fused_answer") or "")
        answer_source = "simulated_fallback" if want_llm else "simulated"
        llm_info: Dict[str, Any] = {
            "attempted": bool(want_llm),
            "reachable": False,
            "model": None,
            "base_url": None,
            "streamed": bool(stream),
            "ttft_ms": None,
            "total_ms": None,
            "completion_tokens": None,
            "tokens_per_sec": None,
            "error": None if want_llm else "llm disabled",
        }
        route_info: Dict[str, Any] = {"route": "simulated"}
        if want_llm:
            legacy_system = (self._llm_system_prompt(prompt, kind, fusion_out, symmetry_ok, dispatch_res)
                             if self.prompt_mode == "legacy" else None)
            text, src, llm_info, route_info = self._llm_answer(prompt, stream, on_token, legacy_system)
            if text:
                answer = text
                answer_source = src
            else:
                answer = str(fusion_out.get("fused_answer") or "")
                answer_source = "simulated_fallback"
                if not llm_info.get("error"):
                    llm_info["error"] = "empty completion; used simulated fusion answer"

        latency_ms = (time.perf_counter() - start) * 1000.0
        response = {
            "system_id": self.system_id,
            "prompt": prompt,
            "answer": answer,
            "answer_source": answer_source,
            "fused_response": fusion_out,
            "quantum_state": {
                "circuits_run": self.quantum.circuits_run,
                "bell_violation_S": quantum_res["S_value"],
                "quantum_advantage": quantum_res["quantum_advantage"],
                "S_analytic": quantum_res["S_analytic"],
                "simulated": True,
            },
            "physics_dispatch": {
                "backend": dispatch_res.get("backend"),
                "kind": dispatch_res.get("kind"),
                "elapsed_ms": round(float(dispatch_res.get("elapsed_ms", 0.0)), 4),
                "simulated": bool(dispatch_res.get("simulated", True)),
            },
            "analogies": analogies,
            "psi_coherence": self.psi_coherence,
            "symmetry_conserved": symmetry_ok,
            "capability_score": self.capability_score,
            "latency_ms": round(latency_ms, 4),
            "cache_hit": False,
            "optimized": optimized,
            "llm": llm_info,
            "route": route_info.get("route"),
            "route_info": route_info,
        }
        if use_cache and answer_source != "simulated_fallback":
            # Persist without this-call timings so hits report their own time.
            # Do not cache fallbacks: a later-started backend should get a retry.
            stored = dict(response)
            stored.pop("latency_ms", None)
            self.cache.put(cache_key, stored)
            self.semantic_cache.put(prompt, sem_tag, stored)
        if record:
            self.telemetry.record_query(latency_ms)
            self.autonomic.step(latency_ms)
        return response

    def self_evolve(self, steps: int = 1, with_canary: bool = True) -> List[Dict[str, Any]]:
        """Execute autonomous self-improvement steps; optional measured canary."""
        results: List[Dict[str, Any]] = []
        for _ in range(steps):
            rec = self.rsi.execute_cycle()
            if with_canary:
                rec["canary"] = self.forge.evolve_once()
            self.audit.record(
                "RSI_CYCLE",
                rec["reason"],
                "APPROVED" if rec["approved"] else "DENIED",
                cycle=rec["cycle"],
                area=rec["proposal"]["area"],
            )
            results.append(rec)
        return results

    def status(self) -> Dict[str, Any]:
        symmetry_ok = Transfinite.PSI_SYMMETRY_CHECK(self.state_vector, self.state_vector)
        uptime = datetime.now(timezone.utc) - self.start_time
        return {
            "system_id": self.system_id,
            "version": SYSTEM_VERSION,
            "uptime": str(uptime),
            "psi_coherence": self.psi_coherence,
            "capability_score": round(self.capability_score, 4),
            "rsi_cycles": self.rsi.improvement_cycles,
            "symmetry_invariant": {
                "expression": "⟨Ψ|Ŝ|Ψ⟩ ≈ 1 (Ŝ = I on a normalized state vector)",
                "conserved": bool(symmetry_ok),
            },
            "root_key_authority": ROOT_KEY,
            "genesis_hash": GENESIS_HASH,
            "audit_entries": len(self.audit),
            "audit_chain_ok": self.audit.verify_chain(),
            "symmetry_violations": self.guard.violations,
            "cache": self.cache.stats(),
            "semantic_cache": self.semantic_cache.stats(),
            "telemetry": self.telemetry.snapshot(),
            "llm": self.llm.describe() if self._enable_llm else {"enabled": False},
            "honesty": {
                "analog": "SIMULATED",
                "neuromorphic": "SIMULATED",
                "quantum": "SIMULATED",
                "zk": "NOT IMPLEMENTED (no coprocessor)",
                "sel4": "NOT IMPLEMENTED (process is ordinary userspace Python)",
                "verus": "NOT RUN",
                "puf_efuse": "NOT BOUND",
                "language_model": "real OpenAI-compatible backend when reachable; otherwise simulated fallback",
            },
        }


# ═════════════════════════════════════════════════════════════════════════════
# Benchmark — measured p50/p95 before vs after
# ═════════════════════════════════════════════════════════════════════════════

def _make_workload(n: int, repeat_fraction: float = 0.4, seed: int = 7) -> List[str]:
    base = [
        "GIQNEXUS_STABLE",
        "psi_stable",
        "quantum_native",
        "self_evolving",
        "ASI_TIER_ACTIVE",
        "symmetry invariant check",
        "analog crossbar dispatch",
        "meta learning update",
        "neuromorphic spike code",
        "ontological state vector",
    ]
    rng = random.Random(seed)
    prompts: List[str] = []
    for i in range(n):
        if prompts and rng.random() < repeat_fraction:
            prompts.append(rng.choice(prompts))
        else:
            prompts.append(base[i % len(base)] if i < len(base) * 2 else f"probe concept {i}")
    return prompts


def run_benchmark(
    system: GIQNexusASI,
    n: int = 40,
    repeat_fraction: float = 0.4,
    shots: int = 256,
) -> Dict[str, Any]:
    """
    Compare the unoptimized path (scalar loops, no cache, no pool, no memo)
    against the optimized path (vectorized, memo, pool, LRU cache) on the
    same prompt list. Latencies are wall-clock milliseconds from perf_counter.
    """
    prompts = _make_workload(n, repeat_fraction=repeat_fraction)
    prev_shots = system.bell_shots
    system.bell_shots = shots

    def _time_pass(optimized: bool, use_cache: bool) -> List[float]:
        samples: List[float] = []
        for p in prompts:
            out = system.query(
                p,
                optimized=optimized,
                use_cache=use_cache,
                record=False,
                update_meta=False,
                use_llm=False,
            )
            samples.append(float(out["latency_ms"]))
        return samples

    # Warm the process (imports, first lazy inits) so both arms start fair.
    system.query("GIQNEXUS_STABLE", optimized=False, use_cache=False, record=False, update_meta=False, use_llm=False)
    system.query("GIQNEXUS_STABLE", optimized=True, use_cache=False, record=False, update_meta=False, use_llm=False)
    system.cache = ResponseCache(maxsize=system.cache.maxsize)

    before = _time_pass(optimized=False, use_cache=False)
    after = _time_pass(optimized=True, use_cache=True)

    def _summ(samples: List[float]) -> Dict[str, float]:
        return {
            "n": len(samples),
            "mean_ms": round(float(np.mean(samples)), 4),
            "p50_ms": round(_percentile(samples, 50), 4),
            "p95_ms": round(_percentile(samples, 95), 4),
            "min_ms": round(float(np.min(samples)), 4),
            "max_ms": round(float(np.max(samples)), 4),
        }

    before_s = _summ(before)
    after_s = _summ(after)
    report = {
        "workload": {
            "queries": n,
            "repeat_fraction": repeat_fraction,
            "bell_shots_per_setting": shots,
            "unique_prompts": len(set(prompts)),
        },
        "before": {
            "label": "baseline: scalar loops, no cache, no thread pool, no memo",
            **before_s,
        },
        "after": {
            "label": "optimized: numpy vectorization, LRU cache, memo, thread pool",
            **after_s,
            "cache": system.cache.stats(),
        },
        "speedup_p50": (
            round(before_s["p50_ms"] / after_s["p50_ms"], 3) if after_s["p50_ms"] > 0 else None
        ),
        "speedup_p95": (
            round(before_s["p95_ms"] / after_s["p95_ms"], 3) if after_s["p95_ms"] > 0 else None
        ),
        "clock": "time.perf_counter wall-clock in this process",
        "energy_joules_wall": None,
        "energy_note": "Not measured (no wattmeter). Constraint 2: no estimated Joules presented as wall power.",
    }
    system.bell_shots = prev_shots
    return report


def print_benchmark(report: Dict[str, Any]) -> None:
    print("\n" + "=" * 80)
    print("LATENCY BENCHMARK (measured wall-clock, this process)")
    print("=" * 80)
    w = report["workload"]
    print(
        f"  queries={w['queries']}  unique={w['unique_prompts']}  "
        f"repeat_fraction={w['repeat_fraction']}  "
        f"bell_shots/setting={w['bell_shots_per_setting']}"
    )
    for arm in ("before", "after"):
        s = report[arm]
        print(f"  [{arm}] {s['label']}")
        print(
            f"         n={s['n']}  mean={s['mean_ms']} ms  "
            f"p50={s['p50_ms']} ms  p95={s['p95_ms']} ms  "
            f"min={s['min_ms']} ms  max={s['max_ms']} ms"
        )
    print(f"  speedup  p50={report['speedup_p50']}×  p95={report['speedup_p95']}×")
    print(f"  clock: {report['clock']}")
    print(f"  energy: {report['energy_note']}")
    if "cache" in report["after"]:
        print(f"  cache after: {report['after']['cache']}")
    print("=" * 80)


def _self_checks(system: GIQNexusASI) -> None:
    """Cheap correctness checks; failures raise."""
    ok_norm = Transfinite.PSI_SYMMETRY_CHECK(system.state_vector)
    bad = QuantumState(2, amplitudes=np.array([2.0, 0.0, 0.0, 0.0]))  # constructor normalizes
    # Force an unnormalized vector past the constructor.
    bad.amplitudes = np.array([2.0, 0.0, 0.0, 0.0], dtype=np.complex128)
    ok_bad = Transfinite.PSI_SYMMETRY_CHECK(bad)
    if not ok_norm or ok_bad:
        raise RuntimeError(f"symmetry check failed sanity: good={ok_norm} bad={ok_bad}")
    if not system.audit.verify_chain():
        raise RuntimeError("audit chain failed verification")
    ans = system.query("GIQNEXUS_STABLE", optimized=True, use_cache=False, record=False, use_llm=False)
    if ans["fused_response"]["fused_answer"] != "GIQNEXUS_STABLE":
        raise RuntimeError(f"unexpected fused_answer: {ans['fused_response']['fused_answer']}")
    if not ans["symmetry_conserved"]:
        raise RuntimeError("query reported symmetry failure on a normalized state")


# ═════════════════════════════════════════════════════════════════════════════
# Main
# ═════════════════════════════════════════════════════════════════════════════


def _print_answer(response: Dict[str, Any], streamed: bool = False) -> None:
    if not streamed:
        print(response.get("answer") or "")
    llm = response.get("llm") or {}
    src = response.get("answer_source")
    if src == "simulated_fallback":
        print("  [fallback] no language-model backend was reachable; this is the simulated fusion answer.")
        if llm.get("error"):
            print(f"  [fallback reason] {llm['error']}")
    cache_note = "yes" if response.get("cache_hit") else "no"
    print(
        f"  source={src}  model={llm.get('model') or '-'}  "
        f"ttft_ms={llm.get('ttft_ms')}  llm_total_ms={llm.get('total_ms')}  "
        f"tokens={llm.get('completion_tokens')}  tok/s={llm.get('tokens_per_sec')}  "
        f"query_latency_ms={response.get('latency_ms')}  cache_hit={cache_note}"
    )
    if llm.get("from_cache"):
        print(
            f"  cached original timings: ttft_ms={llm.get('original_ttft_ms')}  "
            f"total_ms={llm.get('original_total_ms')}"
        )


def _interactive_loop(asi: GIQNexusASI, stream: bool) -> None:
    print("Interactive mode. Type a question, or /quit to exit. /status shows runtime status.")
    while True:
        try:
            line = input("giq> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text_line = line.strip()
        if not text_line:
            continue
        if text_line.lower() in {"/quit", "/exit", "quit", "exit"}:
            break
        if text_line.lower() in {"/status", "status"}:
            print(json.dumps(asi.status(), indent=2, default=str))
            continue
        if stream:
            print("  ", end="", flush=True)
        def _tok(delta: str, _s=stream) -> None:
            if _s:
                sys.stdout.write(delta)
                sys.stdout.flush()
        response = asi.query(text_line, stream=stream, on_token=_tok if stream else None)
        if stream:
            print()
        _print_answer(response, streamed=stream)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="GIQNEXUS unified V400 + V∞ runtime with an optional real LLM backend"
    )
    parser.add_argument("--ask", metavar="PROMPT", help="ask one question and exit")
    parser.add_argument("--interactive", "-i", action="store_true", help="interactive prompt loop")
    parser.add_argument("--benchmark", action="store_true", help="run the kernel latency benchmark and exit")
    parser.add_argument("--benchmark-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--no-benchmark", action="store_true", help="skip the kernel benchmark in the default demo")
    parser.add_argument("--bench-n", type=int, default=40)
    parser.add_argument("--shots", type=int, default=256)
    parser.add_argument("--no-pool", action="store_true")
    parser.add_argument("--no-llm", action="store_true", help="do not call a language-model backend")
    parser.add_argument("--no-stream", action="store_true", help="disable token streaming for --ask/--interactive")
    parser.add_argument("--max-tokens", type=int, default=512)
    args = parser.parse_args(argv)

    stream = not args.no_stream
    enable_llm = not args.no_llm
    ask_mode = bool(args.ask or args.interactive)
    bench_mode = bool(args.benchmark or args.benchmark_only)

    print("=" * 80)
    print("GIQNEXUS UNIFIED — V400 Absolute Ontology + V∞ ASI-Tier")
    print("SOFTWARE RUNTIME  |  analog/neuro/quantum/ZK/seL4 = SIMULATED")
    print("LLM: OpenAI-compatible (default llama-server :8080; GIQ_MODE=fast -> :8081 3B; fallback Ollama :11434)")
    print("=" * 80)
    print(f"  version : {SYSTEM_VERSION}")
    print(f"  genesis : {GENESIS_HASH}")
    print(f"  root key: {ROOT_KEY} (software guard, not a PUF/eFuse binding)")

    asi = GIQNexusASI(enable_pool=not args.no_pool, enable_llm=enable_llm)
    asi.llm_max_tokens = args.max_tokens
    try:
        _self_checks(asi)
        if enable_llm:
            desc = asi.llm.describe()
            print(
                f"  llm     : reachable={desc['reachable']}  "
                f"base_url={desc['base_url']}  model={desc['model'] or '(none)'}  "
                f"api_key_set={desc['api_key_set']}"
            )
        else:
            print("  llm     : disabled (--no-llm)")

        if args.ask:
            if stream:
                print()
            def _tok(delta: str) -> None:
                sys.stdout.write(delta)
                sys.stdout.flush()
            response = asi.query(args.ask, stream=stream, on_token=_tok if stream else None)
            if stream:
                print()
            _print_answer(response, streamed=stream)
            return 0

        if args.interactive:
            if enable_llm:
                pw = asi.prewarm()
                print(f"  prewarm : {pw}")
            _interactive_loop(asi, stream=stream)
            return 0

        if not bench_mode:
            print(f"\n[*] System initialized: {asi.system_id}")
            print("[*] Initial Status:")
            print(json.dumps(asi.status(), indent=2, default=str))

            print("\n[*] Running Recursive Self-Improvement Cycles (RSI) + Genetic Forge canary...")
            evolution_logs = asi.self_evolve(steps=3, with_canary=True)
            for log in evolution_logs:
                can = log.get("canary") or {}
                print(
                    f"    Cycle {log['cycle']}: Approved={log['approved']} | "
                    f"Gain={log.get('applied_gain', 0.0)} ({log.get('gain_kind', '')}) | "
                    f"Reason={log['reason']}"
                )
                if can:
                    print(
                        f"      canary tile {can['baseline_tile']}->{can['trial_tile']}  "
                        f"p50 {can['baseline_p50_ms']}→{can['trial_p50_ms']} ms  "
                        f"promoted={can['approved']} ({can['reason']})"
                    )

            print("\n[*] Executing Unified ASI Query...")
            response = asi.query("GIQNEXUS_STABLE", use_llm=False)
            print(f"[*] Fused Answer (simulated path): {response['fused_response']['fused_answer']}")
            print(f"[*] Quantum Bell Test S-value (SIMULATED shots): {response['quantum_state']['bell_violation_S']:.4f}")
            print(f"[*] Analytic Tsirelson bound (not measured): {response['quantum_state']['S_analytic']:.4f}")
            print(f"[*] Symmetry Invariant Check: {response['symmetry_conserved']}")
            print(f"[*] Query Latency (wall-clock, no LLM): {response['latency_ms']} ms")
            print(f"[*] Physics dispatch: {response['physics_dispatch']}")
            if enable_llm:
                print("\n[*] Language-model query (same prompt)...")
                def _tok(delta: str) -> None:
                    sys.stdout.write(delta)
                    sys.stdout.flush()
                llm_resp = asi.query("GIQNEXUS_STABLE", stream=stream, on_token=_tok if stream else None)
                if stream:
                    print()
                _print_answer(llm_resp, streamed=stream)

            print("\n[*] System Status after query / evolution:")
            print(json.dumps(asi.status(), indent=2, default=str))

        if bench_mode or (not ask_mode and not args.no_benchmark):
            report = run_benchmark(asi, n=args.bench_n, shots=args.shots)
            print_benchmark(report)
            out_path = "/workspace/giqnexus/benchmark_report.json"
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2)
            print(f"[*] Benchmark JSON written to {out_path}")
            print("[*] Kernel benchmark runs with use_llm=False (simulator path only).")

        print("=" * 80)
        print("GIQNEXUS UNIFIED — process complete (software simulation + optional LLM).")
        print("=" * 80)
    finally:
        asi.close()
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
