"""SerpApi Google Maps search and restaurant-result normalization."""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any

from config.settings import PRODUCT_SEARCH_TIMEOUT_SECONDS, SERPAPI_API_KEY
from modules.product_search import is_valid_http_url
from modules.serpapi_client import (
    SerpApiAuthenticationError,
    SerpApiConfigurationError,
    SerpApiConnectionError,
    SerpApiError,
    SerpApiRateLimitError,
    SerpApiResponseError,
    search_serpapi,
)


RestaurantSearchError = SerpApiError
RestaurantSearchConfigurationError = SerpApiConfigurationError
RestaurantSearchAuthenticationError = SerpApiAuthenticationError
RestaurantSearchRateLimitError = SerpApiRateLimitError
RestaurantSearchConnectionError = SerpApiConnectionError
RestaurantSearchResponseError = SerpApiResponseError
MAX_RESTAURANT_QUERY_LENGTH = 200
MAX_RESTAURANT_RESULTS = 10
logger = logging.getLogger(__name__)


class RestaurantSearchInputError(ValueError):
    """Raised when a restaurant search query is invalid."""


RestaurantResult = dict[str, Any]


def _validate_query(query: str) -> str:
    if not isinstance(query, str):
        raise RestaurantSearchInputError("Enter a restaurant name using text.")
    cleaned = query.strip()
    if not cleaned:
        raise RestaurantSearchInputError("Enter a restaurant name before searching.")
    if len(cleaned) > MAX_RESTAURANT_QUERY_LENGTH:
        raise RestaurantSearchInputError(
            f"Restaurant names must be {MAX_RESTAURANT_QUERY_LENGTH} characters or fewer."
        )
    return cleaned


def _optional_text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _optional_rating(value: object) -> float | None:
    if isinstance(value, int) and not isinstance(value, bool):
        is_valid = 1 <= value <= 5
    elif isinstance(value, float):
        is_valid = math.isfinite(value) and 1.0 <= value <= 5.0
    else:
        is_valid = False
    if not is_valid:
        return None
    return float(value)


def _optional_count(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def normalize_restaurant_result(raw: Mapping[str, Any]) -> RestaurantResult:
    """Normalize one Google Maps result, retaining available identifiers."""
    if not isinstance(raw, Mapping):
        raise RestaurantSearchResponseError(
            "Google Maps returned an invalid restaurant result."
        )

    name = _optional_text(raw.get("title")) or _optional_text(raw.get("name"))
    place_id = _optional_text(raw.get("place_id"))
    data_id = _optional_text(raw.get("data_id"))
    restaurant_id = data_id or place_id
    if not name or not restaurant_id:
        raise RestaurantSearchResponseError(
            "A restaurant result did not include a name and Maps identifier."
        )

    reviews_link = raw.get("reviews_link")
    if not is_valid_http_url(reviews_link):
        reviews_link = None
    website = raw.get("website")
    if not is_valid_http_url(website):
        website = None
    maps_url = raw.get("link")
    if not is_valid_http_url(maps_url):
        maps_url = None

    return {
        "restaurant_id": restaurant_id,
        "place_id": place_id,
        "data_id": data_id,
        "name": name,
        "address": _optional_text(raw.get("address")),
        "category": _optional_text(raw.get("type")),
        "rating": _optional_rating(raw.get("rating")),
        "review_count": _optional_count(raw.get("reviews")),
        "source_name": "Google Maps",
        "source_url": reviews_link,
        "website": website,
        "maps_url": maps_url,
    }


def search_restaurants(query: str) -> list[RestaurantResult]:
    """Find restaurant listings from the documented Google Maps API."""
    cleaned_query = _validate_query(query)
    payload = search_serpapi(
        {
            "engine": "google_maps",
            "type": "search",
            "q": cleaned_query,
            "hl": "en",
            "gl": "in",
        },
        api_key=SERPAPI_API_KEY,
        timeout=PRODUCT_SEARCH_TIMEOUT_SECONDS,
    )
    results = payload.get("local_results")
    if not isinstance(results, list):
        raise RestaurantSearchResponseError(
            "Google Maps returned an invalid local results list."
        )

    normalized_results: list[RestaurantResult] = []
    skipped_results = 0
    for result in results[:MAX_RESTAURANT_RESULTS]:
        try:
            normalized_results.append(normalize_restaurant_result(result))
        except RestaurantSearchResponseError:
            skipped_results += 1

    if skipped_results:
        logger.warning(
            "Skipped %d malformed restaurant search result(s).",
            skipped_results,
        )
    if skipped_results and not normalized_results:
        raise RestaurantSearchResponseError(
            "Google Maps returned no usable restaurant listings."
        )
    return normalized_results
