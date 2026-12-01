"""One LLM interface behind Settings: Gemini (hosted key) or Ollama (local, no key).
Providers are interchangeable - the rest of the app only ever calls generate()."""
import asyncio

import httpx

from app.core.config import Settings


class LLMError(Exception):
    """The configured provider failed. status_code maps onto the HTTP surface.
    transient=True marks failures worth one retry (5xx, 429, network wobble)."""

    status_code = 502

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


class LLMUnavailable(LLMError):
    status_code = 503


class LLMService:
    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def provider(self) -> str:
        return self._s.llm_provider

    @property
    def model(self) -> str:
        return self._s.gemini_model if self._s.llm_provider == "gemini" else self._s.ollama_model

    async def generate(self, prompt: str, *, max_tokens: int | None = None) -> str:
        max_tokens = max_tokens or self._s.llm_max_answer_tokens
        attempts = 1 + self._s.llm_max_retries
        for attempt in range(attempts):
            try:
                return await self._generate_once(prompt, max_tokens)
            except LLMError as err:
                # Transient provider failures (5xx, rate spikes, network) get a short
                # backoff and one more try; configuration errors surface immediately.
                if not err.transient or attempt == attempts - 1:
                    raise
                await asyncio.sleep(self._s.llm_retry_backoff_s)
        raise LLMError("unreachable")  # pragma: no cover

    async def _generate_once(self, prompt: str, max_tokens: int) -> str:
        if self._s.llm_provider == "gemini":
            return await self._generate_gemini(prompt, max_tokens)
        if self._s.llm_provider == "ollama":
            return await self._generate_ollama(prompt, max_tokens)
        raise LLMUnavailable(
            "no LLM provider configured - set REPOGUIDE_LLM_PROVIDER=gemini (with REPOGUIDE_GEMINI_API_KEY) or =ollama"
        )

    async def _generate_gemini(self, prompt: str, max_tokens: int) -> str:
        s = self._s
        if not s.gemini_api_key:
            raise LLMUnavailable("REPOGUIDE_GEMINI_API_KEY is not set")
        url = f"{s.gemini_api_base}/models/{s.gemini_model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=s.llm_timeout_s) as client:
                res = await client.post(
                    url,
                    params={"key": s.gemini_api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.2},
                    },
                )
            if res.status_code != 200:
                raise LLMError(
                    f"gemini returned HTTP {res.status_code}: {res.text[:300]}",
                    transient=res.status_code == 429 or res.status_code >= 500,
                )
            data = res.json()
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError) as err:
            raise LLMError(f"unexpected gemini response shape: {err}")
        except httpx.HTTPError as err:
            raise LLMError(f"gemini request failed: {err}", transient=True)

    async def _generate_ollama(self, prompt: str, max_tokens: int) -> str:
        s = self._s
        try:
            async with httpx.AsyncClient(timeout=s.llm_timeout_s) as client:
                res = await client.post(
                    f"{s.ollama_base_url}/api/generate",
                    json={
                        "model": s.ollama_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"num_predict": max_tokens, "temperature": 0.2},
                    },
                )
            if res.status_code != 200:
                raise LLMError(
                    f"ollama returned HTTP {res.status_code}: {res.text[:300]}",
                    transient=res.status_code == 429 or res.status_code >= 500,
                )
            return res.json().get("response", "").strip()
        except httpx.HTTPError as err:
            raise LLMUnavailable(f"ollama is not reachable at {s.ollama_base_url} ({err})")
