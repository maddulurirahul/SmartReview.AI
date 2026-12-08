"""Build JSON reports and render review-analysis results."""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

import streamlit as st
from streamlit.errors import StreamlitAPIException


logger = logging.getLogger(__name__)
_ANALYSIS_TYPES = {"Product", "Restaurant", "Manual"}
_ANALYSIS_LIST_FIELDS = (
    ("Top positive points", "top_positives"),
    ("Top negative points", "top_negatives"),
    ("Customer pain points", "customer_pain_points"),
    ("Business improvement suggestions", "business_suggestions"),
    ("Best for", "best_for"),
    ("Important keywords", "keywords"),
)


def build_review_records(reviews: Sequence[str]) -> list[dict[str, Any]]:
    """Represent manually supplied reviews without implying ratings or sources."""
    return [
        {
            "review_text": review,
            "rating": None,
            "source_name": None,
            "source_url": None,
        }
        for review in reviews
    ]


def _normalize_review_records(
    reviews: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    fields = ("review_text", "rating", "source_name", "source_url")
    return [{field: review.get(field) for field in fields} for review in reviews]


def _review_sources(
    reviews: Sequence[Mapping[str, Any]],
) -> list[dict[str, str | None]]:
    sources: list[dict[str, str | None]] = []
    seen: set[tuple[str | None, str | None]] = set()
    for review in reviews:
        name = review.get("source_name")
        url = review.get("source_url")
        source_name = name.strip() if isinstance(name, str) and name.strip() else None
        source_url = url.strip() if isinstance(url, str) and url.strip() else None
        if source_name is None and source_url is None:
            continue
        source = (source_name, source_url)
        if source in seen:
            continue
        seen.add(source)
        sources.append(
            {
                "source_name": source_name,
                "source_url": source_url,
            }
        )
    return sources


def build_report(
    *,
    search_query: str | None,
    analysis_type: str,
    product_or_restaurant_name: str | None = None,
    requested_review_count: int | None = None,
    collected_reviews: Sequence[Mapping[str, Any]] = (),
    analyzed_reviews: Sequence[Mapping[str, Any]] = (),
    successfully_collected_review_count: int | None = None,
    reviews_analyzed_count: int = 0,
    duplicate_reviews_removed: int = 0,
    analysis: Mapping[str, Any] | None = None,
    product_listing: Mapping[str, Any] | None = None,
    restaurant_listing: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create one export using only the explicitly supplied workflow data."""
    if analysis_type not in _ANALYSIS_TYPES:
        raise ValueError("analysis_type must be Product, Restaurant, or Manual.")
    for field, value in (
        ("requested_review_count", requested_review_count),
        ("successfully_collected_review_count", successfully_collected_review_count),
        ("reviews_analyzed_count", reviews_analyzed_count),
        ("duplicate_reviews_removed", duplicate_reviews_removed),
    ):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            raise ValueError(f"{field} must be a non-negative integer or None.")

    reviews = _normalize_review_records(collected_reviews)
    analyzed_review_records = _normalize_review_records(analyzed_reviews)
    collected_count = (
        len(reviews)
        if successfully_collected_review_count is None
        else successfully_collected_review_count
    )
    listing = None
    if product_listing is not None:
        listing = {
            field: product_listing.get(field)
            for field in (
                "name",
                "brand",
                "price",
                "currency",
                "platform",
                "product_url",
            )
        }
    restaurant = None
    if restaurant_listing is not None:
        restaurant = {
            field: restaurant_listing.get(field)
            for field in (
                "restaurant_id",
                "place_id",
                "data_id",
                "name",
                "address",
                "category",
                "rating",
                "review_count",
                "source_name",
                "source_url",
                "website",
                "maps_url",
            )
        }

    return {
        "search_query": search_query,
        "analysis_type": analysis_type,
        "product_or_restaurant_name": product_or_restaurant_name,
        "requested_review_count": requested_review_count,
        "successfully_collected_review_count": collected_count,
        "reviews_analyzed_count": reviews_analyzed_count,
        "duplicate_reviews_removed": duplicate_reviews_removed,
        "source_information": _review_sources(reviews),
        "collected_reviews": reviews,
        "analyzed_reviews": analyzed_review_records,
        "product_listing": listing,
        "restaurant_listing": restaurant,
        "analysis": dict(analysis) if analysis is not None else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def serialize_report(report: Mapping[str, Any]) -> bytes:
    """Return UTF-8 encoded, standards-compliant JSON bytes."""
    return json.dumps(
        report,
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ).encode("utf-8")


def report_filename(analysis_type: str) -> str:
    """Return a descriptive JSON filename for one analysis workflow."""
    if analysis_type not in _ANALYSIS_TYPES:
        raise ValueError("analysis_type must be Product, Restaurant, or Manual.")
    return f"smartreview_{analysis_type.casefold()}_report.json"


def render_report_download(
    report: Mapping[str, Any],
    analysis_type: str,
) -> None:
    """Render a download button, reporting JSON serialization errors safely."""
    try:
        report_data = serialize_report(report)
        filename = report_filename(analysis_type)
    except (TypeError, ValueError, OverflowError) as exc:
        logger.error(
            "JSON report generation failed (%s).",
            type(exc).__name__,
        )
        st.error("Could not generate the JSON report. Please retry.")
        return
    try:
        st.download_button(
            "Download JSON report",
            data=report_data,
            file_name=filename,
            mime="application/json",
        )
    except StreamlitAPIException as exc:
        logger.error(
            "JSON report download control could not be rendered (%s).",
            type(exc).__name__,
        )
        st.error("Could not prepare the JSON download. Please retry.")


def render_analysis_dashboard(analysis: Mapping[str, Any] | None) -> None:
    """Render validated analysis fields, showing unavailable values explicitly."""
    st.subheader("AI analysis")
    if not analysis:
        st.info("AI analysis is not available for this search workflow.")
        return

    sentiment = analysis.get("overall_sentiment")
    rating = analysis.get("estimated_rating")
    sentiment_column, rating_column = st.columns(2)
    sentiment_column.metric(
        "Overall sentiment",
        sentiment if isinstance(sentiment, str) and sentiment.strip() else "Not available",
    )
    if (
        isinstance(rating, (int, float))
        and not isinstance(rating, bool)
        and math.isfinite(rating)
    ):
        rating_value = f"{rating:.1f} / 5"
    else:
        rating_value = "Not available"
    rating_column.metric("AI-estimated rating", rating_value)
    st.caption("The rating is an AI estimate, not an actual customer rating.")

    summary = analysis.get("summary")
    st.subheader("Analysis summary")
    if isinstance(summary, str) and summary.strip():
        st.write(summary)
    else:
        st.caption("Summary not available.")

    for heading, field in _ANALYSIS_LIST_FIELDS:
        st.subheader(heading)
        values = analysis.get(field)
        if isinstance(values, str):
            values = [values] if values.strip() else None
        if values is None or field not in analysis:
            st.caption("Not available.")
            continue
        if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
            display_values = [
                value.strip()
                for value in values
                if isinstance(value, str) and value.strip()
            ]
        else:
            st.caption("Not available.")
            continue
        if display_values:
            for value in display_values:
                st.markdown(f"- {value}")
        elif not values:
            st.caption("No supporting items were identified.")
        else:
            st.caption("Not available.")


def render_review_information(
    reviews: Sequence[Mapping[str, Any]],
    *,
    requested_review_count: int | None,
    successfully_collected_review_count: int,
    reviews_analyzed_count: int | None = None,
    duplicate_reviews_removed: int = 0,
) -> None:
    """Render counts and actual review details without filling in missing data."""
    st.subheader("Review information")
    requested_text = (
        str(requested_review_count)
        if requested_review_count is not None
        else "Not applicable"
    )
    st.write(f"Reviews requested: {requested_text}")
    st.write(f"Reviews successfully collected: {successfully_collected_review_count}")
    if reviews_analyzed_count is not None:
        st.write(f"Reviews analyzed: {reviews_analyzed_count}")
    st.write(f"Duplicate reviews removed: {duplicate_reviews_removed}")

    sources = _review_sources(reviews)
    st.markdown("**Collected review sources**")
    if sources:
        for source in sources:
            name = source["source_name"] or "Source name unavailable"
            url = source["source_url"]
            if url:
                st.write(f"- {name} — {url}")
            else:
                st.write(f"- {name} (source URL unavailable)")
    else:
        st.caption("No review source details are available.")

    if not reviews:
        st.caption("No review text was collected for this workflow.")
        return

    st.markdown("**Review text**")
    for index, review in enumerate(reviews, start=1):
        review_text = review.get("review_text")
        if not isinstance(review_text, str) or not review_text.strip():
            review_text = "Review text unavailable."
        rating = review.get("rating")
        if isinstance(rating, (int, float)) and not isinstance(rating, bool):
            rating_text = str(rating) if math.isfinite(rating) else "Not provided"
        elif isinstance(rating, str) and rating.strip():
            rating_text = rating.strip()
        else:
            rating_text = "Not provided"
        source_name = review.get("source_name")
        source_text = (
            source_name.strip()
            if isinstance(source_name, str) and source_name.strip()
            else "Not provided"
        )
        with st.container(border=True):
            st.markdown(f"**Review {index}**")
            st.write(review_text)
            st.caption(f"Rating: {rating_text} · Source: {source_text}")
            source_url = review.get("source_url")
            if isinstance(source_url, str) and source_url.strip():
                st.caption(f"Source URL: {source_url.strip()}")
