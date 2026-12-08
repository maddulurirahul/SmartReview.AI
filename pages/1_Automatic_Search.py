"""Product and restaurant search, review collection, and analysis workflows."""

import logging
from collections.abc import Mapping
from typing import Any

import streamlit as st

from modules.ollama_client import (
    OllamaConnectionError,
    OllamaError,
    OllamaHTTPError,
    OllamaModelNotFoundError,
    OllamaResponseError,
)
from modules.product_search import (
    ProductSearchConfigurationError,
    ProductSearchError,
    ProductSearchInputError,
    get_available_providers,
    search_products,
    validate_product_result,
)
from modules.report_generator import (
    build_report,
    render_analysis_dashboard,
    render_report_download,
    render_review_information,
)
from modules.restaurant_search import (
    RestaurantSearchConfigurationError,
    RestaurantSearchError,
    RestaurantSearchInputError,
    search_restaurants,
)
from modules.response_validator import AnalysisResponseValidationError
from modules.review_analyzer import (
    ReviewAnalysisInputError,
    ReviewAnalysisPromptError,
    analyze_reviews,
)
from modules.review_collector import (
    ReviewCollectionConfigurationError,
    ReviewCollectionError,
    ReviewCollectionInputError,
    collect_product_reviews,
    collect_restaurant_reviews,
)


logger = logging.getLogger(__name__)
_REVIEW_STATE_FIELDS = (
    "reviews",
    "analysis",
    "duplicates_removed",
    "requested_count",
    "target_id",
    "query",
    "collection_complete",
)


def _review_state_key(analysis_type: str, field: str) -> str:
    return f"_{analysis_type.casefold()}_{field}"


def _clear_review_state(analysis_type: str) -> None:
    for field in _REVIEW_STATE_FIELDS:
        st.session_state.pop(_review_state_key(analysis_type, field), None)


def _show_analysis_error(error: Exception, analysis_type: str) -> None:
    if isinstance(error, ReviewAnalysisInputError):
        st.error(str(error))
    elif isinstance(error, ReviewAnalysisPromptError):
        st.error("The analysis prompt could not be prepared. Please retry.")
        logger.warning("%s analysis prompt could not be prepared.", analysis_type)
    elif isinstance(error, AnalysisResponseValidationError):
        st.error(f"The AI response was invalid and could not be used: {error}")
        logger.warning(
            "%s analysis response failed validation: %s",
            analysis_type,
            error,
        )
    elif isinstance(error, OllamaModelNotFoundError):
        st.error(
            "The configured Ollama model is unavailable. Check your local model "
            "setup and retry."
        )
        logger.warning("%s analysis model is unavailable.", analysis_type)
    elif isinstance(error, OllamaConnectionError):
        st.error(
            "Could not connect to Ollama. Confirm it is running locally and retry."
        )
        logger.warning("%s analysis could not connect to Ollama.", analysis_type)
    elif isinstance(error, OllamaHTTPError):
        st.error("Ollama returned an HTTP error. Please retry.")
        logger.warning(
            "%s analysis received Ollama HTTP status %s.",
            analysis_type,
            error.status_code,
        )
    elif isinstance(error, OllamaResponseError):
        st.error("Ollama returned an unusable response. Please retry.")
        logger.warning("%s analysis received an unusable Ollama response.", analysis_type)
    elif isinstance(error, OllamaError):
        st.error("Ollama analysis failed. Check the local service and retry.")
        logger.warning(
            "%s analysis failed (%s).",
            analysis_type,
            type(error).__name__,
        )
    else:
        logger.exception("Unexpected error during %s analysis.", analysis_type)
        st.error(
            "An unexpected error occurred during analysis. Please retry; "
            "check the application logs if it continues."
        )


