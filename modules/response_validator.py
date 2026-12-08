"""Parsing and validation for structured review-analysis responses."""

from __future__ import annotations

import json
import math
import re
from typing import Any


class AnalysisResponseValidationError(ValueError):
    """Raised when an AI response does not match the analysis schema."""


_REQUIRED_FIELDS = (
    "overall_sentiment",
    "estimated_rating",
    "summary",
    "top_positives",
    "top_negatives",
    "customer_pain_points",
    "business_suggestions",
    "best_for",
    "keywords",
)
_LIST_FIELDS = (
    "top_positives",
    "top_negatives",
    "customer_pain_points",
    "business_suggestions",
    "best_for",
    "keywords",
)
_ALLOWED_SENTIMENTS = {"Positive", "Neutral", "Negative", "Mixed"}


def parse_analysis_response(response: str) -> dict[str, Any]:
    """Parse JSON text, optionally removing one surrounding Markdown fence."""
    if not isinstance(response, str) or not response.strip():
        raise AnalysisResponseValidationError("The AI response is empty.")

    content = response.strip()
    if content.startswith("```"):
        match = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```",
            content,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if match is None:
            raise AnalysisResponseValidationError(
                "The AI response has an invalid Markdown code fence."
            )
        content = match.group(1).strip()

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise AnalysisResponseValidationError(
            f"The AI response is not valid JSON: {exc.msg}."
        ) from exc

    return validate_analysis_data(parsed)


def validate_analysis_data(data: Any) -> dict[str, Any]:
    """Validate and normalize a decoded analysis object."""
    if not isinstance(data, dict):
        raise AnalysisResponseValidationError(
            "The analysis response must be a JSON object."
        )

    missing = [field for field in _REQUIRED_FIELDS if field not in data]
    if missing:
        raise AnalysisResponseValidationError(
            "The analysis response is missing required fields: "
            + ", ".join(missing)
            + "."
        )

    unexpected = [field for field in data if field not in _REQUIRED_FIELDS]
    if unexpected:
        raise AnalysisResponseValidationError(
            "The analysis response contains unsupported fields: "
            + ", ".join(str(field) for field in unexpected)
            + "."
        )

    sentiment = data["overall_sentiment"]
    if not isinstance(sentiment, str) or sentiment not in _ALLOWED_SENTIMENTS:
        raise AnalysisResponseValidationError(
            "overall_sentiment must be Positive, Neutral, Negative, or Mixed."
        )

    rating = data["estimated_rating"]
    if (
        isinstance(rating, bool)
        or not isinstance(rating, (int, float))
        or not 1.0 <= rating <= 5.0
        or not math.isfinite(rating)
    ):
        raise AnalysisResponseValidationError(
            "estimated_rating must be a number from 1.0 to 5.0."
        )

    summary = data["summary"]
    if not isinstance(summary, str) or not summary.strip():
        raise AnalysisResponseValidationError("summary must be a non-empty string.")

    validated: dict[str, Any] = {
        "overall_sentiment": sentiment,
        "estimated_rating": float(rating),
        "summary": summary.strip(),
    }

    for field in _LIST_FIELDS:
        values = data[field]
        if not isinstance(values, list):
            raise AnalysisResponseValidationError(f"{field} must be a list of strings.")
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise AnalysisResponseValidationError(
                f"{field} must contain only non-empty strings."
            )
        validated[field] = [value.strip() for value in values]

    return validated
