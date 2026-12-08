"""Tests for product search providers, normalization, and page selection."""

import io
import json
import ssl
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import streamlit
from streamlit.testing.v1 import AppTest

from modules import product_search, review_collector, serpapi_client


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_APP_ENTRY_POINT = _PROJECT_ROOT / "app.py"
_AUTOMATIC_SEARCH_PAGE = _PROJECT_ROOT / "pages" / "1_Automatic_Search.py"


def raw_product(
    product_id: str = "item-1",
    title: str = "Example phone",
) -> dict[str, object]:
    return {
        "product_id": product_id,
        "title": title,
        "brand": "Example Brand",
        "price": "₹42,000",
        "currency": "INR",
        "source": "Example Store",
        "thumbnail": "https://images.example.com/item.jpg",
        "product_link": "https://shop.example.com/item",
    }


def api_response(results: list[dict[str, object]]) -> MagicMock:
    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = json.dumps(
        {"shopping_results": results}
    ).encode("utf-8")
    return response


def valid_analysis_payload() -> dict[str, object]:
    return {
        "overall_sentiment": "Positive",
        "estimated_rating": 4.4,
        "summary": "Reviewers praise the product.",
        "top_positives": ["Easy to use"],
        "top_negatives": [],
        "customer_pain_points": [],
        "business_suggestions": [],
        "best_for": ["Everyday use"],
        "keywords": ["easy"],
    }


class StubProvider:
    provider_id = "test_provider"

    def __init__(self, results):
        self.results = results
        self.queries: list[str] = []

    def search(self, product_name: str):
        self.queries.append(product_name)
        return self.results


class ProductSearchInputTests(unittest.TestCase):
    def test_valid_query_is_trimmed_and_normalized(self):
        provider = StubProvider([raw_product()])

        results = product_search.search_products("  Example phone  ", provider)

        self.assertEqual(provider.queries, ["Example phone"])
        self.assertEqual(results[0]["name"], "Example phone")
        self.assertEqual(results[0]["provider"], "test_provider")

    def test_empty_and_whitespace_queries_are_rejected_without_provider_call(self):
        provider = StubProvider([])

        for query in ("", " \t\n "):
            with self.subTest(query=query):
                with self.assertRaises(product_search.ProductSearchInputError):
                    product_search.search_products(query, provider)

        self.assertEqual(provider.queries, [])

    def test_excessively_long_query_is_rejected(self):
        provider = StubProvider([])

        with self.assertRaisesRegex(
            product_search.ProductSearchInputError, "200 characters"
        ):
            product_search.search_products("x" * 201, provider)
        self.assertEqual(provider.queries, [])

    def test_non_text_query_is_rejected(self):
        with self.assertRaises(product_search.ProductSearchInputError):
            product_search.search_products(123)  # type: ignore[arg-type]

    def test_unsupported_provider_is_rejected(self):
        with self.assertRaises(product_search.ProductSearchConfigurationError):
            product_search.search_products("Example phone", "unknown-provider")


class ProductNormalizationTests(unittest.TestCase):
    def test_normalizes_provider_fields(self):
        result = product_search.normalize_product_result(raw_product())

        self.assertEqual(result["product_id"], "item-1")
        self.assertEqual(result["name"], "Example phone")
        self.assertEqual(result["brand"], "Example Brand")
        self.assertEqual(result["price"], "₹42,000")
        self.assertEqual(result["currency"], "INR")
        self.assertEqual(result["platform"], "Example Store")
        self.assertEqual(result["provider"], product_search.SERPAPI_PROVIDER_ID)

    def test_missing_optional_fields_remain_unavailable(self):
        result = product_search.normalize_product_result(
            {"product_id": "item-2", "title": "Basic product"}
        )

        for field in (
            "brand",
            "image_url",
            "price",
            "currency",
            "platform",
            "product_url",
        ):
            self.assertIsNone(result[field])
        self.assertTrue(product_search.validate_product_result(result))

    def test_invalid_urls_are_removed_before_display(self):
        raw = raw_product()
        raw["thumbnail"] = "javascript:alert(1)"
        raw["product_link"] = "http://127.0.0.1/private"

        result = product_search.normalize_product_result(raw)

        self.assertIsNone(result["image_url"])
        self.assertIsNone(result["product_url"])
        self.assertFalse(product_search.is_valid_http_url("file:///C:/secret"))
        self.assertFalse(product_search.is_valid_http_url("https://localhost/item"))

    def test_validation_rejects_unsafe_urls_in_normalized_data(self):
        result = product_search.normalize_product_result(raw_product())
        result["product_url"] = "javascript:alert(1)"

        with self.assertRaisesRegex(
            product_search.ProductSearchResponseError, "unsafe product_url"
        ):
            product_search.validate_product_result(result)

    def test_missing_provider_id_or_name_is_rejected(self):
        for raw in ({"title": "Missing ID"}, {"product_id": "id-only"}):
            with self.subTest(raw=raw):
                with self.assertRaises(product_search.ProductSearchResponseError):
                    product_search.normalize_product_result(raw)

    def test_empty_provider_results_are_returned_as_empty_list(self):
        self.assertEqual(
            product_search.search_products("No match", StubProvider([])),
            [],
        )


