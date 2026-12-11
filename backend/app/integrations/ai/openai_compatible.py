"""OpenAI-compatible chat-completions provider.

One implementation serves OpenRouter (the configured provider) and Ollama (a
free local alternative named in the synopsis). Every failure - rate limits,
missing credits, outages, timeouts, malformed bodies - comes back as
`ok=False` with a readable reason, so callers can fall back instead of crash.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional, Sequence

import httpx

from app.core.config import settings
from app.integrations.ai.base import AIProvider, AIResponse, ChatMessage, ChatResult, ToolCall

logger = logging.getLogger(__name__)

_STATUS_REASONS = {
    400: "the model rejected the request",
    401: "the provider rejected the API key",
    402: "the account has insufficient credits",
    403: "the request was refused by the provider",
    404: "the model was not found",
    408: "the provider timed out",
    429: "the provider's rate limit was reached",
}


def _image_mime(data: bytes) -> str:
    return "image/png" if data[1:4] == b"PNG" else "image/jpeg"


class OpenAICompatibleProvider(AIProvider):
    supports_tools = True

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        fallback_models: Sequence[str] = (),
        extra_headers: Optional[dict[str, str]] = None,
        timeout: Optional[float] = None,
        http: Optional[httpx.AsyncClient] = None,
        requires_key: bool = True,
        key_setting: str = "API key",
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = model
        self.fallback_models = [m for m in fallback_models if m and m != model]
        self.extra_headers = extra_headers or {}
        self.timeout = timeout or float(settings.AI_REQUEST_TIMEOUT_SECONDS)
        self._http = http
        self.requires_key = requires_key
        self.key_setting = key_setting

    # -- configuration --------------------------------------------------
    def is_configured(self) -> bool:
        return self.configuration_error() is None

    def configuration_error(self) -> Optional[str]:
        if not self.model:
            return f"No model is configured for the {self.name} provider."
        if self.requires_key and not self.api_key:
            return (
                f"{self.key_setting} is not set. AI extraction, drafting and the assistant "
                "are disabled until it is added to backend/.env and the backend is restarted."
            )
        return None

    # -- transport ------------------------------------------------------
    @asynccontextmanager
    async def _client(self) -> AsyncIterator[httpx.AsyncClient]:
        # Every outbound model call passes here, so one cap bounds them all. Measured: with no cap, parallel work
        # spent the free-tier quota and extraction fell from 98% to 93% as calls dropped to weaker fallback models.
        loop_id = id(asyncio.get_running_loop())
        gate = _GATES.get(loop_id)
        if gate is None:
            gate = _GATES[loop_id] = asyncio.Semaphore(max(1, settings.AI_MAX_CONCURRENT_CALLS))
        async with gate:
            async with self._pooled_client() as client:
                yield client

    @asynccontextmanager
    async def _pooled_client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http is not None:
            yield self._http
            return
        # One pool per (event loop, endpoint): a fresh client per call pays a TLS handshake each
        # time (~0.25 s of a ~0.5 s call). Auth is sent per request, so vendors can share a host.
        # ponytail: pools are never closed or evicted; fine for a handful of endpoints per process.
        key = (id(asyncio.get_running_loop()), self.base_url)
        client = _POOLS.get(key)
        if client is None or client.is_closed:
            client = _POOLS[key] = httpx.AsyncClient(timeout=self.timeout)
        yield client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def _post(self, payload: dict[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[str], int]:
        """Returns (body, error, status). Never raises for transport problems."""
        try:
            for attempt in range(MAX_ATTEMPTS):
                async with self._client() as client:
                    response = await client.post(
                        f"{self.base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                        timeout=self.timeout,
                    )
                # Retries only for what clears by itself: a short rate limit (Groq's free tier: 8k tokens/min,
                # Gemini's per-minute quota) and a brief provider outage (Gemini 503 bursts). Measured 10 Dec: most
                # Gemini image reads failed with one retry. Daily quotas and long waits fail at once, so a fallback
                # vendor can take over. The wait happens outside the call cap, so other calls are not held up.
                wait = _retry_wait(response, attempt) if attempt < MAX_ATTEMPTS - 1 else None
                if wait is None:
                    break
                await asyncio.sleep(wait)
        except httpx.TimeoutException:
            return None, f"{self.name} request timed out after {self.timeout:.0f}s", 0
        except httpx.HTTPError as exc:
            return None, f"could not reach {self.name}: {exc.__class__.__name__}", 0

        try:
            body = response.json()
        except ValueError:
            body = None

        if response.status_code >= 400:
            reason = _STATUS_REASONS.get(response.status_code)
            if reason is None:
                reason = (
                    "the provider is unavailable"
                    if response.status_code >= 500
                    else f"the provider returned HTTP {response.status_code}"
                )
            detail = _error_detail(body)
            message = f"{self.name}: {reason}" + (f" ({detail})" if detail else "")
            return None, message, response.status_code

        if not isinstance(body, dict):
            return None, f"{self.name} returned a response that was not JSON", response.status_code
        # OpenRouter can report upstream failures inside a 200 response.
        if body.get("error"):
            return None, f"{self.name}: {_error_detail(body) or 'the model returned an error'}", response.status_code
        if not body.get("choices"):
            return None, f"{self.name} returned no choices", response.status_code
        return body, None, response.status_code

    def _base_payload(self, messages: list[dict[str, Any]], temperature: float, max_tokens: int) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self.name == "groq" and self.model.startswith("openai/gpt-oss") and settings.GROQ_REASONING_EFFORT:
            # Halves latency on short calls (measured 0.47 s -> 0.26 s); "medium" is Groq's default.
            payload["reasoning_effort"] = settings.GROQ_REASONING_EFFORT
        if self.fallback_models:
            # OpenRouter routes to the next model when one is rate-limited or down.
            payload["models"] = [self.model, *self.fallback_models]
        return payload

    # -- generation -----------------------------------------------------
    async def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        json_mode: bool = False,
        temperature: float = 0.1,
        max_output_tokens: int = 8192,
    ) -> AIResponse:
        error = self.configuration_error()
        if error:
            return AIResponse(ok=False, error=error, provider=self.name, model=self.model)

        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = self._base_payload(messages, temperature, max_output_tokens)
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        body, failure, status = await self._post(payload)
        if failure and json_mode and status == 400:
            # Some free models don't accept response_format; the caller parses
            # JSON defensively anyway, so retry without it.
            payload.pop("response_format", None)
            body, failure, status = await self._post(payload)
        if failure:
            logger.warning("LLM call failed: %s", failure)
            return AIResponse(ok=False, error=failure, provider=self.name, model=self.model)

        message = (body["choices"][0] or {}).get("message") or {}
        text = (message.get("content") or "").strip()
        used_model = body.get("model") or self.model
        if not text:
            return AIResponse(
                ok=False, error=f"{self.name} returned an empty answer", provider=self.name, model=used_model
            )
        return AIResponse(
            text=text, ok=True, provider=self.name, model=used_model, meta={"usage": body.get("usage") or {}}
        )

    async def read_image(
        self,
        prompt: str,
        images: list[bytes],
        *,
        system: Optional[str] = None,
        json_mode: bool = True,
        max_output_tokens: int = 4096,
    ) -> AIResponse:
        error = self.configuration_error()
        if error:
            return AIResponse(ok=False, error=error, provider=self.name, model=self.model)
        parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for data in images:
            parts.append({"type": "image_url", "image_url": {"url": f"data:{_image_mime(data)};base64,{base64.b64encode(data).decode()}"}})
        messages: list[dict[str, Any]] = ([{"role": "system", "content": system}] if system else [])
        messages.append({"role": "user", "content": parts})
        payload = self._base_payload(messages, 0.0, max_output_tokens)
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        body, failure, status = await self._post(payload)
        if failure and json_mode and status == 400:
            payload.pop("response_format", None)
            body, failure, status = await self._post(payload)
        if failure:
            return AIResponse(ok=False, error=failure, provider=self.name, model=self.model)
        text = (((body["choices"][0] or {}).get("message") or {}).get("content") or "").strip()
        if not text:
            return AIResponse(ok=False, error=f"{self.name} returned an empty answer", provider=self.name, model=self.model)
        return AIResponse(text=text, ok=True, provider=self.name, model=body.get("model") or self.model)

    async def embed(self, texts: list[str]) -> Optional[list[list[float]]]:
        if self.configuration_error() or not texts:
            return None
        try:
            async with self._client() as client:
                response = await client.post(f"{self.base_url}/embeddings", json={"model": self.model, "input": texts},
                                             headers=self._headers(), timeout=self.timeout)
            data = response.json().get("data") if response.status_code < 400 else None
        except (httpx.HTTPError, ValueError, AttributeError):
            return None
        if not isinstance(data, list) or len(data) != len(texts):
            return None
        try:
            return [[float(x) for x in row["embedding"]] for row in sorted(data, key=lambda r: r.get("index", 0))]
        except (KeyError, TypeError, ValueError):
            return None

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        tools: Optional[list[dict[str, Any]]] = None,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
    ) -> ChatResult:
        error = self.configuration_error()
        if error:
            return ChatResult(ok=False, error=error, provider=self.name, model=self.model)

        payload = self._base_payload([_serialise(m) for m in messages], temperature, max_output_tokens)
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        body, failure, _ = await self._post(payload)
        if failure:
            logger.warning("LLM chat failed: %s", failure)
            return ChatResult(ok=False, error=failure, provider=self.name, model=self.model)

        choice = body["choices"][0] or {}
        message = choice.get("message") or {}
        calls = [_parse_tool_call(raw) for raw in message.get("tool_calls") or []]
        content = message.get("content")
        if not calls and not (content or "").strip():
            return ChatResult(
                ok=False, error=f"{self.name} returned an empty answer", provider=self.name,
                model=body.get("model") or self.model,
            )
        return ChatResult(
            ok=True,
            content=content,
            tool_calls=calls,
            provider=self.name,
            model=body.get("model") or self.model,
            finish_reason=choice.get("finish_reason"),
            meta={"usage": body.get("usage") or {}},
        )


_POOLS: dict[tuple[int, str], httpx.AsyncClient] = {}
_GATES: dict[int, asyncio.Semaphore] = {}  # per event loop: at most AI_MAX_CONCURRENT_CALLS calls in flight
MAX_ATTEMPTS = 3  # the first call and up to two retries
MAX_RETRY_AFTER_SECONDS = 30.0
RETRY_BACKOFF_SECONDS = 2.0  # outages: 2 s, then 6 s
RATE_LIMIT_BACKOFF_SECONDS = 5.0  # a rate limit that gives no wait: 5 s, then 10 s
_WAIT_HINTS = (
    re.compile(r'"?retry_?delay"?\s*[:=]\s*"?(\d+(?:\.\d+)?)s', re.I),  # Gemini: "retryDelay": "23s"
    re.compile(r"try again in\s+(?:(\d+)m)?\s*(\d+(?:\.\d+)?)s", re.I),  # Groq: "Please try again in 7.5s" / "1m2s"
)


def _wait_hint(response: httpx.Response) -> Optional[float]:
    """The wait the provider asks for, from the Retry-After header or the error text."""
    try:
        return float(response.headers.get("retry-after", ""))
    except ValueError:
        pass
    text = response.text or ""
    if re.search(r"try again in\s+\d+h|per[- ]day|daily", text, re.I):
        return float("inf")  # a daily quota does not clear in seconds
    match = _WAIT_HINTS[0].search(text)
    if match:
        return float(match.group(1))
    match = _WAIT_HINTS[1].search(text)
    if match:
        return 60 * float(match.group(1) or 0) + float(match.group(2))
    return None


def _retry_wait(response: httpx.Response, attempt: int = 0) -> Optional[float]:
    """Seconds to wait before retry number `attempt + 1`, or None when this response should not be retried."""
    if response.status_code in (502, 503, 504):
        return RETRY_BACKOFF_SECONDS * 3 ** attempt
    if response.status_code != 429:
        return None
    hint = _wait_hint(response)
    seconds = RATE_LIMIT_BACKOFF_SECONDS * (attempt + 1) if hint is None else hint
    return seconds if 0 <= seconds <= MAX_RETRY_AFTER_SECONDS else None


def _serialise(message: ChatMessage) -> dict[str, Any]:
    if message.role == "tool":
        return {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.content or ""}
    data: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_calls:
        data["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": call.raw_arguments or json.dumps(call.arguments),
                },
            }
            for call in message.tool_calls
        ]
    return data


def _parse_tool_call(raw: dict[str, Any]) -> ToolCall:
    function = raw.get("function") or {}
    raw_arguments = function.get("arguments") or ""
    try:
        arguments = json.loads(raw_arguments) if raw_arguments else {}
        if not isinstance(arguments, dict):
            arguments = {}
    except (TypeError, ValueError):
        arguments = {}
    return ToolCall(
        id=str(raw.get("id") or ""),
        name=str(function.get("name") or ""),
        arguments=arguments,
        raw_arguments=raw_arguments if isinstance(raw_arguments, str) else json.dumps(raw_arguments),
    )


def _error_detail(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    error = body.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or "")[:300]
    if isinstance(error, str):
        return error[:300]
    return ""
