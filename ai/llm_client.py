"""Free-tier LLM REST client (Google Gemini primary, Groq optional) with retries."""

import logging
import os

import requests

from etl.utils.retry import retry_operation

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
LLM_RETRY_DELAY = 2


class LLMError(RuntimeError):
    """Base error for LLM client failures."""


class LLMConfigError(LLMError):
    """Raised when no free-tier LLM API key is configured."""


class LLMTransientError(LLMError):
    """Raised on retryable rate-limit (429), 5xx, or network errors."""


def _post_with_retry(url: str, headers: dict, json_body: dict, timeout_seconds: int = 30) -> dict:
    def _send():
        try:
            resp = requests.post(url, headers=headers, json=json_body, timeout=timeout_seconds)
        except requests.RequestException as exc:
            raise LLMTransientError(f"LLM network error: {exc}") from exc

        if resp.status_code == 429 or resp.status_code >= 500:
            raise LLMTransientError(
                f"LLM temporary error (status={resp.status_code}): {resp.text[:300]}"
            )
        if resp.status_code >= 400:
            raise LLMError(f"LLM API error (status={resp.status_code}): {resp.text[:300]}")
        return resp.json()

    return retry_operation(
        _send,
        max_attempts=3,
        delay=LLM_RETRY_DELAY,
        retry_exceptions=(LLMTransientError,),
    )


def call_gemini(
    prompt: str,
    system_instruction: str = "",
    api_key: str | None = None,
    model: str | None = None,
    timeout_seconds: int = 30,
) -> str:
    """Call Google Gemini Free Tier generateContent endpoint via x-goog-api-key header."""
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not key:
        raise LLMConfigError("GEMINI_API_KEY is not set.")

    chosen_model = (model or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": key,
    }
    body: dict = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    if system_instruction:
        body["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    data = _post_with_retry(url, headers, body, timeout_seconds=timeout_seconds)
    candidates = data.get("candidates") or []
    if not candidates:
        raise LLMError("Gemini returned no candidates.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise LLMError("Gemini returned an empty text response.")
    return text


def call_groq(
    prompt: str,
    system_instruction: str = "",
    api_key: str | None = None,
    model: str | None = None,
    timeout_seconds: int = 30,
) -> str:
    """Call Groq Free Tier OpenAI-compatible chat completions endpoint."""
    key = (api_key or os.getenv("GROQ_API_KEY", "")).strip()
    if not key:
        raise LLMConfigError("GROQ_API_KEY is not set.")

    chosen_model = (model or os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)).strip()
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
    }
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": prompt})

    body = {"model": chosen_model, "messages": messages, "temperature": 0.1}
    data = _post_with_retry(url, headers, body, timeout_seconds=timeout_seconds)
    choices = data.get("choices") or []
    if not choices:
        raise LLMError("Groq returned no choices.")
    text = ((choices[0].get("message") or {}).get("content") or "").strip()
    if not text:
        raise LLMError("Groq returned an empty response.")
    return text


def generate_text(prompt: str, system_instruction: str = "") -> tuple[str, str]:
    """Dispatch to configured free-tier LLM provider, returning (provider_name, text)."""
    preferred = os.getenv("AI_PROVIDER", "").strip().lower()

    if preferred == "groq":
        return "groq", call_groq(prompt, system_instruction=system_instruction)
    if preferred == "gemini":
        return "gemini", call_gemini(prompt, system_instruction=system_instruction)

    if os.getenv("GEMINI_API_KEY", "").strip():
        return "gemini", call_gemini(prompt, system_instruction=system_instruction)
    if os.getenv("GROQ_API_KEY", "").strip():
        return "groq", call_groq(prompt, system_instruction=system_instruction)

    raise LLMConfigError("Set GEMINI_API_KEY or GROQ_API_KEY in .env to enable LLM synthesis.")
