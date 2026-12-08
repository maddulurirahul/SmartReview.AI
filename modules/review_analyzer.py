"""Prepare reviews and analyze them with the configured local Ollama model."""

import json
import math
from collections.abc import Sequence
from pathlib import Path
from string import Template

from config.settings import PROJECT_ROOT
from modules.ollama_client import generate_response
from modules.response_validator import parse_analysis_response


class ReviewAnalysisInputError(ValueError):
    """Raised when review-analysis inputs are invalid."""


class ReviewAnalysisPromptError(RuntimeError):
    """Raised when an analysis prompt cannot be prepared."""


_ANALYSIS_PROMPT_FILES = {
    "Product": "product_prompt.txt",
    "Restaurant": "restaurant_prompt.txt",
    "Manual": "manual_prompt.txt",
}


def prepare_reviews(reviews: str | Sequence[str]) -> list[str]:
    """Split pasted lines or normalize a sequence, ignoring blank reviews."""
    if isinstance(reviews, str):
        source = reviews.splitlines()
    elif isinstance(reviews, Sequence):
        source = reviews
    else:
        raise ReviewAnalysisInputError(
            "Reviews must be pasted text or a sequence of review strings."
        )

    prepared: list[str] = []
    for review in source:
        if not isinstance(review, str):
            raise ReviewAnalysisInputError("Each review must be a string.")
        cleaned = review.strip()
        if cleaned:
            prepared.append(cleaned)
    return prepared


def build_analysis_prompt(
    reviews: Sequence[str],
    output_language: str = "English",
    analysis_type: str = "Manual",
) -> str:
    """Load the selected prompt and insert reviews as JSON-encoded data."""
    prepared = prepare_reviews(reviews)
    if not prepared:
        raise ReviewAnalysisInputError("Enter at least one non-empty review.")
    if not isinstance(output_language, str) or not output_language.strip():
        raise ReviewAnalysisInputError("Choose or enter an output language.")
    if (
        not isinstance(analysis_type, str)
        or analysis_type not in _ANALYSIS_PROMPT_FILES
    ):
        raise ReviewAnalysisInputError(
            "Analysis type must be Product, Restaurant, or Manual."
        )

    prompt_path = (
        Path(PROJECT_ROOT) / "prompts" / _ANALYSIS_PROMPT_FILES[analysis_type]
    )
    try:
        template_text = prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ReviewAnalysisPromptError(
            f"Could not read the {analysis_type.lower()} analysis prompt."
        ) from exc

    reviews_json = json.dumps(prepared, ensure_ascii=False, indent=2)
    try:
        return Template(template_text).substitute(
            output_language=output_language.strip(),
            reviews_json=reviews_json,
        )
    except (KeyError, ValueError) as exc:
        raise ReviewAnalysisPromptError(
            "The manual analysis prompt template is invalid or missing placeholders."
        ) from exc


def analyze_reviews(
    reviews: str | Sequence[str],
    output_language: str = "English",
    temperature: float = 0.2,
    analysis_type: str = "Manual",
) -> dict[str, object]:
    """Analyze supplied reviews with the selected prompt and validate the result."""
    prepared = prepare_reviews(reviews)
    if not prepared:
        raise ReviewAnalysisInputError("Enter at least one non-empty review.")
    if not isinstance(output_language, str) or not output_language.strip():
        raise ReviewAnalysisInputError("Choose or enter an output language.")
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
        raise ReviewAnalysisInputError("Temperature must be a number from 0.0 to 1.0.")
    if not 0.0 <= temperature <= 1.0 or not math.isfinite(temperature):
        raise ReviewAnalysisInputError("Temperature must be a number from 0.0 to 1.0.")

    prompt = build_analysis_prompt(
        prepared,
        output_language,
        analysis_type=analysis_type,
    )
    response = generate_response(prompt, temperature=float(temperature))
    return parse_analysis_response(response)


def request_ai_response(prompt: str, system_prompt: str | None = None) -> str:
    """Forward a prompt to the configured Ollama model.

    This generic Phase 3 helper remains available to other modules.
    """
    return generate_response(prompt, system_prompt=system_prompt)
