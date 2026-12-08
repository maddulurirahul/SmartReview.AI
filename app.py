"""Streamlit entry point and homepage for SmartReview.AI."""

from pathlib import Path

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parent


def render_homepage() -> None:
    """Render the project landing page and navigation cards."""
    st.markdown(
        '<p class="eyebrow">LOCAL REVIEW INTELLIGENCE</p>',
        unsafe_allow_html=True,
    )
    st.title("SmartReview.AI")
    st.markdown(
        '<p class="hero-subtitle">AI-powered Review Intelligence</p>',
        unsafe_allow_html=True,
    )
    st.write(
        "Understand customer feedback with local AI analysis. "
        "Choose a workflow to get started."
    )
    st.header("Choose your analysis mode")

    automatic_column, manual_column = st.columns(2, gap="large")
    with automatic_column:
        st.markdown(
            """
            <section class="mode-card">
              <span class="mode-kicker">AVAILABLE NOW</span>
              <h3>Automatic Search</h3>
              <p>Search product or restaurant listings, collect available reviews,
              and analyze feedback with local AI.</p>
            </section>
            """,
            unsafe_allow_html=True,
        )
        st.page_link(
            AUTOMATIC_SEARCH_PAGE,
            label="Open Automatic Search",
            icon=":material/search:",
        )

    with manual_column:
        st.markdown(
            """
            <section class="mode-card">
              <span class="mode-kicker">AVAILABLE NOW</span>
              <h3>Manual Reviews</h3>
              <p>Paste customer reviews and receive a validated,
              structured analysis from your local Ollama model.</p>
            </section>
            """,
            unsafe_allow_html=True,
        )
        st.page_link(
            MANUAL_REVIEWS_PAGE,
            label="Open Manual Reviews",
            icon=":material/rate_review:",
        )


st.set_page_config(
    page_title="SmartReview.AI",
    page_icon=":material/insights:",
    layout="wide",
)

HOME_PAGE = st.Page(
    render_homepage,
    title="Home",
    icon=":material/home:",
    default=True,
)
AUTOMATIC_SEARCH_PAGE = st.Page(
    "pages/1_Automatic_Search.py",
    title="Automatic Search",
    icon=":material/search:",
)
MANUAL_REVIEWS_PAGE = st.Page(
    "pages/1_Manual_Review_Analysis.py",
    title="Manual Reviews",
    icon=":material/rate_review:",
)

current_page = st.navigation(
    [HOME_PAGE, AUTOMATIC_SEARCH_PAGE, MANUAL_REVIEWS_PAGE]
)

custom_css = (PROJECT_ROOT / "assets" / "style.css").read_text(encoding="utf-8")
st.markdown(f"<style>{custom_css}</style>", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### SmartReview.AI")
    st.caption("AI-powered Review Intelligence")

current_page.run()