class SerpApiProviderTests(unittest.TestCase):
    def test_api_request_uses_configured_key_and_india_locale(self):
        response = api_response([raw_product()])
        with patch.object(serpapi_client, "urlopen", return_value=response) as request:
            provider = product_search.SerpApiGoogleShoppingProvider(
                api_key="test-key",
                timeout=9,
            )
            products = provider.search("  Example phone  ")

        api_request = request.call_args.args[0]
        parameters = parse_qs(urlsplit(api_request.full_url).query)
        self.assertEqual(parameters["engine"], ["google_shopping"])
        self.assertEqual(parameters["q"], ["Example phone"])
        self.assertEqual(parameters["gl"], ["in"])
        self.assertEqual(parameters["hl"], ["en"])
        self.assertEqual(parameters["api_key"], ["test-key"])
        self.assertEqual(request.call_args.kwargs["timeout"], 9)
        context = request.call_args.kwargs["context"]
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(products[0]["product_id"], "item-1")

    def test_missing_api_key_is_clear_and_makes_no_request(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", ""),
            patch.object(serpapi_client, "urlopen") as request,
        ):
            self.assertEqual(product_search.get_available_providers(), [])
            with self.assertRaisesRegex(
                product_search.ProductSearchConfigurationError,
                "SERPAPI_API_KEY",
            ):
                product_search.search_products("Example phone")

        request.assert_not_called()

    def test_configured_provider_is_reported(self):
        with patch.object(product_search, "SERPAPI_API_KEY", "test-key"):
            self.assertEqual(
                product_search.get_available_providers(),
                [product_search.SERPAPI_PROVIDER_ID],
            )

    def test_http_authentication_failure_does_not_expose_key(self):
        error = HTTPError(
            product_search.SERPAPI_ENDPOINT,
            401,
            "unauthorized",
            hdrs=None,
            fp=io.BytesIO(b"invalid key"),
        )
        with patch.object(serpapi_client, "urlopen", side_effect=error):
            with self.assertRaises(
                product_search.ProductSearchAuthenticationError
            ) as raised:
                product_search.SerpApiGoogleShoppingProvider(
                    api_key="secret-test-key"
                ).search("Phone")

        self.assertNotIn("secret-test-key", str(raised.exception))

    def test_provider_error_payload_can_report_authentication_failure(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(
            {"error": "Invalid API key"}
        ).encode()
        with patch.object(serpapi_client, "urlopen", return_value=response):
            with self.assertRaises(
                product_search.ProductSearchAuthenticationError
            ):
                product_search.SerpApiGoogleShoppingProvider(
                    api_key="test-key"
                ).search("Phone")

    def test_rate_limit_status_is_reported(self):
        error = HTTPError(
            product_search.SERPAPI_ENDPOINT,
            429,
            "rate limit",
            hdrs=None,
            fp=io.BytesIO(b""),
        )
        with patch.object(serpapi_client, "urlopen", side_effect=error):
            with self.assertRaises(product_search.ProductSearchRateLimitError):
                product_search.SerpApiGoogleShoppingProvider(
                    api_key="test-key"
                ).search("Phone")

    def test_provider_rate_limit_error_payload_is_reported(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(
            {"error": "You are out of searches"}
        ).encode()
        with patch.object(serpapi_client, "urlopen", return_value=response):
            with self.assertRaises(product_search.ProductSearchRateLimitError):
                product_search.SerpApiGoogleShoppingProvider(
                    api_key="test-key"
                ).search("Phone")

    def test_timeout_and_connection_errors_are_reported(self):
        provider = product_search.SerpApiGoogleShoppingProvider(api_key="test-key")
        for error in (
            TimeoutError(),
            URLError(ConnectionRefusedError("connection refused")),
            URLError(TimeoutError()),
        ):
            with self.subTest(error=type(error).__name__):
                with patch.object(serpapi_client, "urlopen", side_effect=error):
                    with self.assertRaises(
                        product_search.ProductSearchConnectionError
                    ):
                        provider.search("Phone")

    def test_invalid_json_and_invalid_response_shapes_are_reported(self):
        provider = product_search.SerpApiGoogleShoppingProvider(api_key="test-key")
        invalid_json = MagicMock()
        invalid_json.__enter__.return_value = invalid_json
        invalid_json.read.return_value = b"{invalid"
        unexpected_shape = MagicMock()
        unexpected_shape.__enter__.return_value = unexpected_shape
        unexpected_shape.read.return_value = b"[]"
        missing_results = MagicMock()
        missing_results.__enter__.return_value = missing_results
        missing_results.read.return_value = json.dumps({"items": []}).encode()

        for response in (invalid_json, unexpected_shape, missing_results):
            with self.subTest(response=response):
                with patch.object(serpapi_client, "urlopen", return_value=response):
                    with self.assertRaises(
                        product_search.ProductSearchResponseError
                    ):
                        provider.search("Phone")

    def test_malformed_product_entry_is_reported(self):
        response = api_response([{"title": "Missing product ID"}])
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(serpapi_client, "urlopen", return_value=response),
        ):
            with self.assertRaises(product_search.ProductSearchResponseError):
                product_search.search_products("Phone")

    def test_malformed_entries_are_skipped_when_valid_products_remain(self):
        provider = StubProvider(
            [
                {"title": "Missing provider ID"},
                raw_product(product_id="valid-product", title="Valid product"),
            ]
        )

        results = product_search.search_products("Phone", provider)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["product_id"], "valid-product")
        self.assertEqual(results[0]["provider"], provider.provider_id)


