"""Tests for Google Maps restaurant search and result normalization."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import streamlit
from streamlit.testing.v1 import AppTest

from modules import product_search, restaurant_search, review_collector


_AUTOMATIC_SEARCH_PAGE = (
    Path(__file__).resolve().parents[1] / "pages" / "1_Automatic_Search.py"
)


def valid_analysis_payload() -> dict[str, object]:
    return {
        "overall_sentiment": "Positive",
        "estimated_rating": 4.4,
        "summary": "Customers like the cafe.",
        "top_positives": ["Fresh food"],
        "top_negatives": [],
        "customer_pain_points": [],
        "business_suggestions": [],
        "best_for": ["Lunch"],
        "keywords": ["fresh"],
    }


class RestaurantSearchTests(unittest.TestCase):
    def test_search_preserves_restaurant_identifiers_and_optional_fields(self):
        response = {
            "local_results": [
                {
                    "title": "Cafe Example",
                    "data_id": "maps-data-id",
                    "place_id": "maps-place-id",
                    "address": "123 Main Street",
                    "type": "Cafe",
                    "rating": 4.5,
                    "reviews": 27,
                    "website": "https://cafe.example/",
                    "link": "https://maps.google.com/example",
                }
            ]
        }
        with patch.object(
            restaurant_search,
            "search_serpapi",
            return_value=response,
        ) as request:
            results = restaurant_search.search_restaurants(" Cafe Example ")

        self.assertEqual(request.call_args.args[0]["q"], "Cafe Example")
        self.assertEqual(request.call_args.args[0]["engine"], "google_maps")
        self.assertEqual(results[0]["restaurant_id"], "maps-data-id")
        self.assertEqual(results[0]["place_id"], "maps-place-id")
        self.assertEqual(results[0]["rating"], 4.5)
        self.assertEqual(results[0]["review_count"], 27)

    def test_malformed_entries_are_skipped_when_valid_restaurants_remain(self):
        with patch.object(
            restaurant_search,
            "search_serpapi",
            return_value={
                "local_results": [
                    "invalid entry",
                    {"title": "Missing Maps identifier"},
                    {"title": "Valid Cafe", "place_id": "valid-place-id"},
                ]
            },
        ):
            results = restaurant_search.search_restaurants("Cafe")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["restaurant_id"], "valid-place-id")
        self.assertIsNone(results[0]["address"])
        self.assertIsNone(results[0]["rating"])

    def test_missing_or_unusable_results_are_reported_as_invalid_responses(self):
        for response in (
            {},
            {"local_results": ["invalid entry", {"title": "No identifier"}]},
        ):
            with self.subTest(response=response):
                with patch.object(
                    restaurant_search,
                    "search_serpapi",
                    return_value=response,
                ):
                    with self.assertRaises(
                        restaurant_search.RestaurantSearchResponseError
                    ):
                        restaurant_search.search_restaurants("Cafe")

    def test_empty_results_are_a_valid_no_match_response(self):
        with patch.object(
            restaurant_search,
            "search_serpapi",
            return_value={"local_results": []},
        ):
            self.assertEqual(restaurant_search.search_restaurants("No match"), [])

    def test_restaurant_selection_collection_and_analysis_preserve_ids(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(restaurant_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                restaurant_search,
                "search_serpapi",
                return_value={
                    "local_results": [
                        {
                            "title": "Cafe Example",
                            "data_id": "maps-data-id",
                            "place_id": "maps-place-id",
                        }
                    ]
                },
            ) as search_request,
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                return_value={
                    "reviews": [
                        {"text": "Fresh food.", "rating": 5},
                        {"text": " FRESH   FOOD. ", "rating": 4},
                    ],
                    "serpapi_pagination": {},
                },
            ) as review_request,
            patch(
                "modules.review_analyzer.generate_response",
                return_value=json.dumps(valid_analysis_payload()),
            ) as generate_response,
            patch(
                "streamlit.download_button",
                wraps=streamlit.download_button,
            ) as download_button,
        ):
            app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run(timeout=15)
            app.radio[0].set_value("Restaurant").run(timeout=15)
            app.selectbox[0].select(10).run(timeout=15)
            app.text_input[0].set_value("Cafe Example").run(timeout=15)
            app.button[0].click().run(timeout=15)
            app.button[1].click().run(timeout=15)
            app.button[2].click().run(timeout=15)

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(search_request.call_count, 1)
        self.assertEqual(
            app.session_state["selected_restaurant"]["restaurant_id"],
            "maps-data-id",
        )
        self.assertEqual(
            app.session_state["selected_restaurant"]["place_id"],
            "maps-place-id",
        )
        request_parameters = review_request.call_args.args[0]
        self.assertEqual(request_parameters["engine"], "google_maps_reviews")
        self.assertEqual(request_parameters["data_id"], "maps-data-id")
        self.assertEqual(request_parameters["num"], 10)
        self.assertEqual(generate_response.call_count, 1)
        self.assertEqual(download_button.call_count, 1)

        report = json.loads(download_button.call_args.kwargs["data"].decode("utf-8"))
        self.assertEqual(report["requested_review_count"], 10)
        self.assertEqual(report["successfully_collected_review_count"], 1)
        self.assertEqual(report["duplicate_reviews_removed"], 1)
        self.assertEqual(report["analysis"], valid_analysis_payload())


if __name__ == "__main__":
    unittest.main()