def _collect_and_analyze(
    analysis_type: str,
    selected_entity: Mapping[str, Any],
    search_query: str,
    requested_count: int,
) -> None:
    _clear_review_state(analysis_type)
    try:
        with st.spinner("Collecting available reviews..."):
            if analysis_type == "Product":
                collection = collect_product_reviews(
                    selected_entity,
                    limit=requested_count,
                )
            else:
                collection = collect_restaurant_reviews(
                    selected_entity,
                    limit=requested_count,
                )
    except ReviewCollectionInputError as exc:
        st.error(str(exc))
        return
    except ReviewCollectionConfigurationError as exc:
        st.warning(str(exc))
        return
    except ReviewCollectionError as exc:
        logger.warning(
            "%s review collection failed (%s).",
            analysis_type,
            type(exc).__name__,
        )
        st.error(f"Review collection failed: {exc}")
        return
    except Exception:
        logger.exception("Unexpected error during %s review collection.", analysis_type)
        st.error(
            "An unexpected review collection error occurred. Please retry; "
            "check the application logs if it continues."
        )
        return

    state_key = lambda field: _review_state_key(analysis_type, field)
    target_id = selected_entity.get(
        "product_id" if analysis_type == "Product" else "restaurant_id"
    )
    st.session_state[state_key("reviews")] = collection.reviews
    st.session_state[state_key("duplicates_removed")] = (
        collection.duplicate_reviews_removed
    )
    st.session_state[state_key("requested_count")] = requested_count
    st.session_state[state_key("target_id")] = target_id
    st.session_state[state_key("query")] = search_query
    st.session_state[state_key("collection_complete")] = True

    if collection.duplicate_reviews_removed:
        st.info(
            f"Removed {collection.duplicate_reviews_removed} exact duplicate "
            "review(s)."
        )
    if not collection.reviews:
        st.warning(
            f"No reviews were available for this {analysis_type.casefold()}. "
            "Try again later or select a different listing."
        )
        return
    if len(collection.reviews) < requested_count:
        st.warning(
            f"Collected {len(collection.reviews)} unique review(s) out of "
            f"{requested_count} requested. Analysis will use the available reviews."
        )

    review_texts = [review["review_text"] for review in collection.reviews]
    try:
        with st.spinner("Analyzing reviews with the local Ollama model..."):
            analysis = analyze_reviews(
                review_texts,
                analysis_type=analysis_type,
            )
    except (
        ReviewAnalysisInputError,
        ReviewAnalysisPromptError,
        AnalysisResponseValidationError,
        OllamaError,
    ) as exc:
        _show_analysis_error(exc, analysis_type)
    except Exception as exc:
        _show_analysis_error(exc, analysis_type)
    else:
        st.session_state[state_key("analysis")] = analysis
        st.success(f"{analysis_type} review analysis complete.")


def _render_automatic_report(
    analysis_type: str,
    search_query: str,
    selected_entity: Mapping[str, Any],
    requested_count: int,
    reviews: list[dict[str, Any]],
    duplicates_removed: int,
    analysis: Mapping[str, Any] | None,
) -> None:
    is_product = analysis_type == "Product"
    report = build_report(
        search_query=search_query,
        analysis_type=analysis_type,
        product_or_restaurant_name=selected_entity["name"],
        requested_review_count=requested_count,
        collected_reviews=reviews,
        successfully_collected_review_count=len(reviews),
        duplicate_reviews_removed=duplicates_removed,
        reviews_analyzed_count=len(reviews) if analysis is not None else 0,
        analysis=analysis,
        product_listing=selected_entity if is_product else None,
        restaurant_listing=selected_entity if not is_product else None,
    )
    render_report_download(report, analysis_type)


def _render_reviews_and_analysis(
    analysis_type: str,
    search_query: str,
    selected_entity: Mapping[str, Any],
    requested_count: int,
) -> None:
    state_key = lambda field: _review_state_key(analysis_type, field)
    entity_id = selected_entity.get(
        "product_id" if analysis_type == "Product" else "restaurant_id"
    )
    matches_current_request = (
        st.session_state.get(state_key("collection_complete"), False)
        and st.session_state.get(state_key("target_id")) == entity_id
        and st.session_state.get(state_key("query")) == search_query
        and st.session_state.get(state_key("requested_count")) == requested_count
    )

    if st.button(
        "Collect Reviews and Analyze",
        type="primary",
        key=f"collect-and-analyze-{analysis_type.casefold()}",
    ):
        _collect_and_analyze(
            analysis_type,
            selected_entity,
            search_query,
            requested_count,
        )
        matches_current_request = st.session_state.get(
            state_key("collection_complete"),
            False,
        )

    if not matches_current_request:
        return

    reviews = st.session_state[state_key("reviews")]
    duplicates_removed = st.session_state[state_key("duplicates_removed")]
    analysis = st.session_state.get(state_key("analysis"))
    render_analysis_dashboard(analysis)
    render_review_information(
        reviews,
        requested_review_count=requested_count,
        successfully_collected_review_count=len(reviews),
        reviews_analyzed_count=len(reviews) if analysis is not None else None,
        duplicate_reviews_removed=duplicates_removed,
    )
    _render_automatic_report(
        analysis_type,
        search_query,
        selected_entity,
        requested_count,
        reviews,
        duplicates_removed,
        analysis,
    )