class ProductSearchPageTests(unittest.TestCase):
    def test_product_can_be_selected_and_stored_in_session_state(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                serpapi_client,
                "urlopen",
                return_value=api_response([raw_product()]),
            ),
        ):
            app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run(timeout=15)
            app.text_input[0].set_value("Example phone").run(timeout=15)
            app.button[0].click().run(timeout=15)

            self.assertEqual(len(app.exception), 0)
            self.assertTrue(
                any("Example phone" in item.value for item in app.subheader)
            )
            displayed = " ".join(item.value for item in app.markdown)
            self.assertIn("Brand: Example Brand", displayed)
            self.assertIn("Price: ₹42,000", displayed)
            self.assertIn("Currency: INR", displayed)
            self.assertIn("Platform: Example Store", displayed)
            self.assertEqual(len(app.get("link_button")), 1)
            app.button[1].click().run(timeout=15)

        self.assertEqual(
            app.session_state["selected_product"]["product_id"],
            "item-1",
        )
        self.assertEqual(
            app.session_state["selected_product"]["provider"],
            product_search.SERPAPI_PROVIDER_ID,
        )
        self.assertEqual(
            set(app.session_state["selected_product"]),
            {
                "product_id",
                "name",
                "brand",
                "image_url",
                "price",
                "currency",
                "platform",
                "product_url",
                "provider",
            },
        )
        self.assertTrue(
            any("Selected product" in item.value for item in app.subheader)
        )
        self.assertEqual(len(app.get("download_button")), 0)
        self.assertTrue(
            any(
                item.label == "Collect Reviews and Analyze"
                for item in app.button
            )
        )

    def test_listing_shows_fallbacks_for_missing_optional_fields(self):
        basic_product = {"product_id": "basic-1", "title": "Basic listing"}
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                serpapi_client,
                "urlopen",
                return_value=api_response([basic_product]),
            ),
        ):
            app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run(timeout=15)
            app.text_input[0].set_value("Basic listing").run(timeout=15)
            app.button[0].click().run(timeout=15)

        displayed = " ".join(item.value for item in app.markdown)
        self.assertIn("Image unavailable", displayed)
        self.assertIn("Price unavailable", displayed)
        self.assertIn("Platform unavailable", displayed)
        self.assertEqual(len(app.get("link_button")), 0)

    def test_selected_product_survives_navigation_between_pages(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                serpapi_client,
                "urlopen",
                return_value=api_response([raw_product()]),
            ),
        ):
            app = AppTest.from_file(str(_APP_ENTRY_POINT)).run(timeout=15)
            app.switch_page("pages/1_Automatic_Search.py").run(timeout=15)
            app.text_input[0].set_value("Example phone").run(timeout=15)
            app.button[0].click().run(timeout=15)
            app.button[1].click().run(timeout=15)

            app.switch_page("pages/1_Manual_Review_Analysis.py").run(timeout=15)
            self.assertEqual(
                app.session_state["selected_product"]["product_id"],
                "item-1",
            )
            app.switch_page("pages/1_Automatic_Search.py").run(timeout=15)

        self.assertEqual(
            app.session_state["selected_product"]["product_id"],
            "item-1",
        )

    def test_new_product_search_replaces_old_selection(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                serpapi_client,
                "urlopen",
                side_effect=[
                    api_response([raw_product("phone-1", "Example phone")]),
                    api_response([raw_product("tablet-1", "Example tablet")]),
                ],
            ),
        ):
            app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run(timeout=15)
            app.text_input[0].set_value("Phone").run(timeout=15)
            app.button[0].click().run(timeout=15)
            app.button[1].click().run(timeout=15)
            self.assertEqual(
                app.session_state["selected_product"]["product_id"],
                "phone-1",
            )

            app.text_input[0].set_value("Tablet").run(timeout=15)
            app.button[0].click().run(timeout=15)
            self.assertIsNone(app.session_state.get("selected_product"))
            app.button[1].click().run(timeout=15)

        self.assertEqual(
            app.session_state["selected_product"]["product_id"],
            "tablet-1",
        )

    def test_changed_review_count_requires_a_fresh_product_search(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                serpapi_client,
                "urlopen",
                return_value=api_response([raw_product()]),
            ),
        ):
            app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run(timeout=15)
            app.text_input[0].set_value("Example phone").run(timeout=15)
            app.button[0].click().run(timeout=15)
            app.button[1].click().run(timeout=15)
            self.assertEqual(len(app.get("download_button")), 0)

            app.selectbox[0].select(10).run(timeout=15)

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.get("download_button")), 0)
        self.assertTrue(
            any("review count changed" in item.value.casefold() for item in app.info)
        )

    def test_product_collection_analysis_and_download_use_current_listing(self):
        with (
            patch.object(product_search, "SERPAPI_API_KEY", "test-key"),
            patch.object(review_collector, "SERPAPI_API_KEY", "test-key"),
            patch.object(
                serpapi_client,
                "urlopen",
                return_value=api_response([raw_product()]),
            ),
            patch(
                "modules.review_collector.search_serpapi",
                return_value={
                    "product_results": {
                        "user_reviews": [
                            {
                                "text": "Easy to use.",
                                "rating": 5,
                                "source": "Google",
                                "link": "https://www.google.com/review/1",
                            },
                            {
                                "text": "  EASY   TO USE. ",
                                "rating": 4,
                                "source": "Google",
                                "link": "https://www.google.com/review/2",
                            },
                            {
                                "text": "Battery lasts all day.",
                                "rating": None,
                                "source": "Store",
                                "link": None,
                            },
                        ]
                    }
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
            app.text_input[0].set_value("Example phone").run(timeout=15)
            app.button[0].click().run(timeout=15)
            app.button[1].click().run(timeout=15)
            app.button[2].click().run(timeout=15)

        self.assertEqual(len(app.exception), 0)
        review_request.assert_called_once()
        request_parameters = review_request.call_args.args[0]
        self.assertEqual(request_parameters["product_id"], "item-1")
        self.assertEqual(request_parameters["engine"], "google_product")
        self.assertEqual(request_parameters["offer_view"], "true")
        self.assertEqual(review_request.call_args.kwargs["api_key"], "test-key")
        self.assertEqual(generate_response.call_count, 1)
        prompt = generate_response.call_args.args[0]
        self.assertIn("product", prompt.casefold())
        self.assertIn("Easy to use.", prompt)
        self.assertIn("Battery lasts all day.", prompt)
        self.assertEqual(download_button.call_count, 1)

        report = json.loads(download_button.call_args.kwargs["data"].decode("utf-8"))
        self.assertEqual(report["analysis_type"], "Product")
        self.assertEqual(report["requested_review_count"], 5)
        self.assertEqual(report["successfully_collected_review_count"], 2)
        self.assertEqual(report["duplicate_reviews_removed"], 1)
        self.assertEqual(
            [review["review_text"] for review in report["collected_reviews"]],
            ["Easy to use.", "Battery lasts all day."],
        )
        self.assertEqual(report["collected_reviews"][0]["rating"], 5.0)
        self.assertEqual(report["analysis"], valid_analysis_payload())

    def test_restaurant_search_does_not_call_product_provider(self):
        with patch(
            "modules.restaurant_search.search_serpapi",
            return_value={"local_results": []},
        ) as search_restaurants:
            app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run(timeout=15)
            app.radio[0].set_value("Restaurant").run(timeout=15)
            app.selectbox[0].select(10).run(timeout=15)
            app.text_input[0].set_value("Cafe Example").run(timeout=15)
            app.button[0].click().run(timeout=15)

        self.assertEqual(search_restaurants.call_count, 1)
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(
            any("No matching restaurants" in item.value for item in app.info)
        )


if __name__ == "__main__":
    unittest.main()
