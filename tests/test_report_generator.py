"""Tests for Phase 7 report data and JSON serialization."""

import json
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

from streamlit.errors import StreamlitAPIException

from modules.report_generator import (
    build_report,
    build_review_records,
    render_analysis_dashboard,
    render_report_download,
    report_filename,
    serialize_report,
)


class ReportGeneratorTests(unittest.TestCase):
    def test_manual_report_preserves_reviews_and_complete_analysis(self):
        reviews = build_review_records(["Good quality.", "Shipping was slow."])
        analysis = {
            "overall_sentiment": "Mixed",
            "estimated_rating": 3.5,
            "summary": "Customers reported both strengths and drawbacks.",
            "top_positives": ["Good quality"],
            "top_negatives": ["Slow shipping"],
            "customer_pain_points": ["Delivery delays"],
            "business_suggestions": ["Improve delivery"],
            "best_for": ["Customers prioritizing quality"],
            "keywords": ["quality", "shipping"],
        }

        report = build_report(
            search_query=None,
            analysis_type="Manual",
            analyzed_reviews=reviews,
            successfully_collected_review_count=0,
            reviews_analyzed_count=2,
            analysis=analysis,
        )
        decoded = json.loads(serialize_report(report).decode("utf-8"))

        self.assertIsNone(decoded["search_query"])
        self.assertIsNone(decoded["requested_review_count"])
        self.assertEqual(decoded["successfully_collected_review_count"], 0)
        self.assertEqual(decoded["reviews_analyzed_count"], 2)
        self.assertEqual(decoded["collected_reviews"], [])
        self.assertEqual(decoded["analyzed_reviews"], reviews)
        self.assertEqual(decoded["source_information"], [])
        self.assertEqual(decoded["analysis"], analysis)
        self.assertIsNone(decoded["analyzed_reviews"][0]["rating"])
        self.assertIsNone(decoded["analyzed_reviews"][0]["source_name"])
        self.assertIsInstance(datetime.fromisoformat(decoded["generated_at"]), datetime)

    def test_product_report_keeps_listing_separate_from_review_sources(self):
        report = build_report(
            search_query="Coffee maker",
            analysis_type="Product",
            product_or_restaurant_name="Example coffee maker",
            requested_review_count=5,
            product_listing={
                "name": "Example coffee maker",
                "platform": "Example Store",
                "product_url": "https://shop.example/item",
                "provider": "search provider",
                "api_key": "must not be copied",
            },
        )

        self.assertEqual(report["search_query"], "Coffee maker")
        self.assertEqual(report["requested_review_count"], 5)
        self.assertEqual(report["successfully_collected_review_count"], 0)
        self.assertEqual(report["source_information"], [])
        self.assertIsNone(report["analysis"])
        self.assertEqual(
            report["product_listing"],
            {
                "name": "Example coffee maker",
                "brand": None,
                "price": None,
                "currency": None,
                "platform": "Example Store",
                "product_url": "https://shop.example/item",
            },
        )
        self.assertNotIn("api_key", json.dumps(report))

    def test_review_sources_are_preserved_and_deduplicated(self):
        report = build_report(
            search_query="Query",
            analysis_type="Product",
            requested_review_count=5,
            collected_reviews=[
                {
                    "review_text": "One",
                    "rating": 4,
                    "source_name": "Store",
                    "source_url": "https://store.example/reviews",
                    "api_key": "must not be copied",
                },
                {
                    "review_text": "Two",
                    "rating": None,
                    "source_name": "Store",
                    "source_url": "https://store.example/reviews",
                },
            ],
        )

        self.assertEqual(report["successfully_collected_review_count"], 2)
        self.assertEqual(
            report["source_information"],
            [
                {
                    "source_name": "Store",
                    "source_url": "https://store.example/reviews",
                }
            ],
        )
        self.assertNotIn("api_key", json.dumps(report))

    def test_empty_report_and_filenames_are_well_defined(self):
        report = build_report(
            search_query="Cafe",
            analysis_type="Restaurant",
            product_or_restaurant_name="Cafe",
            requested_review_count=10,
        )

        self.assertEqual(report["collected_reviews"], [])
        self.assertIsNone(report["analysis"])
        self.assertEqual(
            report_filename("Restaurant"),
            "smartreview_restaurant_report.json",
        )
        with self.assertRaises(ValueError):
            report_filename("Invalid")
        with self.assertRaises(ValueError):
            build_report(search_query=None, analysis_type="Invalid")

    def test_incomplete_analysis_marks_missing_fields_unavailable(self):
        streamlit_mock = MagicMock()
        streamlit_mock.columns.return_value = (MagicMock(), MagicMock())
        with patch("modules.report_generator.st", streamlit_mock):
            render_analysis_dashboard(
                {
                    "overall_sentiment": "Neutral",
                    "estimated_rating": 3.0,
                    "summary": "",
                    "top_positives": [],
                }
            )

        captions = [
            call.args[0]
            for call in streamlit_mock.caption.call_args_list
        ]
        self.assertIn("Summary not available.", captions)
        self.assertIn("Not available.", captions)
        self.assertIn("No supporting items were identified.", captions)

    def test_download_control_failure_is_reported_without_exposing_details(self):
        streamlit_mock = MagicMock()
        streamlit_mock.download_button.side_effect = StreamlitAPIException(
            "internal rendering detail"
        )
        with patch("modules.report_generator.st", streamlit_mock):
            render_report_download({}, "Manual")

        streamlit_mock.error.assert_called_once_with(
            "Could not prepare the JSON download. Please retry."
        )


if __name__ == "__main__":
    unittest.main()