st.title("Automatic Search")
st.write(
    "Search for a product or restaurant, select the correct listing, "
    "then collect and analyze available reviews."
)

search_type = st.radio(
    "Search for",
    options=("Product", "Restaurant"),
    horizontal=True,
)
search_query = st.text_input(
    "Product or restaurant name",
    placeholder="Enter product or restaurant name",
    max_chars=200,
)
review_count = st.selectbox(
    "Number of reviews",
    options=(5, 10),
    index=0,
    format_func=lambda count: f"{count} reviews",
)

if not get_available_providers():
    st.info(
        "Automatic search and review collection require a SerpApi key. "
        "Configure SERPAPI_API_KEY in the local .env file."
    )

search_button_label = (
    "Search Products" if search_type == "Product" else "Search Restaurants"
)
if st.button(search_button_label, type="primary", key="automatic-search-submit"):
    if not search_query.strip():
        st.error("Enter a product or restaurant name before searching.")
    elif search_type == "Product":
        _clear_review_state("Product")
        st.session_state.pop("selected_product", None)
        st.session_state.pop("selected_product_query", None)
        st.session_state["product_search_query"] = search_query.strip()
        st.session_state["product_search_requested_review_count"] = review_count
        st.session_state["product_search_results"] = []
        st.session_state["product_search_completed"] = False
        try:
            with st.spinner("Searching product listings..."):
                products = search_products(search_query)
        except ProductSearchInputError as exc:
            st.error(str(exc))
        except ProductSearchConfigurationError as exc:
            st.warning(str(exc))
        except ProductSearchError as exc:
            st.error(f"Product search failed: {exc}")
        except Exception:
            logger.exception("Unexpected error during product search.")
            st.error(
                "An unexpected product search error occurred. Please retry; "
                "check the application logs if it continues."
            )
        else:
            st.session_state["product_search_results"] = products
            st.session_state["product_search_completed"] = True
            if products:
                st.success(f"Found {len(products)} matching products.")
            else:
                st.info("No matching products were found. Try a different query.")
    else:
        _clear_review_state("Restaurant")
        st.session_state.pop("selected_restaurant", None)
        st.session_state.pop("selected_restaurant_query", None)
        st.session_state["restaurant_search_query"] = search_query.strip()
        st.session_state["restaurant_search_requested_review_count"] = review_count
        st.session_state["restaurant_search_results"] = []
        st.session_state["restaurant_search_completed"] = False
        try:
            with st.spinner("Searching restaurant listings..."):
                restaurants = search_restaurants(search_query)
        except RestaurantSearchInputError as exc:
            st.error(str(exc))
        except RestaurantSearchConfigurationError as exc:
            st.warning(str(exc))
        except RestaurantSearchError as exc:
            st.error(f"Restaurant search failed: {exc}")
        except Exception:
            logger.exception("Unexpected error during restaurant search.")
            st.error(
                "An unexpected restaurant search error occurred. Please retry; "
                "check the application logs if it continues."
            )
        else:
            st.session_state["restaurant_search_results"] = restaurants
            st.session_state["restaurant_search_completed"] = True
            if restaurants:
                st.success(f"Found {len(restaurants)} matching restaurants.")
            else:
                st.info("No matching restaurants were found. Try a different query.")


