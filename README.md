# SmartReview.AI

[![Python](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.67.0-FF4B4B.svg)](https://streamlit.io/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama%20Local-111111.svg)](https://ollama.com/)
[![License](https://img.shields.io/badge/License-Not%20specified-lightgrey.svg)](#25-license)

SmartReview.AI is a local-first Streamlit application for turning customer reviews into structured, actionable insights. It supports two workflows: automatic review collection (for products or restaurants via SerpApi) and manual review analysis. In both cases, analysis is performed by a locally running Ollama model, and the app generates a validated JSON report you can download.

---

## Table of Contents

- [1. Project Title and Introduction](#1-project-title-and-introduction)
- [2. Project Overview](#2-project-overview)
- [3. Problem Statement](#3-problem-statement)
- [4. Key Features](#4-key-features)
- [5. How SmartReview.AI Works](#5-how-smartreviewai-works)
- [6. Application Workflow](#6-application-workflow)
- [7. Technology Stack](#7-technology-stack)
- [8. AI Model Information](#8-ai-model-information)
- [9. System Architecture](#9-system-architecture)
- [10. Project Folder Structure](#10-project-folder-structure)
- [11. Prerequisites](#11-prerequisites)
- [12. Installation and Setup](#12-installation-and-setup)
- [13. Environment Variables](#13-environment-variables)
- [14. SerpApi Configuration](#14-serpapi-configuration)
- [15. Ollama Installation and Model Setup](#15-ollama-installation-and-model-setup)
- [16. Running the Application](#16-running-the-application)
- [17. How to Use the Application](#17-how-to-use-the-application)
- [18. Sample Analysis Report](#18-sample-analysis-report)
- [19. JSON Report Downloads](#19-json-report-downloads)
- [20. Automated Testing](#20-automated-testing)
- [21. Troubleshooting](#21-troubleshooting)
- [22. Security and Privacy](#22-security-and-privacy)
- [23. Current Limitations](#23-current-limitations)
- [24. Future Improvements](#24-future-improvements)
- [25. License](#25-license)

---

## 1. Project Title and Introduction

**SmartReview.AI** is an AI-powered review intelligence app built with Python and Streamlit. It helps you quickly understand what customers are saying by collecting (or accepting) reviews, analyzing them with a local LLM through Ollama, and presenting the results in a structured dashboard with a downloadable JSON report.

The project is designed to be practical and transparent:
- It uses real review/search data from SerpApi for automatic workflows (when configured).
- It keeps AI analysis local by calling an Ollama model on your machine.
- It validates AI output before displaying or exporting it.

## 2. Project Overview

SmartReview.AI provides a simple web UI with three navigation pages:

- **Home** (`app.py`): landing page and workflow selection.
- **Automatic Search** (`pages/1_Automatic_Search.py`): search for a product or restaurant, select a listing, collect reviews, analyze them, and download a report.
- **Manual Reviews** (`pages/1_Manual_Review_Analysis.py`): paste reviews manually, analyze them, inspect validated JSON, and download a report.

The codebase is organized into small modules for search, review collection, Ollama communication, prompt building, response validation, and report generation. Configuration is centralized in `config/settings.py` and loaded from a local `.env` file.

## 3. Problem Statement

Customer reviews contain useful signals, but they are hard to use at scale:

- Reviews are unstructured and time-consuming to read manually.
- Feedback is spread across platforms and listings.
- Teams need a quick way to identify sentiment, recurring issues, and improvement opportunities.
- Sending customer feedback to third-party LLM APIs may be undesirable for privacy or cost reasons.

SmartReview.AI addresses this by providing a local, structured review-analysis workflow that works with either collected reviews or manually supplied text.

## 4. Key Features

- **Local AI analysis with Ollama**: generates structured insights using a locally configured model.
- **Automatic product review workflow**: searches Google Shopping listings via SerpApi, collects available Google product reviews, and analyzes them.
- **Automatic restaurant review workflow**: searches Google Maps listings via SerpApi, collects Google Maps reviews (with pagination support), and analyzes them.
- **Manual review analysis workflow**: accepts pasted reviews (one per line), with selectable output language and temperature.
- **Validated AI output**: parses and validates the model response against a strict JSON schema before display/export.
- **Review deduplication**: removes exact duplicate review text (case/whitespace-normalized) while keeping the first-seen record.
- **Structured results dashboard**: shows sentiment, AI-estimated rating, summary, positives/negatives, pain points, suggestions, best-for, and keywords.
- **JSON report download**: exports a structured report for the selected workflow.
- **Safe configuration handling**: loads settings from `.env` via `python-dotenv`; API keys are not hardcoded.
- **Automated tests**: includes unit/UI-style tests (using `unittest` and Streamlit `AppTest`) for core modules and pages.

## 5. How SmartReview.AI Works

At a high level, SmartReview.AI follows this pattern:

1. **Collect input reviews**
   - *Automatic*: fetch listings and reviews from SerpApi (Google Shopping / Google Maps / Google Maps Reviews).
   - *Manual*: read review lines entered by the user.
2. **Prepare and clean review data**
   - Trim/normalize review entries.
   - Remove exact duplicate review text during automatic collection.
3. **Build a prompt**
   - Load a workflow-specific prompt template from `prompts/`.
   - Insert the output language and the reviews as JSON data.
4. **Call the local Ollama model**
   - Send a non-streaming chat request to `OLLAMA_BASE_URL` using the configured model.
5. **Validate the response**
   - Parse JSON (including fenced JSON if returned) and validate required fields/types.
6. **Render and export**
   - Display the analysis and review details in Streamlit.
   - Build and download a JSON report.

## 6. Application Workflow

### 6.1 Automatic Product Review Analysis

This workflow is implemented in `pages/1_Automatic_Search.py` with supporting modules.

1. User selects **Product** and enters a product name.
2. User selects the number of reviews to collect: **5** or **10**.
3. The app searches Google Shopping results via SerpApi (`engine=google_shopping`, `gl=in`, `hl=en`).
4. The app displays normalized product listings (name, brand, price/currency, platform, image/link when available).
5. User selects a product listing.
6. The app collects available reviews using SerpApi Google Product results (`engine=google_product`, `product_id=...`).
7. Reviews are normalized and exact duplicates are removed.
8. The app analyzes the collected review texts using the local Ollama model and the `product_prompt.txt` template.
9. The app displays the analysis and review details, then offers a JSON report download.

### 6.2 Automatic Restaurant Review Analysis

1. User selects **Restaurant** and enters a restaurant name.
2. User selects the number of reviews to collect: **5** or **10**.
3. The app searches Google Maps local results via SerpApi (`engine=google_maps`, `type=search`, `gl=in`, `hl=en`).
4. The app displays normalized restaurant listings (name, address/category, rating/review count, identifiers, links when available).
5. User selects a restaurant listing.
6. The app collects reviews using SerpApi Google Maps Reviews (`engine=google_maps_reviews`) using `data_id` when available (or `place_id` fallback).
7. The collector follows supported pagination tokens (when present) and removes exact duplicate review text.
8. The app analyzes collected reviews using the local Ollama model and the `restaurant_prompt.txt` template.
9. The app displays the analysis and review details, then offers a JSON report download.

### 6.3 Manual Review Analysis

1. User opens **Manual Reviews**.
2. User pastes reviews (one review per line; blank lines are ignored).
3. User selects an output language (English, Hindi, Telugu, Tamil, Kannada, or Other/custom).
4. User adjusts the temperature (0.0 to 1.0).
5. The app builds a prompt using `manual_prompt.txt` and sends it to the local Ollama model.
6. The response is parsed and validated against the required schema.
7. The app displays the dashboard, review information, validated JSON (in an expander), and a JSON download button.

### 6.4 Workflow Diagram

```mermaid
flowchart TD
    A[User opens SmartReview.AI] --> B{Choose workflow}
    B -->|Automatic Search| C[Select Product or Restaurant]
    B -->|Manual Reviews| D[Paste reviews manually]

    C --> E[Enter query + choose 5 or 10 reviews]
    E --> F[Search listings via SerpApi]
    F --> G[Select a listing]
    G --> H[Collect available reviews via SerpApi]
    H --> I[Normalize + deduplicate reviews]
    I --> J{Reviews available?}
    J -->|No| K[Show warning / no-data message]
    J -->|Yes| L[Build prompt from template]

    D --> M[Prepare non-empty review lines]
    M --> N[Choose language + temperature]
    N --> L

    L --> O[Call local Ollama model]
    O --> P[Parse and validate JSON response]
    P --> Q[Render analysis dashboard]
    Q --> R[Build JSON report]
    R --> S[Download JSON report]
```

## 7. Technology Stack

| Category | Technology | Notes (from project files) |
|---|---|---|
| Language | Python | Project virtual environment (`.venv/pyvenv.cfg`) uses Python 3.13.14; dependencies target modern Python. |
| Web UI | Streamlit | `streamlit==1.67.0` (from `requirements.txt`) |
| LLM runtime | Ollama (local) | Accessed via HTTP API (`/api/tags`, `/api/chat`) |
| Search / review data | SerpApi | Used for Google Shopping, Google Maps, Google Product reviews, Google Maps reviews |
| HTTP / networking | Python stdlib (`urllib`, `ssl`, `socket`) | Used for SerpApi and Ollama requests |
| Config | `python-dotenv` | `python-dotenv==1.2.4`; loads `.env` from project root |
| TLS certificates | `certifi` | `certifi==2026.11.20`; used for SerpApi HTTPS requests |
| Testing | `unittest` + Streamlit AppTest | Tests live in `tests/` |

### Python Dependencies (`requirements.txt`)

```txt
streamlit==1.67.0
python-dotenv==1.2.4
certifi==2026.11.20
```

## 8. AI Model Information

SmartReview.AI uses a **local Ollama model** configured through environment variables.

- **Default base URL**: `http://localhost:11434` (`OLLAMA_BASE_URL`)
- **Default model**: `llama3.2:3b` (`OLLAMA_MODEL`)
- **Default timeout**: `120` seconds (`OLLAMA_TIMEOUT_SECONDS`)

How the model is used in code:

- `modules/ollama_client.py` checks available local models via `GET /api/tags`.
- It sends analysis prompts via `POST /api/chat` with `stream: false`.
- The client validates the response structure and returns the assistant text content.
- If the configured model is missing, the app reports a clear error and suggests pulling the model manually (for example, `ollama pull llama3.2:3b`).

**Important:** Ollama must be running locally, and the configured model must already be installed/pulled on your machine.

## 9. System Architecture

### 9.1 Architecture Diagram

```mermaid
flowchart LR
    U[User] --> ST[Streamlit UI<br/>app.py + pages/]

    ST --> AS[Automatic Search Page]
    ST --> MR[Manual Reviews Page]

    AS --> PS[modules/product_search.py]
    AS --> RS[modules/restaurant_search.py]
    AS --> RC[modules/review_collector.py]
    MR --> RA[modules/review_analyzer.py]
    AS --> RA

    PS --> SC[modules/serpapi_client.py]
    RS --> SC
    RC --> SC
    SC --> SA[(SerpApi Endpoints)]

    RA --> PR[Prompt Templates<br/>prompts/*.txt]
    RA --> OC[modules/ollama_client.py]
    OC --> OL[(Local Ollama API<br/>http://localhost:11434)]

    RA --> RV[modules/response_validator.py]
    RV --> RG[modules/report_generator.py]
    AS --> RG
    MR --> RG
    RG --> UI[Dashboard + JSON Download]

    CFG[config/settings.py<br/>.env / .env.example] --> SC
    CFG --> OC
    CFG --> PS
    CFG --> RS
    CFG --> RC
```

### 9.2 Component Responsibilities

| Component | Responsibility |
|---|---|
| `app.py` | Streamlit entry point, navigation, shared styling load |
| `pages/1_Automatic_Search.py` | Product/restaurant search UI, selection, collection, analysis orchestration |
| `pages/1_Manual_Review_Analysis.py` | Manual review input, language/temperature controls, analysis and export |
| `modules/serpapi_client.py` | Shared SerpApi HTTP client, error handling, SSL/cert handling |
| `modules/product_search.py` | Product search + normalization/URL validation |
| `modules/restaurant_search.py` | Restaurant search + normalization |
| `modules/review_collector.py` | Product/restaurant review collection, normalization, deduplication |
| `modules/ollama_client.py` | Ollama connectivity/model checks and chat generation |
| `modules/review_analyzer.py` | Prompt loading, review preparation, analysis orchestration |
| `modules/response_validator.py` | Strict JSON parsing/validation for model output |
| `modules/report_generator.py` | Report building, JSON serialization, dashboard rendering/download |
| `config/settings.py` | Environment loading and shared settings/constants |

## 10. Project Folder Structure

```text
SmartReview.AI/
├── app.py                          # Streamlit entry point and homepage/navigation
├── requirements.txt                # Python dependencies
├── .env.example                    # Example environment variables (no real secrets)
├── .gitignore                      # Git ignore rules
├── README.md                       # Project documentation
├── assets/
│   └── style.css                   # Custom Streamlit UI styles
├── config/
│   ├── __init__.py
│   └── settings.py                 # Loads .env and exposes shared settings
├── data/
│   └── collected_reviews/          # Data folder present in repo (currently empty)
├── modules/
│   ├── __init__.py
│   ├── ollama_client.py            # Local Ollama API client
│   ├── product_search.py           # SerpApi Google Shopping search/normalization
│   ├── report_generator.py         # Report building/rendering/JSON download
│   ├── response_validator.py       # AI response parsing and schema validation
│   ├── restaurant_search.py        # SerpApi Google Maps search/normalization
│   ├── review_analyzer.py          # Prompt building and analysis orchestration
│   ├── review_collector.py         # Review collection + deduplication
│   └── serpapi_client.py           # Shared SerpApi request/error handling
├── pages/
│   ├── 1_Automatic_Search.py       # Automatic product/restaurant workflow UI
│   └── 1_Manual_Review_Analysis.py # Manual review workflow UI
├── prompts/
│   ├── manual_prompt.txt           # Manual analysis prompt template
│   ├── product_prompt.txt          # Product analysis prompt template
│   └── restaurant_prompt.txt       # Restaurant analysis prompt template
├── reports/                        # Generated report outputs may be stored here (gitignored patterns apply)
└── tests/
    ├── test_home_and_search.py
    ├── test_manual_review.py
    ├── test_ollama_client.py
    ├── test_product_search.py
    ├── test_report_generator.py
    ├── test_restaurant_search.py
    └── test_review_collection.py
```

> Note: Local/runtime folders such as `.venv/` and `__pycache__/` may exist on your machine but are not part of the application source.

## 11. Prerequisites

Before running SmartReview.AI, make sure you have:

- **Windows/macOS/Linux** with a terminal (examples below include Windows PowerShell commands)
- **Python 3.13+ recommended** (the included local virtual environment in this workspace was created with Python 3.13.14; `requirements.txt` does not enforce a Python version)
- **pip** (Python package manager)
- **Ollama** installed locally (required for analysis)
- **A pulled Ollama model** matching your configuration (default: `llama3.2:3b`)
- **SerpApi API key** (required only for automatic product/restaurant search and review collection)
- Internet access for SerpApi requests (automatic workflows only)

## 12. Installation and Setup

### 12.1 Clone or open the project

Place the project in a folder on your machine. The actual project path used in this workspace is:

```text
D:\SmartReview.AI
```

> Use your own local path if different. Do **not** use `D:\SmartReview\.AI` (incorrect path).

### 12.2 Create and activate a virtual environment (Windows PowerShell)

```powershell
cd D:\SmartReview.AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 12.3 Install dependencies

```powershell
pip install -r requirements.txt
```

### 12.4 Create your local `.env` file

Copy the example file and edit values as needed:

```powershell
Copy-Item .env.example .env
```

Then open `.env` and set your local values (especially `SERPAPI_API_KEY` if you plan to use automatic search).

## 13. Environment Variables

SmartReview.AI loads environment variables from `.env` in the project root using `python-dotenv` (`config/settings.py`).

### `.env.example`

```env
SERPAPI_API_KEY=your_serpapi_api_key_here
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
OLLAMA_TIMEOUT_SECONDS=120
PRODUCT_SEARCH_TIMEOUT_SECONDS=15
```

### Variable Reference

| Variable | Required | Default | Used by | Description |
|---|---|---:|---|---|
| `SERPAPI_API_KEY` | Required for automatic workflows | empty string | `product_search.py`, `restaurant_search.py`, `review_collector.py` (via settings) | SerpApi key used for search and review collection requests. |
| `OLLAMA_BASE_URL` | Optional | `http://localhost:11434` | `ollama_client.py` | Base URL for the local Ollama API. Trailing slash is trimmed. |
| `OLLAMA_MODEL` | Optional | `llama3.2:3b` | `ollama_client.py` | Exact local Ollama model name to use for analysis. |
| `OLLAMA_TIMEOUT_SECONDS` | Optional | `120` | `ollama_client.py` | Timeout (seconds) for Ollama API requests. Must be a positive integer. |
| `PRODUCT_SEARCH_TIMEOUT_SECONDS` | Optional | `15` | `product_search.py`, `restaurant_search.py`, `review_collector.py` | Timeout (seconds) for SerpApi requests. Must be a positive integer. |

### Notes

- `.env` is ignored by Git (see `.gitignore`).
- `config/settings.py` loads `.env` with `override=False`, so existing process environment variables are not overwritten.
- Invalid non-positive timeout values raise a `ValueError` during settings import.

## 14. SerpApi Configuration

SerpApi is used for the **automatic** workflows (search + review collection). The manual review workflow does **not** require SerpApi.

### What SerpApi is used for in this project

- **Product search**: `engine=google_shopping`
- **Restaurant search**: `engine=google_maps` (`type=search`)
- **Product reviews**: `engine=google_product` (`product_id`, `offer_view=true`)
- **Restaurant reviews**: `engine=google_maps_reviews` (using `data_id` or `place_id`, with pagination token support)

### Setup steps

1. Create a SerpApi account and obtain an API key from [SerpApi](https://serpapi.com/).
2. Add the key to your local `.env` file:

   ```env
   SERPAPI_API_KEY=your_real_key_here
   ```

3. Restart the Streamlit app after changing `.env`.

### Limits and behavior to know

- SerpApi usage is subject to your SerpApi plan/quota and rate limits.
- The app catches common SerpApi issues (missing key, auth failure, rate limit, timeout/connection errors, invalid responses) and shows user-friendly messages.
- If `SERPAPI_API_KEY` is not configured, the Automatic Search page displays a configuration warning.
- Automatic product/restaurant search requests are currently configured with `gl=in` and `hl=en` in code.

## 15. Ollama Installation and Model Setup

SmartReview.AI analyzes reviews by calling a **local Ollama instance**. This is required for both automatic analysis and manual analysis.

### 15.1 Install Ollama

Install Ollama for your OS from the official site:

- [https://ollama.com/download](https://ollama.com/download)

### 15.2 Start Ollama

Make sure the Ollama service is running locally. By default, the app expects it at:

```text
http://localhost:11434
```

### 15.3 Pull the configured model

The default model configured in `.env.example` is `llama3.2:3b`. Pull it manually:

```bash
ollama pull llama3.2:3b
```

If you change `OLLAMA_MODEL` in `.env`, pull that exact model name instead.

### 15.4 Verify the model is available (optional)

```bash
ollama list
```

You should see the configured model name in the local model list.

## 16. Running the Application

From the project root (`D:\SmartReview.AI`), with your virtual environment activated:

```powershell
streamlit run app.py
```

Streamlit will start a local web server and print a local URL (typically `http://localhost:8501`).

### Before you click "Analyze"

- Ensure **Ollama is running**.
- Ensure the configured **Ollama model is pulled**.
- Ensure **`SERPAPI_API_KEY`** is set if you want to use Automatic Search.

## 17. How to Use the Application

### 17.1 Home Page

- Launch the app and choose one of the two workflows:
  - **Automatic Search**
  - **Manual Reviews**

### 17.2 Automatic Search (Product or Restaurant)

1. Open **Automatic Search**.
2. Choose **Product** or **Restaurant**.
3. Enter a product/restaurant name.
4. Select **5 reviews** or **10 reviews**.
5. Click **Search Products** or **Search Restaurants**.
6. Review the matching listings and click **Select This Product** / **Select This Restaurant**.
7. Click **Collect Reviews and Analyze**.
8. Review the dashboard, review details, and download the JSON report.

### 17.3 Manual Reviews

1. Open **Manual Reviews**.
2. Paste one review per line.
3. Select output language (or choose **Other** and enter a custom language).
4. Adjust **Temperature** (lower = more consistent, higher = more variation).
5. Click **Analyze Reviews**.
6. Review the results, expand **View validated JSON** if needed, and download the JSON report.

## 18. Sample Analysis Report

The model response is validated into a fixed schema (see `modules/response_validator.py` and prompt templates). Below is a **representative example** of the analysis portion (values will vary based on reviews and model output).

```json
{
  "overall_sentiment": "Mixed",
  "estimated_rating": 3.6,
  "summary": "Customers like the core product quality, but several reviews mention slow delivery.",
  "top_positives": [
    "Good build quality",
    "Easy to use"
  ],
  "top_negatives": [
    "Delivery took longer than expected"
  ],
  "customer_pain_points": [
    "Slow shipping",
    "Limited delivery updates"
  ],
  "business_suggestions": [
    "Improve shipping timelines",
    "Provide clearer delivery tracking updates"
  ],
  "best_for": [
    "Users who prioritize product quality over fast delivery"
  ],
  "keywords": [
    "quality",
    "easy to use",
    "delivery",
    "shipping"
  ]
}
```

### Fields in the validated analysis

- `overall_sentiment` (one of: `Positive`, `Neutral`, `Negative`, `Mixed`)
- `estimated_rating` (number from `1.0` to `5.0`, AI-estimated)
- `summary` (non-empty string)
- `top_positives` (list of strings)
- `top_negatives` (list of strings)
- `customer_pain_points` (list of strings)
- `business_suggestions` (list of strings)
- `best_for` (list of strings)
- `keywords` (list of strings)

## 19. JSON Report Downloads

SmartReview.AI builds a structured JSON report using `modules/report_generator.py` and exposes it via a Streamlit download button.

### Download behavior by workflow

| Workflow | Download filename |
|---|---|
| Product | `smartreview_product_report.json` |
| Restaurant | `smartreview_restaurant_report.json` |
| Manual | `smartreview_manual_report.json` |

### What the report includes

The report combines workflow metadata and available analysis/review data, including:

- `search_query`
- `analysis_type` (`Product`, `Restaurant`, or `Manual`)
- `product_or_restaurant_name`
- `requested_review_count`
- `successfully_collected_review_count`
- `reviews_analyzed_count`
- `duplicate_reviews_removed`
- `source_information` (deduplicated source name/URL pairs when available)
- `collected_reviews` (normalized review records)
- `analyzed_reviews` (review records used for analysis context, where applicable)
- `product_listing` / `restaurant_listing` (selected listing details when applicable)
- `analysis` (validated AI analysis or `null`)
- `generated_at` (UTC ISO timestamp)

### Notes

- Reports are generated in-memory for download; the app does not require a database.
- The `.gitignore` excludes generated report files under `reports/` patterns (e.g., `reports/generated/`, `reports/*.json`, etc.).
- JSON serialization uses UTF-8 and pretty-printed indentation.

## 20. Automated Testing

The project includes automated tests in the `tests/` directory (Python `unittest` style; many tests also use `streamlit.testing.v1.AppTest`).

### Run all tests

```powershell
python -m unittest discover -s tests
```

### Run a specific test file

```powershell
python -m unittest tests.test_manual_review
```

### Test coverage areas (by file)

- `tests/test_home_and_search.py` - homepage/navigation and automatic search UI behavior
- `tests/test_manual_review.py` - manual review prep/validation/UI flow
- `tests/test_ollama_client.py` - Ollama client success/error handling
- `tests/test_product_search.py` - product search, normalization, provider behavior
- `tests/test_restaurant_search.py` - restaurant search/normalization/selection flow
- `tests/test_review_collection.py` - review collection, pagination, deduplication
- `tests/test_report_generator.py` - report structure, serialization, rendering helpers

## 21. Troubleshooting

### `SERPAPI_API_KEY` is missing / automatic search is unavailable

- **Symptom**: Automatic Search page warns that SerpApi is not configured.
- **Fix**: Create/update `.env` in the project root and set `SERPAPI_API_KEY=...`, then restart the app.

### SerpApi authentication or quota/rate-limit errors

- **Symptom**: Messages about rejected API key or quota/rate limit reached.
- **Fix**: Verify the key value in `.env`, confirm your SerpApi account/quota, and retry later if rate-limited.

### "Could not connect to Ollama..."

- **Symptom**: Analysis fails with an Ollama connection error.
- **Fix**:
  - Make sure Ollama is installed and running.
  - Confirm `OLLAMA_BASE_URL` is correct (default `http://localhost:11434`).
  - Check local firewall/proxy settings if you customized the URL.

### "Model ... is not available locally"

- **Symptom**: App reports the configured Ollama model is unavailable.
- **Fix**: Pull the exact configured model name, for example:

  ```bash
  ollama pull llama3.2:3b
  ```

### Ollama response validation fails

- **Symptom**: The app reports the AI response was invalid or did not pass validation.
- **Fix**:
  - Retry the analysis (LLM outputs can vary).
  - Lower the temperature in Manual Reviews for more consistent output.
  - Confirm the selected model is responding correctly in Ollama.

### No reviews collected for a selected listing

- **Symptom**: App reports no reviews were available.
- **Fix**: Try another listing, try again later, or switch to Manual Reviews if you already have review text.

### Changed review count but results did not refresh

- **Symptom**: App asks you to search again after changing the review count.
- **Fix**: This is expected behavior. Run a new search so the selected count is applied to the new workflow state.

## 22. Security and Privacy

- **Local LLM inference**: Review analysis is sent to your local Ollama instance (configured by `OLLAMA_BASE_URL`), not to a cloud LLM API by this application code.
- **Secrets in `.env`**: API keys are loaded from environment variables; `.env` is gitignored.
- **No hardcoded API key**: The code reads `SERPAPI_API_KEY` from settings/environment.
- **URL safety checks**: Product/restaurant links and image URLs are validated before display/use (HTTP/HTTPS only; unsafe/local/private URLs are rejected).
- **Prompt-injection awareness**: Prompt templates explicitly instruct the model to treat review text as untrusted data/evidence only.
- **No credential logging in UI**: User-facing errors are sanitized; raw secrets should not be placed in source files.

**Important:** Do not commit your `.env` file or share API keys. If you use SerpApi, review content and queries are sent to SerpApi endpoints as part of the automatic workflow.

## 23. Current Limitations

- **No live demo/backend deployment included**: the app is designed to run locally.
- **SerpApi dependency for automatic workflows**: automatic search/collection will not function without a valid `SERPAPI_API_KEY`.
- **Ollama dependency for analysis**: both workflows require a running local Ollama service and an installed model.
- **Fixed review count options**: automatic collection supports **5 or 10** reviews (by design in the UI/collector).
- **Source coverage is specific**: automatic workflows are implemented for Google Shopping products and Google Maps restaurants/reviews via SerpApi.
- **Review collection depends on available provider data**: some listings may have few or no retrievable reviews.
- **Model output variability**: even with validation, LLMs may occasionally produce invalid responses that require retry.
- **No persistent database**: the app stores workflow state in Streamlit session state and exports JSON reports for download.
- **No screenshots committed in `assets/`**: this README does not embed screenshots because no image screenshots were found in the project.

## 24. Future Improvements

Possible next steps (not implemented in the current codebase):

- Add screenshots/GIFs of the UI to `assets/` and embed them in the README.
- Add support for more review sources/providers behind the existing provider-style interfaces.
- Add configurable review limits and richer filtering/sorting of collected reviews.
- Add export formats beyond JSON (CSV/PDF) if needed.
- Add persistent storage/history for past analyses.
- Add CI workflow configuration (e.g., GitHub Actions) to run tests automatically.
- Add a `LICENSE` file and update the badge/section accordingly.

## 25. License

No license file was found in this repository at the time of documentation update.

If you plan to publish or share this project, add a `LICENSE` file (for example, MIT, Apache-2.0, or another license of your choice) and update this section.
