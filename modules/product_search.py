"""SerpApi-backed product search and provider-result normalization."""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Mapping
from typing import Any, Protocol
from urllib.parse import urlsplit

from config.settings import (
    PRODUCT_SEARCH_TIMEOUT_SECONDS,
    SERPAPI_API_KEY,
)
from modules.serpapi_client import (
    SERPAPI_ENDPOINT,
    SerpApiAuthenticationError,
    SerpApiConfigurationError,
    SerpApiConnectionError,
    SerpApiError,
    SerpApiRateLimitError,
    SerpApiResponseError,
    search_serpapi,
)


SERPAPI_PROVIDER_ID = "serpapi_google_shopping"
MAX_PRODUCT_QUERY_LENGTH = 200
MAX_PRODUCT_RESULTS = 10
logger = logging.getLogger(__name__)


ProductSearchError = SerpApiError
ProductSearchConfigurationError = SerpApiConfigurationError
ProductSearchAuthenticationError = SerpApiAuthenticationError
ProductSearchRateLimitError = SerpApiRateLimitError
ProductSearchConnectionError = SerpApiConnectionError
ProductSearchResponseError = SerpApiResponseError


class ProductSearchInputError(ValueError):
    """Raised when a product query is invalid."""


class ProductSearchProvider(Protocol):
    """Interface implemented by product search providers."""

    provider_id: str

    def search(self, product_name: str) -> list[dict[str, Any]]:
        """Return provider-specific search results."""


ProductResult = dict[str, str | None]


def _validate_query(product_name: str) -> str:
    if not isinstance(product_name, str):
        raise ProductSearchInputError("Enter a product name using text.")
    query = product_name.strip()
    if not query:
        raise ProductSearchInputError("Enter a product name before searching.")
    if len(query) > MAX_PRODUCT_QUERY_LENGTH:
        raise ProductSearchInputError(
            f"Product names must be {MAX_PRODUCT_QUERY_LENGTH} characters or fewer."
        )
    return query


