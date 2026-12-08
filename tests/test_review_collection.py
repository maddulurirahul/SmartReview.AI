"""Mocked tests for documented product and Google Maps review APIs."""

import unittest
from unittest.mock import patch

from modules import review_collector
from modules.review_collector import ReviewCollectionInputError


def product_review(text: str, rating: float, source: str = "Google") -> dict[str, object]:
    return {
        "text": text,
        "rating": rating,
        "source": source,
        "link": "https://www.google.com/review",
    }


def maps_review(text: str, rating: float) -> dict[str, object]:
    return {
        "snippet": text,
        "rating": rating,
        "source": "Google",
        "link": "https://www.google.com/maps/review",
    }


class ReviewDeduplicationTests(unittest.TestCase):
    def test_duplicates_ignore_case_and_whitespace_but_keep_original_record(self):
        reviews = [
            {
                "review_text": "The food is fresh.",
                "rating": 5.0,
                "source_name": "Google",
                "source_url": "https://www.google.com/review/1",
            },
            {
                "review_text": "  THE   FOOD IS FRESH. ",
                "rating": 2.0,
                "source_name": "Other source",
                "source_url": "https://reviews.example/review/2",
            },
            {
                "review_text": "The food is fresh!",
                "rating": 4.0,
                "source_name": "Google",
                "source_url": None,
            },
        ]

        result = review_collector.deduplicate_reviews(reviews)

        self.assertEqual(result.duplicate_reviews_removed, 1)
        self.assertEqual(
            [review["review_text"] for review in result.reviews],
            ["The food is fresh.", "The food is fresh!"],
        )
        self.assertEqual(result.reviews[0]["rating"], 5.0)
        self.assertEqual(result.reviews[0]["source_name"], "Google")

    def test_review_limit_does_not_pad_or_count_unexamined_duplicates(self):
        reviews = [
            {"review_text": "First"},
            {"review_text": "Second"},
            {"review_text": "first"},
            {"review_text": "Third"},
        ]

        result = review_collector.deduplicate_reviews(reviews, limit=2)

        self.assertEqual(
            [review["review_text"] for review in result.reviews],
            ["First", "Second"],
        )
        self.assertEqual(result.duplicate_reviews_removed, 0)


class ProductReviewCollectionTests(unittest.TestCase):
    def test_product_review_api_uses_selected_product_and_normalizes_details(self):
        with (
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                return_value={
                    "product_results": {
                        "user_reviews": [
                            product_review("Useful device.", 4.0, "Store"),
                            product_review("Useful device.", 2.0, "Other"),
                            {"text": "Battery lasts well.", "rating": 5},
                        ]
                    }
                },
            ) as request,
        ):
            result = review_collector.collect_product_reviews(
                {"product_id": "product-123"},
                limit=5,
            )

        self.assertEqual(len(result.reviews), 2)
        self.assertEqual(result.duplicate_reviews_removed, 1)
        self.assertEqual(result.reviews[0]["review_text"], "Useful device.")
        self.assertEqual(result.reviews[0]["rating"], 4.0)
        self.assertEqual(result.reviews[0]["source_name"], "Store")
        self.assertEqual(
            result.reviews[0]["source_url"],
            "https://www.google.com/review",
        )
        self.assertIsNone(result.reviews[1]["source_url"])
        parameters = request.call_args.args[0]
        self.assertEqual(parameters["engine"], "google_product")
        self.assertEqual(parameters["product_id"], "product-123")
        self.assertEqual(parameters["offer_view"], "true")
        self.assertEqual(request.call_args.kwargs["api_key"], "test-key")

    def test_product_collection_handles_unavailable_and_partial_reviews(self):
        with (
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                return_value={"product_results": {"user_reviews": []}},
            ),
        ):
            empty = review_collector.collect_product_reviews(
                {"product_id": "product-123"},
                limit=10,
            )

        self.assertEqual(empty.reviews, [])
        self.assertEqual(empty.duplicate_reviews_removed, 0)

        with (
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                return_value={
                    "product_results": {
                        "user_reviews": [product_review("Only one available.", 3.0)]
                    }
                },
            ),
        ):
            partial = review_collector.collect_product_reviews(
                {"product_id": "product-123"},
                limit=10,
            )
        self.assertEqual(len(partial.reviews), 1)

    def test_invalid_product_id_or_review_count_is_rejected_without_request(self):
        with patch.object(review_collector, "search_serpapi") as request:
            with self.assertRaises(ReviewCollectionInputError):
                review_collector.collect_product_reviews({}, limit=5)
            with self.assertRaises(ReviewCollectionInputError):
                review_collector.collect_product_reviews(
                    {"product_id": "product-123"},
                    limit=6,
                )
        request.assert_not_called()


class RestaurantReviewCollectionTests(unittest.TestCase):
    def test_maps_reviews_follow_pagination_remove_duplicates_and_keep_partial_data(self):
        with (
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                side_effect=[
                    {
                        "reviews": [
                            maps_review("Fresh ingredients.", 5.0),
                            maps_review(" Fresh   ingredients. ", 3.0),
                        ],
                        "serpapi_pagination": {"next_page_token": "page-2"},
                    },
                    {
                        "reviews": [maps_review("Friendly staff.", 4.0)],
                        "serpapi_pagination": {},
                    },
                ],
            ) as request,
        ):
            result = review_collector.collect_restaurant_reviews(
                {
                    "restaurant_id": "maps-id",
                    "data_id": "maps-data-id",
                    "place_id": "maps-place-id",
                },
                limit=5,
            )

        self.assertEqual(len(result.reviews), 2)
        self.assertEqual(result.duplicate_reviews_removed, 1)
        self.assertEqual(result.reviews[0]["rating"], 5.0)
        self.assertEqual(result.reviews[1]["source_name"], "Google")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[0]["engine"], "google_maps_reviews")
        self.assertEqual(request.call_args_list[0].args[0]["data_id"], "maps-data-id")
        self.assertEqual(
            request.call_args_list[1].args[0]["next_page_token"],
            "page-2",
        )

    def test_place_id_fallback_and_empty_reviews_are_supported(self):
        with (
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                return_value={"reviews": []},
            ) as request,
        ):
            result = review_collector.collect_restaurant_reviews(
                {"restaurant_id": "place-only", "place_id": "place-only"},
                limit=10,
            )

        self.assertEqual(result.reviews, [])
        self.assertEqual(request.call_args.args[0]["place_id"], "place-only")
        self.assertNotIn("data_id", request.call_args.args[0])

    def test_repeated_page_token_stops_repeated_provider_requests(self):
        page = {
            "reviews": [],
            "serpapi_pagination": {"next_page_token": "same-token"},
        }
        with (
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                review_collector,
                "search_serpapi",
                side_effect=[page, page],
            ) as request,
        ):
            with self.assertRaises(review_collector.ReviewCollectionResponseError):
                review_collector.collect_restaurant_reviews(
                    {"place_id": "place-only"},
                    limit=5,
                )
        self.assertEqual(request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
