"""Tests for the homepage navigation and Automatic Search interface."""

import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_HOME_PAGE = _PROJECT_ROOT / "app.py"
_AUTOMATIC_SEARCH_PAGE = _PROJECT_ROOT / "pages" / "1_Automatic_Search.py"
_MANUAL_REVIEWS_PAGE = _PROJECT_ROOT / "pages" / "1_Manual_Review_Analysis.py"


class HomepageTests(unittest.TestCase):
    def test_homepage_branding_and_navigation_destinations(self):
        app = AppTest.from_file(str(_HOME_PAGE)).run()

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.title[0].value, "SmartReview.AI")
        self.assertTrue(
            any("AI-powered Review Intelligence" in item.value for item in app.markdown)
        )
        self.assertTrue(
            any("Choose your analysis mode" in item.value for item in app.header)
        )
        self.assertTrue(_AUTOMATIC_SEARCH_PAGE.is_file())
        self.assertTrue(_MANUAL_REVIEWS_PAGE.is_file())

        page_links = app.get("page_link")
        self.assertEqual(len(page_links), 2)
        self.assertIn("Automatic Search", " ".join(link.label for link in page_links))
        self.assertIn("Manual Reviews", " ".join(link.label for link in page_links))


class AutomaticSearchTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(_AUTOMATIC_SEARCH_PAGE)).run()
        self.assertEqual(len(self.app.exception), 0)

    def test_page_has_product_restaurant_and_review_count_choices(self):
        self.assertEqual(self.app.radio[0].options, ["Product", "Restaurant"])
        self.assertEqual(
            self.app.selectbox[0].options,
            ["5 reviews", "10 reviews"],
        )
        self.assertEqual(self.app.selectbox[0].value, 5)
        self.assertEqual(
            self.app.text_input[0].placeholder,
            "Enter product or restaurant name",
        )
        self.assertEqual(self.app.button[0].label, "Search Products")

    def test_empty_search_input_is_rejected(self):
        self.app.button[0].click().run()

        self.assertTrue(
            any(
                "enter a product or restaurant name" in item.value.casefold()
                for item in self.app.error
            )
        )
        self.assertEqual(len(self.app.warning), 0)

    def test_unconfigured_product_search_is_reported_without_fabricated_results(self):
        with patch("modules.product_search.SERPAPI_API_KEY", ""):
            self.app.text_input[0].set_value("Coffee maker").run()
            self.app.button[0].click().run()

        message = " ".join(item.value for item in self.app.warning)
        self.assertIn("not configured", message)
        self.assertIn("SERPAPI_API_KEY", message)
        self.assertIn("SERPAPI_API_KEY", message)
        self.assertEqual(len(self.app.button), 1)

    def test_selected_restaurant_and_ten_reviews_are_reported(self):
        with (
            patch("modules.restaurant_search.SERPAPI_API_KEY", "test-key"),
            patch(
                "modules.restaurant_search.search_serpapi",
                return_value={"local_results": []},
            ) as search,
        ):
            self.app.radio[0].set_value("Restaurant").run()
            self.app.selectbox[0].select(10).run()
            self.app.text_input[0].set_value("Cafe Example").run()
            self.app.button[0].click().run()

        self.assertEqual(len(self.app.exception), 0)
        self.assertEqual(search.call_count, 1)
        self.assertEqual(
            search.call_args.kwargs["api_key"],
            "test-key",
        )
        self.assertTrue(
            any("No matching restaurants" in item.value for item in self.app.info)
        )


if __name__ == "__main__":
    unittest.main()