def is_valid_http_url(value: object) -> bool:
    """Return whether a value is a credential-free HTTP or HTTPS URL."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlsplit(value.strip())
        hostname = (parsed.hostname or "").rstrip(".").casefold()
        if not hostname or hostname == "localhost" or hostname.endswith(
            (".localhost", ".local")
        ):
            return False
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            return False
        return (
            parsed.scheme.lower() in {"http", "https"}
            and parsed.username is None
            and parsed.password is None
        )
    except ValueError:
        return False


def _optional_text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _first_safe_url(*values: object) -> str | None:
    for value in values:
        if is_valid_http_url(value):
            return value.strip()
    return None


def validate_product_result(product: Mapping[str, Any]) -> bool:
    """Validate a normalized product before it is displayed or stored."""
    if not isinstance(product, Mapping):
        raise ProductSearchResponseError(
            "Product result must be a mapping of normalized fields."
        )
    for field in ("product_id", "name", "provider"):
        value = product.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ProductSearchResponseError(
                f"Product result is missing a valid {field}."
            )

    optional_fields = (
        "brand",
        "image_url",
        "price",
        "currency",
        "platform",
        "product_url",
    )
    for field in optional_fields:
        value = product.get(field)
        if value is not None and not isinstance(value, str):
            raise ProductSearchResponseError(
                f"Product result has an invalid {field} value."
            )

    for field in ("image_url", "product_url"):
        value = product.get(field)
        if value is not None and not is_valid_http_url(value):
            raise ProductSearchResponseError(
                f"Product result has an unsafe {field}."
            )
    return True


def normalize_product_result(
    raw_result: Mapping[str, Any],
    provider_id: str = SERPAPI_PROVIDER_ID,
) -> ProductResult:
    """Map one SerpApi result to the common product shape.

    Missing optional values remain ``None``. Unsafe or non-HTTP URLs are
    discarded instead of being displayed.
    """
    if not isinstance(raw_result, Mapping):
        raise ProductSearchResponseError(
            "The product provider returned an invalid result entry."
        )

    product_id = _optional_text(raw_result.get("product_id"))
    name = _optional_text(raw_result.get("title")) or _optional_text(
        raw_result.get("name")
    )
    if not product_id or not name:
        raise ProductSearchResponseError(
            "A product result did not include a provider ID and product name."
        )

    result: ProductResult = {
        "product_id": product_id,
        "name": name,
        "brand": _optional_text(raw_result.get("brand")),
        "image_url": _first_safe_url(
            raw_result.get("thumbnail"),
            raw_result.get("image_url"),
        ),
        "price": _optional_text(raw_result.get("price")),
        "currency": _optional_text(raw_result.get("currency")),
        "platform": _optional_text(
            raw_result.get("source") or raw_result.get("platform")
        ),
        "product_url": _first_safe_url(
            raw_result.get("product_link"),
            raw_result.get("link"),
            raw_result.get("product_url"),
        ),
        "provider": provider_id,
    }
    validate_product_result(result)
    return result


class SerpApiGoogleShoppingProvider:
    """Search Google Shopping results through SerpApi's documented API."""

    provider_id = SERPAPI_PROVIDER_ID

    def __init__(
        self,
        api_key: str | None = None,
        timeout: int = PRODUCT_SEARCH_TIMEOUT_SECONDS,
    ) -> None:
        self._api_key = SERPAPI_API_KEY if api_key is None else api_key.strip()
        if timeout <= 0:
            raise ValueError("Product search timeout must be a positive number.")
        self._timeout = timeout

    def search(self, product_name: str) -> list[dict[str, Any]]:
        query = _validate_query(product_name)
        payload = search_serpapi(
            {
                "engine": "google_shopping",
                "q": query,
                "gl": "in",
                "hl": "en",
            },
            api_key=self._api_key,
            timeout=self._timeout,
        )

        results = payload.get("shopping_results")
        if not isinstance(results, list):
            raise ProductSearchResponseError(
                "SerpApi response did not contain a shopping results list."
            )
        return results


def get_available_providers() -> list[str]:
    """Return supported providers that have the required credentials configured."""
    if SERPAPI_API_KEY.strip():
        return [SERPAPI_PROVIDER_ID]
    return []


def _resolve_provider(
    provider: ProductSearchProvider | str | None,
) -> ProductSearchProvider:
    if provider is None or provider == SERPAPI_PROVIDER_ID:
        return SerpApiGoogleShoppingProvider()
    if isinstance(provider, str):
        raise ProductSearchConfigurationError(
            f"Unsupported product search provider: {provider}."
        )
    if not callable(getattr(provider, "search", None)) or not isinstance(
        getattr(provider, "provider_id", None), str
    ):
        raise ProductSearchConfigurationError(
            "The selected product search provider does not implement the provider interface."
        )
    return provider


def search_products(
    product_name: str,
    provider: ProductSearchProvider | str | None = None,
) -> list[ProductResult]:
    """Search products and return validated, normalized listings.

    No review collection or analysis is performed by this function.
    """
    query = _validate_query(product_name)
    selected_provider = _resolve_provider(provider)
    raw_results = selected_provider.search(query)
    if not isinstance(raw_results, list):
        raise ProductSearchResponseError(
            "The product search provider returned an invalid results list."
        )

    normalized_results: list[ProductResult] = []
    skipped_results = 0
    for result in raw_results[:MAX_PRODUCT_RESULTS]:
        try:
            normalized_results.append(
                normalize_product_result(result, selected_provider.provider_id)
            )
        except ProductSearchResponseError:
            skipped_results += 1

    if skipped_results:
        logger.warning(
            "Skipped %d malformed product search result(s).",
            skipped_results,
        )
    if skipped_results and not normalized_results:
        raise ProductSearchResponseError(
            "The product provider returned no usable product listings."
        )
    return normalized_results
