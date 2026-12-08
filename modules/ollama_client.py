"""HTTP client for the local Ollama API."""

from __future__ import annotations

import json
import math
import socket
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from config.settings import (
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_TIMEOUT_SECONDS,
)


class OllamaError(RuntimeError):
    """Base exception for Ollama client errors."""


class OllamaConnectionError(OllamaError):
    """Raised when the local Ollama service cannot be reached."""


class OllamaHTTPError(OllamaError):
    """Raised when Ollama returns an unsuccessful HTTP status."""

    def __init__(self, status_code: int, response_body: str) -> None:
        self.status_code = status_code
        self.response_body = response_body[:500]
        detail = self.response_body.strip() or "empty response body"
        super().__init__(f"Ollama returned HTTP {status_code}: {detail}")


class OllamaModelNotFoundError(OllamaError):
    """Raised when the configured model is not available locally."""


class OllamaResponseError(OllamaError):
    """Raised when Ollama returns an invalid or unusable response."""


def _request_json(
    path: str, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Send one local API request and return its JSON object."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"

    request = Request(
        f"{OLLAMA_BASE_URL}{path}",
        data=data,
        headers=headers,
        method="POST" if data is not None else "GET",
    )

    try:
        with urlopen(request, timeout=OLLAMA_TIMEOUT_SECONDS) as response:
            response_body = response.read()
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise OllamaHTTPError(exc.code, body) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise OllamaConnectionError(
            f"Timed out connecting to Ollama at {OLLAMA_BASE_URL}."
        ) from exc
    except URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise OllamaConnectionError(
                f"Timed out connecting to Ollama at {OLLAMA_BASE_URL}."
            ) from exc
        raise OllamaConnectionError(
            f"Could not connect to Ollama at {OLLAMA_BASE_URL}: {reason}"
        ) from exc

    try:
        result = json.loads(response_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise OllamaResponseError(
            f"Ollama returned invalid JSON for {path}."
        ) from exc

    if not isinstance(result, dict):
        raise OllamaResponseError(
            f"Ollama returned an unexpected response for {path}; expected a JSON object."
        )
    return result


def list_available_models() -> list[str]:
    """Return local model names, raising an error if the API response is invalid."""
    result = _request_json("/api/tags")
    models = result.get("models")
    if not isinstance(models, list):
        raise OllamaResponseError(
            "Ollama's model-list response did not contain a models list."
        )

    names: list[str] = []
    for model in models:
        if not isinstance(model, dict):
            raise OllamaResponseError(
                "Ollama's model-list response contained an invalid model entry."
            )
        name = model.get("name")
        if not isinstance(name, str) or not name.strip():
            raise OllamaResponseError(
                "Ollama's model-list response contained a model without a valid name."
            )
        names.append(name)
    return names


def verify_connection() -> bool:
    """Return True when the Ollama model-list endpoint responds successfully."""
    list_available_models()
    return True


def is_model_available(model_name: str | None = None) -> bool:
    """Check for an exact local model-name match."""
    target = OLLAMA_MODEL if model_name is None else model_name
    if not isinstance(target, str) or not target.strip():
        raise ValueError("model_name must be a non-empty string.")
    return target.strip() in list_available_models()


def _model_not_found_error(model_name: str) -> OllamaModelNotFoundError:
    return OllamaModelNotFoundError(
        f"Model '{model_name}' is not available locally. "
        f"If you want to install it, run `ollama pull {model_name}` manually."
    )


def generate_response(
    prompt: str,
    system_prompt: str | None = None,
    temperature: float | None = None,
) -> str:
    """Generate and return one complete assistant response from the configured model.

    Raises ValueError for empty input and OllamaError subclasses for service,
    model, HTTP, or response failures.
    """
    if not isinstance(prompt, str):
        raise TypeError("prompt must be a string.")
    if not prompt.strip():
        raise ValueError("prompt must not be empty.")
    if system_prompt is not None and not isinstance(system_prompt, str):
        raise TypeError("system_prompt must be a string or None.")
    if temperature is not None:
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
            raise TypeError("temperature must be a number or None.")
        if not 0.0 <= temperature <= 1.0 or not math.isfinite(temperature):
            raise ValueError("temperature must be between 0.0 and 1.0.")

    messages: list[dict[str, str]] = []
    if system_prompt is not None and system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload: dict[str, Any] = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
    }
    if temperature is not None:
        payload["options"] = {"temperature": float(temperature)}

    try:
        result = _request_json("/api/chat", payload)
    except OllamaHTTPError as exc:
        body = exc.response_body.casefold()
        if exc.status_code == 404 and "model" in body and "not found" in body:
            raise _model_not_found_error(OLLAMA_MODEL) from exc
        raise

    message = result.get("message")
    if not isinstance(message, dict):
        raise OllamaResponseError(
            "Ollama's chat response did not contain a message object."
        )
    if message.get("role") != "assistant":
        raise OllamaResponseError(
            "Ollama's chat response message was not from the assistant."
        )

    content = message.get("content")
    if not isinstance(content, str):
        raise OllamaResponseError(
            "Ollama's assistant message did not contain text content."
        )
    content = content.strip()
    if not content:
        raise OllamaResponseError("Ollama returned an empty assistant response.")
    return content
