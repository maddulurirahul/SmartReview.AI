"""Streamlit page for analyzing reviews entered manually by the user."""

import hashlib
import json
import logging

import streamlit as st

from modules.ollama_client import (
    OllamaConnectionError,
    OllamaError,
    OllamaHTTPError,
    OllamaModelNotFoundError,
    OllamaResponseError,
)
from modules.response_validator import AnalysisResponseValidationError
from modules.report_generator import (
    build_report,
    build_review_records,
    render_analysis_dashboard,
    render_report_download,
    render_review_information,
)
from modules.review_analyzer import (
    ReviewAnalysisInputError,
    ReviewAnalysisPromptError,
    analyze_reviews,
    prepare_reviews,
)


logger = logging.getLogger(__name__)

st.title("Manual Reviews")
st.write(
    "Paste customer reviews below. Enter one review per line; blank lines are ignored."
)

review_text = st.text_area(
    "Customer reviews",
    height=260,
    placeholder="The product is easy to use and works well.\nShipping took longer than expected.",
    help="Each non-empty line is treated as one review. Reviews are sent to your local Ollama model for analysis.",
)
reviews = prepare_reviews(review_text)
st.metric("Valid reviews", len(reviews))
if not reviews:
    st.info("Enter at least one non-empty review to enable analysis.")

language_options = ["English", "Hindi", "Telugu", "Tamil", "Kannada", "Other"]
selected_language = st.selectbox("Output language", language_options)
if selected_language == "Other":
    custom_language = st.text_input(
        "Enter the output language",
        placeholder="For example, Spanish",
    )
    output_language = custom_language.strip()
else:
    output_language = selected_language

temperature = st.slider(
    "Temperature",
    min_value=0.0,
    max_value=1.0,
    value=0.2,
    step=0.05,
    format="%.2f",
    help="Lower values are more consistent; higher values allow more variation.",
)
st.caption(f"Selected temperature: {temperature:.2f}")

signature_data = json.dumps(
    {
        "reviews": reviews,
        "output_language": output_language,
        "temperature": temperature,
    },
    ensure_ascii=False,
    sort_keys=True,
)
input_signature = hashlib.sha256(signature_data.encode("utf-8")).hexdigest()
if st.session_state.get("_manual_analysis_signature") != input_signature:
    st.session_state.pop("_manual_analysis_result", None)
    st.session_state.pop("_manual_analysis_signature", None)

if st.button("Analyze Reviews", type="primary", disabled=not reviews):
    st.session_state.pop("_manual_analysis_result", None)
    st.session_state.pop("_manual_analysis_signature", None)

    if not output_language:
        st.error("Enter an output language before analyzing reviews.")
    else:
        try:
            with st.spinner("Analyzing reviews with the local Ollama model..."):
                result = analyze_reviews(
                    reviews,
                    output_language=output_language,
                    temperature=temperature,
                )
        except ReviewAnalysisInputError as exc:
            st.error(str(exc))
        except ReviewAnalysisPromptError as exc:
            st.error(f"The analysis prompt could not be prepared: {exc}")
        except OllamaModelNotFoundError:
            st.error(
                "The configured Ollama model is unavailable. Check your local "
                "model setup and retry."
            )
            logger.warning("Manual analysis model is unavailable.")
        except OllamaConnectionError:
            st.error(
                "Could not connect to Ollama. Confirm it is running locally and retry."
            )
            logger.warning("Manual analysis could not connect to Ollama.")
        except OllamaHTTPError as exc:
            st.error("Ollama returned an HTTP error. Please retry.")
            logger.warning(
                "Manual analysis received Ollama HTTP status %s.",
                exc.status_code,
            )
        except OllamaResponseError:
            st.error("Ollama returned an unusable response. Please retry.")
            logger.warning("Manual analysis received an unusable Ollama response.")
        except AnalysisResponseValidationError as exc:
            st.error(f"The generated analysis did not pass validation: {exc}")
        except OllamaError as exc:
            st.error(f"Ollama analysis failed: {exc}")
        except Exception:
            logger.exception("Unexpected error during manual review analysis.")
            st.error(
                "An unexpected error occurred while analyzing reviews. "
                "Please try again; if the problem continues, check the application logs."
            )
        else:
            st.session_state["_manual_analysis_result"] = result
            st.session_state["_manual_analysis_signature"] = input_signature
            st.success("Analysis complete. The generated response passed validation.")

analysis = st.session_state.get("_manual_analysis_result")
if analysis is not None and st.session_state.get(
    "_manual_analysis_signature"
) == input_signature:
    st.divider()
    review_records = build_review_records(reviews)
    report = build_report(
        search_query=None,
        analysis_type="Manual",
        requested_review_count=None,
        analyzed_reviews=review_records,
        successfully_collected_review_count=0,
        reviews_analyzed_count=len(reviews),
        analysis=analysis,
    )
    render_analysis_dashboard(analysis)
    render_review_information(
        review_records,
        requested_review_count=None,
        successfully_collected_review_count=0,
        reviews_analyzed_count=len(reviews),
    )

    with st.expander("View validated JSON"):
        st.json(analysis)
    render_report_download(report, "Manual")
