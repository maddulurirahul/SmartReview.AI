"""Shared, credential-safe HTTP client for SerpApi search endpoints."""

from __future__ import annotations

import json
import socket
import ssl
from collections.abc import Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import certifi


SERPAPI_ENDPOINT = "https://serpapi.com/search.json"


class SerpApiError(RuntimeError):
    """Base exception for SerpApi request failures."""


class SerpApiConfigurationError(SerpApiError):
    """Raised when the SerpApi key is missing or request options are invalid."""


class SerpApiAuthenticationError(SerpApiError):
    """Raised when SerpApi rejects the configured API key."""


class SerpApiRateLimitError(SerpApiError):
    """Raised when SerpApi reports a quota or rate limit."""


class SerpApiConnectionError(SerpApiError):
    """Raised when a SerpApi request cannot reach the provider."""


class SerpApiResponseError(SerpApiError):
    """Raised when SerpApi returns an invalid or unusable response."""


def search_serpapi(
    parameters: Mapping[str, str | int | bool],
    *,
    api_key: str,
    timeout: int,
) -> dict[str, Any]:
    """Make one documented SerpApi request without exposing its API key."""
    if not isinstance(api_key, str) or not api_key.strip():
        raise SerpApiConfigurationError(
            "SerpApi is not configured. Set SERPAPI_API_KEY in the local .env file."
        )
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
        raise SerpApiConfigurationError("SerpApi timeout must be a positive integer.")

    query_parameters = dict(parameters)
    query_parameters["api_key"] = api_key.strip()
    request = Request(
        f"{SERPAPI_ENDPOINT}?{urlencode(query_parameters)}",
        headers={"Accept": "application/json"},
        method="GET",
    )

    try:
        context = ssl.create_default_context(cafile=certifi.where())
        with urlopen(request, timeout=timeout, context=context) as response:
            body = response.read()
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise SerpApiAuthenticationError(
                "SerpApi rejected the configured API key. Check SERPAPI_API_KEY."
            ) from exc
        if exc.code == 429:
            raise SerpApiRateLimitError(
                "SerpApi search quota or rate limit has been reached."
            ) from exc
        raise SerpApiResponseError(
            f"SerpApi returned HTTP {exc.code}."
        ) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise SerpApiConnectionError(
            "The SerpApi request timed out. Please try again."
        ) from exc
    except URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise SerpApiConnectionError(
                "The SerpApi request timed out. Please try again."
            ) from exc
        raise SerpApiConnectionError(
            "Could not connect to SerpApi. Check the network and retry."
        ) from exc
    except ssl.SSLError as exc:
        raise SerpApiConnectionError(
            "A secure connection to SerpApi could not be established."
        ) from exc
    except OSError as exc:
        raise SerpApiConnectionError(
            "The SerpApi request could not be completed. Check the network and retry."
        ) from exc

    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SerpApiResponseError("SerpApi returned invalid JSON.") from exc

    if not isinstance(payload, dict):
        raise SerpApiResponseError(
            "SerpApi returned an unexpected response format."
        )

    provider_error = payload.get("error")
    if provider_error:
        error_text = str(provider_error).casefold()
        if "api key" in error_text or "unauthorized" in error_text:
            raise SerpApiAuthenticationError(
                "SerpApi rejected the configured API key. Check SERPAPI_API_KEY."
            )
        if "rate limit" in error_text or "out of searches" in error_text:
            raise SerpApiRateLimitError(
                "SerpApi search quota or rate limit has been reached."
            )
        raise SerpApiResponseError(
            "SerpApi reported an error while processing the request."
        )

    return payload