if search_type == "Product":
    search_complete = st.session_state.get("product_search_completed", False)
    saved_query = st.session_state.get("product_search_query")
    saved_count = st.session_state.get("product_search_requested_review_count")
    if (
        search_complete
        and saved_query == search_query.strip()
        and saved_count == review_count
    ):
        products = st.session_state.get("product_search_results", [])
        if products:
            st.subheader("Matching products")
            for index, product in enumerate(products):
                validate_product_result(product)
                with st.container(border=True):
                    image_column, details_column = st.columns([1, 2])
                    if product["image_url"]:
                        image_column.image(
                            product["image_url"],
                            width="stretch",
                        )
                    else:
                        image_column.markdown(
                            '<div class="product-image-placeholder">'
                            "Image unavailable</div>",
                            unsafe_allow_html=True,
                        )
                    with details_column:
                        st.subheader(product["name"])
                        if product["brand"]:
                            st.write(f"Brand: {product['brand']}")
                        if product["price"]:
                            st.write(f"Price: {product['price']}")
                        else:
                            st.write("Price unavailable")
                        if product["currency"]:
                            st.write(f"Currency: {product['currency']}")
                        st.write(
                            f"Platform: {product['platform'] or 'Platform unavailable'}"
                        )
                        if product["product_url"]:
                            st.link_button("View Product", product["product_url"])
                        if st.button(
                            "Select This Product",
                            key=f"select-product-{index}",
                        ):
                            current = st.session_state.get("selected_product")
                            if (
                                not current
                                or current.get("product_id") != product["product_id"]
                            ):
                                _clear_review_state("Product")
                            st.session_state["selected_product"] = dict(product)
                            st.session_state["selected_product_query"] = saved_query

        selected_product = st.session_state.get("selected_product")
        if (
            selected_product
            and st.session_state.get("selected_product_query") == saved_query
        ):
            st.divider()
            st.subheader("Selected product")
            st.write(selected_product["name"])
            st.caption(
                f"Product identifier: {selected_product['product_id']} · "
                f"Listing source: {selected_product['platform'] or 'Not provided'}"
            )
            _render_reviews_and_analysis(
                "Product",
                saved_query,
                selected_product,
                saved_count,
            )
    elif search_complete and saved_query == search_query.strip():
        st.info("The review count changed. Search again to apply the new count.")


if search_type == "Restaurant":
    search_complete = st.session_state.get("restaurant_search_completed", False)
    saved_query = st.session_state.get("restaurant_search_query")
    saved_count = st.session_state.get(
        "restaurant_search_requested_review_count"
    )
    if (
        search_complete
        and saved_query == search_query.strip()
        and saved_count == review_count
    ):
        restaurants = st.session_state.get("restaurant_search_results", [])
        if restaurants:
            st.subheader("Matching restaurants")
            for index, restaurant in enumerate(restaurants):
                with st.container(border=True):
                    st.subheader(restaurant["name"])
                    if restaurant["address"]:
                        st.write(restaurant["address"])
                    if restaurant["category"]:
                        st.write(f"Category: {restaurant['category']}")
                    if restaurant["rating"] is not None:
                        st.write(
                            f"Google Maps listing rating: {restaurant['rating']:.1f} / 5"
                        )
                    if restaurant["review_count"] is not None:
                        st.write(
                            f"Google Maps listing review count: "
                            f"{restaurant['review_count']}"
                        )
                    st.caption(
                        f"Restaurant identifier: {restaurant['restaurant_id']} · "
                        f"Source: {restaurant['source_name']}"
                    )
                    if restaurant["website"]:
                        st.link_button("Restaurant website", restaurant["website"])
                    if restaurant["maps_url"]:
                        st.link_button("View on Google Maps", restaurant["maps_url"])
                    if st.button(
                        "Select This Restaurant",
                        key=f"select-restaurant-{index}",
                    ):
                        current = st.session_state.get("selected_restaurant")
                        if (
                            not current
                            or current.get("restaurant_id")
                            != restaurant["restaurant_id"]
                        ):
                            _clear_review_state("Restaurant")
                        st.session_state["selected_restaurant"] = dict(restaurant)
                        st.session_state["selected_restaurant_query"] = saved_query

        selected_restaurant = st.session_state.get("selected_restaurant")
        if (
            selected_restaurant
            and st.session_state.get("selected_restaurant_query") == saved_query
        ):
            st.divider()
            st.subheader("Selected restaurant")
            st.write(selected_restaurant["name"])
            st.caption(
                f"Restaurant identifier: {selected_restaurant['restaurant_id']} · "
                f"Source: {selected_restaurant['source_name']}"
            )
            _render_reviews_and_analysis(
                "Restaurant",
                saved_query,
                selected_restaurant,
                saved_count,
            )
    elif search_complete and saved_query == search_query.strip():
        st.info("The review count changed. Search again to apply the new count.")
