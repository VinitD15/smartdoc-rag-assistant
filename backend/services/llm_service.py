import asyncio
import base64
import json
import logging
import os
from typing import AsyncGenerator, Dict, Optional

import aiohttp
import requests

from core.config import Config

logger = logging.getLogger(__name__)

#  Groq config 

GROQ_API_KEY  = os.getenv("GROQ_API_KEY", "").strip()
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
USE_GROQ   = bool(GROQ_API_KEY)

#  Gemini (Google) config 
GEMINI_API_KEY  = (os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")).strip()
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_MODEL    = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
USE_GEMINI      = os.getenv("USE_GEMINI", "false").lower() == "true" and bool(GEMINI_API_KEY)

# Throttling to prevent rate limits
_groq_lock:        Optional[asyncio.Lock] = None
_groq_retry_after: float                  = 0.0
_groq_last_request: float                 = 0.0
_groq_min_interval: float                 = 0.5  # Keep some spacing without feeling laggy


def _get_lock() -> asyncio.Lock:
    global _groq_lock
    if _groq_lock is None:
        _groq_lock = asyncio.Lock()
    return _groq_lock


class LLMService:
    def __init__(self):
        self.default_model = Config.MODELS["chat"]
        self.vision_model  = Config.MODELS.get("vision", "llava-phi3")
        self.timeout       = Config.TIMEOUTS["llm_response"]
        self.base_url      = Config.OLLAMA_BASE_URL

        # Log available providers and primary preference order
        providers = []
        if USE_GROQ:
            providers.append(f"groq({GROQ_MODEL})")
        providers.append(f"ollama({self.default_model})")
        if USE_GEMINI:
            providers.append(f"gemini({GEMINI_MODEL})")
        logger.info(f"✓ LLMService providers: {', '.join(providers)}")

    def describe_provider(self) -> Dict[str, str]:
        """Return current LLM provider + model for quick status/health reporting."""
        # Report primary available provider in preference order
        if USE_GROQ:
            return {"provider": "groq", "model": GROQ_MODEL}
        if self.check_ollama():
            return {"provider": "ollama", "model": self.default_model}
        if USE_GEMINI:
            return {"provider": "gemini", "model": GEMINI_MODEL}
        return {"provider": "ollama", "model": self.default_model}

    # Health 

    def check_ollama(self) -> bool:
        # Quick check for either Groq or Ollama endpoints
        if USE_GROQ:
            try:
                r = requests.get(
                    f"{GROQ_BASE_URL}/models",
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    timeout=5,
                )
                return r.status_code == 200
            except Exception:
                return False
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return r.status_code == 200
        except Exception as e:
            logger.warning(f"  Ollama unreachable: {e}")
            return False

    def check_gemini_available(self) -> bool:
        if not USE_GEMINI:
            return False
        try:
            # Lightweight call to list models (may require auth); use a short timeout
            url = f"{GEMINI_BASE_URL}/models/{GEMINI_MODEL}"
            params = {"key": GEMINI_API_KEY}
            r = requests.get(url, params=params, timeout=5)
            return r.status_code == 200
        except Exception:
            return False

    def check_model_available(self, model_name: str) -> bool:
        if USE_GROQ:
            return True
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if r.status_code == 200:
                names = [m["name"] for m in r.json().get("models", [])]
                return any(model_name in n for n in names)
            return False
        except Exception:
            return False

    @staticmethod
    def _gemini_result_is_fallback_worthy(result: str) -> bool:
        return (not result) or result.startswith("[Error") or result.startswith("[Timeout")

    # Shared rate-limit helpers

    @staticmethod
    async def _wait_for_rate_limit() -> None:
        """Wait out 429 cooldown if active (cap wait to stay snappy)."""
        global _groq_retry_after
        try:
            now  = asyncio.get_event_loop().time()
            wait = _groq_retry_after - now
            if wait > 0:
                logger.warning(f"Groq cooldown: waiting {wait:.0f}s")
                await asyncio.sleep(wait)
        except Exception:
            pass

    @staticmethod
    async def _enforce_request_interval() -> None:
        """  Enforce minimum interval between requests to prevent rate limits."""
        global _groq_last_request
        try:
            now = asyncio.get_event_loop().time()
            time_since_last = now - _groq_last_request
            if time_since_last < _groq_min_interval:
                wait_time = _groq_min_interval - time_since_last
                logger.debug(f"Groq throttle: waiting {wait_time:.2f}s to stay within rate limits")
                await asyncio.sleep(wait_time)
            _groq_last_request = asyncio.get_event_loop().time()
        except Exception:
            pass

    @staticmethod
    def _set_retry_after(headers: dict, fallback: int = 5) -> None:
        global _groq_retry_after
        ra = headers.get("Retry-After") or headers.get("retry-after")
        try:
            secs = float(ra) if ra else float(fallback)
        except (TypeError, ValueError):
            secs = float(fallback)
        secs = min(secs, 8.0)
        try:
            _groq_retry_after = asyncio.get_event_loop().time() + secs
        except Exception:
            pass
        logger.warning(f"Rate limit — retry after {secs:.0f}s")

    @staticmethod
    def _ollama_opts_to_groq(options: dict) -> dict:
        out = {}
        if "num_predict" in options:
            out["max_tokens"] = options["num_predict"]
        if "temperature" in options:
            out["temperature"] = options["temperature"]
        if "top_p" in options:
            out["top_p"] = options["top_p"]
        return out

    # Non-streaming generate 

    async def generate(
        self,
        prompt:      str,
        model:       str   = None,
        system:      str   = None,
        temperature: float = None,
        options:     dict  = None,
    ) -> str:
        # Preference order: Groq -> Ollama -> Gemini
        # 1) Try Groq if enabled
        if USE_GROQ:
            logger.info("Using Groq model: %s", GROQ_MODEL)
            MAX_RETRIES = 3
            for attempt in range(MAX_RETRIES):
                async with _get_lock():
                    await self._wait_for_rate_limit()
                    await self._enforce_request_interval()  # ✨ NEW: Throttle
                    result = await self._groq_generate(prompt, system, temperature, options)
                if result == "__RATE_LIMITED__":
                    wait = 3 * (attempt + 1)
                    logger.warning(
                        f"Groq 429 — waiting {wait}s (attempt {attempt + 1}/{MAX_RETRIES})"
                    )
                    await asyncio.sleep(wait)
                    continue
                return result

            logger.warning("Groq generation failed; falling back to Ollama")

        # 2) Try Ollama local
        logger.info("Using Ollama model: %s", self.default_model)
        ollama_res = await self._ollama_generate(prompt, model, system, temperature, options)
        if ollama_res and not ollama_res.startswith("[LLM error") and not ollama_res.startswith("[Timeout") and not ollama_res.startswith("[Error"):
            return ollama_res

        # 3) Last fallback: Gemini
        if USE_GEMINI:
            try:
                logger.info("Using Gemini model: %s", GEMINI_MODEL)
                gem_res = await self._gemini_generate(prompt, temperature, options)
                if not self._gemini_result_is_fallback_worthy(gem_res):
                    return gem_res
            except Exception:
                logger.warning("Gemini generation failed after Ollama fallback")
            logger.warning("Gemini returned empty/error response after Ollama fallback")
        else:
            if os.getenv("USE_GEMINI", "false").lower() == "true":
                logger.warning("USE_GEMINI is true but GEMINI_API_KEY is missing")

        return ollama_res

    async def _groq_generate(
        self,
        prompt:      str,
        system:      Optional[str],
        temperature: Optional[float],
        options:     Optional[dict],
    ) -> str:
        merged = Config.MODEL_PARAMS.copy()
        if options:
            merged.update(options)
        if temperature is not None:
            merged["temperature"] = temperature

        gp = self._ollama_opts_to_groq(merged)
        gp.setdefault("max_tokens",  2048)
        gp.setdefault("temperature", 0.1)

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {"model": GROQ_MODEL, "messages": messages, "stream": False, **gp}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{GROQ_BASE_URL}/chat/completions",
                    json    = payload,
                    headers = {
                        "Authorization": f"Bearer {GROQ_API_KEY}",
                        "Content-Type":  "application/json",
                    },
                    timeout = aiohttp.ClientTimeout(total=60, connect=5),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"]
                    elif resp.status == 429:
                        self._set_retry_after(dict(resp.headers))
                        return "__RATE_LIMITED__"
                    else:
                        err = await resp.text()
                        logger.error(f"Groq HTTP {resp.status}: {err[:200]}")
                        return f"[Groq error: HTTP {resp.status}]"
        except asyncio.TimeoutError:
            return "[Groq timeout — try a shorter question]"
        except Exception as e:
            logger.error(f"Groq generate error: {e}")
            return f"[Error: {str(e)[:150]}]"

    async def _ollama_generate(
        self,
        prompt:      str,
        model:       Optional[str],
        system:      Optional[str],
        temperature: Optional[float],
        options:     Optional[dict],
    ) -> str:
        model  = model or self.default_model
        merged = Config.MODEL_PARAMS.copy()
        if options:
            merged.update(options)
        if temperature is not None:
            merged["temperature"] = temperature
        merged.setdefault("num_predict", 2048)

        candidate_models = [model]
        if model != self.default_model:
            candidate_models.append(self.default_model)

        try:
            async with aiohttp.ClientSession() as session:
                for idx, candidate in enumerate(candidate_models):
                    payload: Dict = {
                        "model": candidate,
                        "prompt": prompt,
                        "stream": False,
                        "options": merged,
                    }
                    if system:
                        payload["system"] = system

                    async with session.post(
                        f"{self.base_url}/api/generate",
                        json    = payload,
                        timeout = aiohttp.ClientTimeout(total=self.timeout, connect=15),
                    ) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            return data.get("response", "")

                        err = await resp.text()
                        if resp.status == 404 and idx < len(candidate_models) - 1:
                            logger.warning(
                                "Ollama model '%s' not found; retrying with default model '%s'",
                                candidate,
                                self.default_model,
                            )
                            continue

                        logger.error(f"Ollama HTTP {resp.status}: {err[:200]}")
                        return f"[LLM error: HTTP {resp.status}]"
        except asyncio.TimeoutError:
            return f"[Timeout after {self.timeout}s — please retry]"
        except Exception as e:
            return f"[Error: {str(e)[:150]}]"

    async def _gemini_generate(self, prompt: str, temperature: Optional[float], options: Optional[dict]) -> str:
        """Call Google Generative Language (Gemini) generate endpoint asynchronously."""
        if not USE_GEMINI:
            return ""
        if not GEMINI_API_KEY:
            logger.warning("Gemini API key missing; skipping Gemini call")
            return ""

        merged = Config.MODEL_PARAMS.copy()
        if options:
            merged.update(options)
        if temperature is not None:
            merged["temperature"] = temperature

        payload = {
            "contents": [
                {"parts": [{"text": prompt}]}
            ],
            "generationConfig": {
                "temperature": merged.get("temperature", 0.1),
                "maxOutputTokens": merged.get("num_predict", 1024),
            },
        }

        url = f"{GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent"
        params = {"key": GEMINI_API_KEY}
        timeout = aiohttp.ClientTimeout(total=45, connect=10)
        max_retries = 2

        for attempt in range(1, max_retries + 1):
            try:
                print("Gemini model:", GEMINI_MODEL)
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=payload, params=params, timeout=timeout) as resp:
                        resp_text = await resp.text()
                        print("Response:", resp.status, resp_text[:200])
                        if resp.status == 200:
                            try:
                                data = json.loads(resp_text)
                            except json.JSONDecodeError:
                                logger.error("Gemini response JSON decode failed")
                                return ""
                            try:
                                parts = data["candidates"][0]["content"]["parts"]
                                full_text = "".join(
                                    p.get("text", "") for p in parts
                                    if isinstance(p, dict) and p.get("text")
                                )
                                print("Final Answer Length:", len(full_text))
                                return full_text
                            except (KeyError, IndexError, TypeError):
                                logger.error("Gemini response parse failed: %s", json.dumps(data)[:200])
                                return ""
                        elif resp.status in (429, 500, 502, 503, 504):
                            logger.warning(
                                "Gemini HTTP %s (attempt %s/%s): %s",
                                resp.status, attempt, max_retries, resp_text[:200]
                            )
                            await asyncio.sleep(1.5 * attempt)
                            continue
                        else:
                            logger.error("Gemini HTTP %s: %s", resp.status, resp_text[:200])
                            return f"[Error: Gemini HTTP {resp.status}]"
            except asyncio.TimeoutError:
                logger.warning("Gemini timeout (attempt %s/%s)", attempt, max_retries)
                await asyncio.sleep(1.5 * attempt)
            except Exception as e:
                logger.error("Gemini generate error: %s", e)
                return f"[Error: {str(e)[:150]}]"

        return ""

    async def generate_response(self, prompt: str, model: str = None) -> str:
        """Backward-compat alias."""
        tokens = []
        async for t in self.generate_stream(prompt, model=model):
            tokens.append(t)
        return "".join(tokens)

    # Streaming

    async def generate_stream(
        self,
        prompt:  str,
        model:   str  = None,
        system:  str  = None,
        options: dict = None,
    ) -> AsyncGenerator[str, None]:
        # Stream preference: Groq stream -> Ollama stream -> Gemini (single chunk)
        if USE_GROQ:
            async for token in self._groq_stream(prompt, system, options):
                yield token
            return

        # Try Ollama stream next
        try:
            produced = False
            async for token in self._ollama_stream(prompt, model, system, options):
                produced = True
                yield token
            if produced:
                return
        except Exception:
            logger.warning("Ollama stream failed; trying Gemini fallback")

        # Gemini streaming not implemented: return full text as single chunk
        if USE_GEMINI:
            gem = await self._gemini_generate(prompt, None, options)
            if not self._gemini_result_is_fallback_worthy(gem):
                yield gem
                return

        yield "Sorry, all LLM providers are currently unavailable."

    async def _groq_stream(
        self,
        prompt:  str,
        system:  Optional[str],
        options: Optional[dict],
    ) -> AsyncGenerator[str, None]:
        merged = Config.MODEL_PARAMS.copy()
        if options:
            merged.update(options)

        gp = self._ollama_opts_to_groq(merged)
        gp.setdefault("max_tokens",  2048)
        gp.setdefault("temperature", 0.1)

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {"model": GROQ_MODEL, "messages": messages, "stream": True, **gp}

        MAX_RETRIES = 3
        for attempt in range(MAX_RETRIES):
            # ── Wait out any active rate-limit cooldown BEFORE making the request ──
            async with _get_lock():
                await self._wait_for_rate_limit()
                await self._enforce_request_interval()  # ✨ NEW: Throttle before request

            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        f"{GROQ_BASE_URL}/chat/completions",
                        json    = payload,
                        headers = {
                            "Authorization": f"Bearer {GROQ_API_KEY}",
                            "Content-Type":  "application/json",
                        },
                        timeout = aiohttp.ClientTimeout(total=60, connect=5),
                    ) as resp:

                       
                        if resp.status == 429:
                            self._set_retry_after(dict(resp.headers))

                            ra_header = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
                            try:
                                required_wait = float(ra_header) if ra_header else 5.0
                            except (TypeError, ValueError):
                                required_wait = 5.0

                            wait = required_wait + 0.5  # small safety buffer
                            logger.warning(
                                f"Groq stream 429 — waiting {wait:.1f}s "
                                f"(attempt {attempt + 1}/{MAX_RETRIES})"
                            )
                            # Yield in-progress indicator
                            yield f"⏳ " if attempt == 0 else ""
                            await asyncio.sleep(wait)
                            continue

                        if resp.status != 200:
                            err = await resp.text()
                            logger.error(f"Groq stream HTTP {resp.status}: {err[:200]}")
                            yield f"Sorry, the AI service returned an error (HTTP {resp.status}). Please try again."
                            return

                        #  Stream tokens
                        buf = b""
                        async for chunk in resp.content.iter_any():
                            buf += chunk
                            while b"\n" in buf:
                                line, buf = buf.split(b"\n", 1)
                                line = line.strip()
                                if not line or line == b"data: [DONE]":
                                    continue
                                if line.startswith(b"data: "):
                                    line = line[6:]
                                try:
                                    data  = json.loads(line.decode("utf-8"))
                                    delta = (
                                        data.get("choices", [{}])[0]
                                        .get("delta", {})
                                        .get("content", "")
                                    )
                                    if delta:
                                        yield delta
                                except Exception:
                                    continue
                        return  # success — exit retry loop

            except asyncio.TimeoutError:
                logger.warning(f"Groq stream timeout (attempt {attempt + 1}/{MAX_RETRIES})")
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(5)
                    continue
                yield "Sorry, the request timed out. Please try again."
                return

            except Exception as e:
                logger.error(f"Groq stream error: {e}")
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(5)
                    continue
                yield f"Sorry, something went wrong. Please try again."
                return

        # All retries exhausted
        yield "The AI service is currently busy. Please wait a moment and try again."

    async def _ollama_stream(
        self,
        prompt:  str,
        model:   Optional[str],
        system:  Optional[str],
        options: Optional[dict],
    ) -> AsyncGenerator[str, None]:
        model  = model or self.default_model
        merged = Config.MODEL_PARAMS.copy()
        if options:
            merged.update(options)
        merged.setdefault("num_predict", 2048)

        payload: Dict = {
            "model": model, "prompt": prompt, "stream": True, "options": merged
        }
        if system:
            payload["system"] = system

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/api/generate",
                    json    = payload,
                    timeout = aiohttp.ClientTimeout(total=self.timeout, connect=15),
                ) as resp:
                    buf = b""
                    async for chunk in resp.content.iter_any():
                        buf += chunk
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            if not line:
                                continue
                            try:
                                data = json.loads(line.decode("utf-8"))
                                if "response" in data:
                                    yield data["response"]
                            except Exception:
                                continue
        except asyncio.TimeoutError:
            yield f"Sorry, the request timed out after {self.timeout}s. Please try again."
        except Exception as e:
            yield f"Sorry, something went wrong. Please try again."

    # Vision 

    async def generate_vision(self, prompt: str, image_path: str, model: str = None) -> str:
        if USE_GROQ:
            return await self.generate(
                f"Describe what you think this image is about based on context: {prompt}"
            )
        model = model or self.vision_model
        try:
            with open(image_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode()
            payload = {
                "model":   model,
                "prompt":  prompt,
                "images":  [img_b64],
                "stream":  False,
                "options": {**Config.MODEL_PARAMS, "num_ctx": 4096, "temperature": 0.2},
            }
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/api/generate",
                    json    = payload,
                    timeout = aiohttp.ClientTimeout(total=180),
                ) as resp:
                    if resp.status == 200:
                        return (await resp.json()).get("response", "")
                    return f"[Vision error: HTTP {resp.status}]"
        except FileNotFoundError:
            return "[Image file not found]"
        except Exception as e:
            return f"[Vision error: {e}]"