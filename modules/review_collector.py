"""Collect real product and restaurant reviews through SerpApi."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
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


ReviewCollectionError = SerpApiError
ReviewCollectionConfigurationError = SerpApiConfigurationError
ReviewCollectionAuthenticationError = SerpApiAuthenticationError
ReviewCollectionRateLimitError = SerpApiRateLimitError
ReviewCollectionConnectionError = SerpApiConnectionError
ReviewCollectionResponseError = SerpApiResponseError
MAX_REVIEW_COUNT = 10
MAX_REVIEW_PAGES = 10


class ReviewCollectionInputError(ValueError):
    """Raised when a review-collection request is invalid."""


@dataclass(frozen=True)
class ReviewCollectionResult:
    """Unique review records and the exact duplicate count removed."""

    reviews: list[dict[str, Any]]
    duplicate_reviews_removed: int


def _validate_limit(limit: int) -> int:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit not in (5, MAX_REVIEW_COUNT)
    ):
        raise ReviewCollectionInputError(
            "The review count must be either 5 or 10."
        )
    return limit


def _review_text(raw: Mapping[str, Any]) -> str | None:
    text = raw.get("text") or raw.get("snippet")
    if not isinstance(text, str):
        extracted = raw.get("extracted_snippet")
        if isinstance(extracted, Mapping):
            text = extracted.get("original")
    if not isinstance(text, str) or not text.strip():
        return None
    return text.strip()


def _normalize_review(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        raise ReviewCollectionResponseError(
            "The review provider returned a malformed review entry."
        )

    text = _review_text(raw)
    if text is None:
        return None

    rating_value = raw.get("rating")
    if isinstance(rating_value, int) and not isinstance(rating_value, bool):
        rating_is_valid = 1 <= rating_value <= 5
    elif isinstance(rating_value, float):
        rating_is_valid = math.isfinite(rating_value) and 1.0 <= rating_value <= 5.0
    else:
        rating_is_valid = False
    if not rating_is_valid:
        rating = None
    else:
        rating = float(rating_value)

    source_name = raw.get("source")
    if not isinstance(source_name, str) or not source_name.strip():
        source_name = None
    else:
        source_name = source_name.strip()

    source_url = raw.get("link") or raw.get("review_link")
    if not is_valid_http_url(source_url):
        source_url = None
    else:
        source_url = source_url.strip()

    return {
        "review_text": text,
        "rating": rating,
        "source_name": source_name,
        "source_url": source_url,
    }


def _review_identity(review: Mapping[str, Any]) -> str:
    text = review.get("review_text")
    if not isinstance(text, str):
        return ""
    return " ".join(text.split()).casefold()


def deduplicate_reviews(
    reviews: Sequence[Mapping[str, Any]],
    limit: int | None = None,
) -> ReviewCollectionResult:
    """Remove exact text duplicates while retaining first-seen review details."""
    if limit is not None and (
        isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
    ):
        raise ReviewCollectionInputError("The review limit must be positive.")

    unique_reviews: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates_removed = 0
    for review in reviews:
        identity = _review_identity(review)
        if not identity:
            continue
        if identity in seen:
            duplicates_removed += 1
            continue
        seen.add(identity)
        unique_reviews.append(dict(review))
        if limit is not None and len(unique_reviews) == limit:
            break
    return ReviewCollectionResult(unique_reviews, duplicates_removed)


def collect_product_reviews(
    product: Mapping[str, Any],
    limit: int,
) -> ReviewCollectionResult:
    """Fetch available Google product reviews for a selected product ID."""
    review_limit = _validate_limit(limit)
    product_id = product.get("product_id")
    if not isinstance(product_id, str) or not product_id.strip():
        raise ReviewCollectionInputError(
            "Select a valid product before collecting reviews."
        )

    payload = search_serpapi(
        {
            "engine": "google_product",
            "product_id": product_id.strip(),
            "offer_view": "true",
            "gl": "in",
            "hl": "en",
        },
        api_key=SERPAPI_API_KEY,
        timeout=PRODUCT_SEARCH_TIMEOUT_SECONDS,
    )
    product_results = payload.get("product_results")
    if not isinstance(product_results, Mapping):
        raise ReviewCollectionResponseError(
            "Google Product returned an invalid product result."
        )
    raw_reviews = product_results.get("user_reviews", [])
    if not isinstance(raw_reviews, list):
        raise ReviewCollectionResponseError(
            "Google Product returned an invalid user reviews list."
        )
    normalized = [
        review
        for item in raw_reviews
        if (review := _normalize_review(item)) is not None
    ]
    return deduplicate_reviews(normalized, limit=review_limit)


def collect_restaurant_reviews(
    restaurant: Mapping[str, Any],
    limit: int,
) -> ReviewCollectionResult:
    """Fetch Google Maps reviews, following supported review-page tokens."""
    review_limit = _validate_limit(limit)
    data_id = restaurant.get("data_id")
    place_id = restaurant.get("place_id")
    if isinstance(data_id, str) and data_id.strip():
        identity_parameter = {"data_id": data_id.strip()}
    elif isinstance(place_id, str) and place_id.strip():
        identity_parameter = {"place_id": place_id.strip()}
    else:
        raise ReviewCollectionInputError(
            "Select a restaurant with a valid Google Maps identifier."
        )

    reviews: list[dict[str, Any]] = []
    seen_reviews: set[str] = set()
    duplicates_removed = 0
    next_page_token: str | None = None
    seen_page_tokens: set[str] = set()

    for _ in range(MAX_REVIEW_PAGES):
        parameters: dict[str, str | int] = {
            "engine": "google_maps_reviews",
            "num": max(1, review_limit - len(reviews)),
            "hl": "en",
            **identity_parameter,
        }
        if next_page_token:
            parameters["next_page_token"] = next_page_token
        payload = search_serpapi(
            parameters,
            api_key=SERPAPI_API_KEY,
            timeout=PRODUCT_SEARCH_TIMEOUT_SECONDS,
        )

        raw_reviews = payload.get("reviews", [])
        if not isinstance(raw_reviews, list):
            raise ReviewCollectionResponseError(
                "Google Maps Reviews returned an invalid reviews list."
            )
        for item in raw_reviews:
            review = _normalize_review(item)
            if review is None:
                continue
            identity = _review_identity(review)
            if identity in seen_reviews:
                duplicates_removed += 1
                continue
            seen_reviews.add(identity)
            reviews.append(review)
            if len(reviews) == review_limit:
                break

        if len(reviews) == review_limit:
            break
        pagination = payload.get("serpapi_pagination", {})
        if not isinstance(pagination, Mapping):
            raise ReviewCollectionResponseError(
                "Google Maps Reviews returned invalid pagination data."
            )
        token = pagination.get("next_page_token")
        if not isinstance(token, str) or not token.strip():
            break
        token = token.strip()
        if token in seen_page_tokens:
            raise ReviewCollectionResponseError(
                "Google Maps Reviews returned a repeated pagination token."
            )
        seen_page_tokens.add(token)
        next_page_token = token

    return ReviewCollectionResult(reviews, duplicates_removed)
