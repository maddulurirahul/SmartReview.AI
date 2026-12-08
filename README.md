# SmartReview.AI

SmartReview.AI is a local-first Streamlit application for searching product and restaurant listings, collecting available customer reviews, and analyzing feedback with a local Ollama model. It also supports manual review analysis and JSON report downloads.

## Features

- Search Google Shopping for products and Google Maps for restaurants through SerpApi.
- Select a listing and request 5 or 10 reviews.
- Collect available product or restaurant reviews, remove text duplicates, and report when fewer than requested are available.
- Analyze collected or manually entered reviews with Ollama and validate the structured response.
- View sentiment, rating estimate, summary, review themes, source details, and review text.
- Download workflow-specific JSON reports without including configuration or credentials.
- Use the interface on desktop or narrow mobile screens.

Search and review collection require a configured SerpApi key. AI analysis requires Ollama to be running with the configured model installed.

## Technology

- Python 3.13 (the version used by the project virtual environment)
- Streamlit 1.67.0
- python-dotenv 1.2.4
- certifi 2026.11.20
- Ollama and the locally installed `llama3.2:3b` model by default
- Python standard-library HTTP and JSON modules for provider requests and reports

Pinned Python dependencies are listed in `requirements.txt`. API keys are not stored in source code or Streamlit session state.

## Architecture

- `app.py` configures Streamlit, loads the shared stylesheet, and defines Home and page navigation.
- `pages/1_Automatic_Search.py` presents product and restaurant search, listing selection, review collection, analysis, and report controls.
- `pages/1_Manual_Review_Analysis.py` accepts pasted reviews and presents local AI analysis and a JSON report.
- `config/settings.py` loads supported environment variables and project defaults.
- `modules/serpapi_client.py` handles SerpApi requests and provider errors.
- `modules/product_search.py` and `modules/restaurant_search.py` normalize search results while retaining provider identifiers.
- `modules/review_collector.py` collects product/Maps reviews and removes duplicate text.
- `modules/ollama_client.py` calls the local Ollama API.
- `modules/review_analyzer.py` prepares prompts; `modules/response_validator.py` validates model output.
- `modules/report_generator.py` builds and renders analysis dashboards and JSON downloads.
- `assets/style.css` contains shared theme styles and the narrow-screen layout rules.
- `prompts/` contains the product, restaurant, and manual analysis templates.
- `tests/` contains the standard-library `unittest` and Streamlit `AppTest` suite. Provider requests are mocked in automated tests.

## Project structure

```text
SmartReview.AI/
├── app.py
├── README.md
├── requirements.txt
├── .env.example
├── .env                         # local configuration; ignored by Git
├── .gitignore
├── assets/
│   └── style.css
├── config/
│   ├── __init__.py
│   └── settings.py
├── data/
│   └── collected_reviews/       # reserved for local data
├── modules/
│   ├── __init__.py
│   ├── ollama_client.py
│   ├── product_search.py
│   ├── report_generator.py
│   ├── response_validator.py
│   ├── restaurant_search.py
│   ├── review_analyzer.py
│   ├── review_collector.py
│   └── serpapi_client.py
├── pages/
│   ├── 1_Automatic_Search.py
│   └── 1_Manual_Review_Analysis.py
├── prompts/
│   ├── manual_prompt.txt
│   ├── product_prompt.txt
│   └── restaurant_prompt.txt
├── reports/                     # generated reports are kept out of Git
├── tests/
│   ├── test_home_and_search.py
│   ├── test_manual_review.py
│   ├── test_ollama_client.py
│   ├── test_product_search.py
│   ├── test_report_generator.py
│   ├── test_restaurant_search.py
│   └── test_review_collection.py
└── .venv/                        # existing virtual environment; ignored by Git
```

## Windows installation and setup

Install Python 3.13 for Windows if it is not already available. From PowerShell, change to the project folder:

```powershell
Set-Location D:\SmartReview.AI
```

The existing `.venv` is preserved. If creating a new environment on another machine, use:

```powershell
py -3.13 -m venv .venv
```

Install the project dependencies into the project environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Activation is optional. To activate in PowerShell instead:

```powershell
.\.venv\Scripts\Activate.ps1
```

## Environment configuration and SerpApi

`config/settings.py` reads these supported variables from the process environment or the project-root `.env` file:

| Variable | Default | Purpose |
|---|---|---|
| `SERPAPI_API_KEY` | unset | Required for product/restaurant search and review collection. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama API address. |
| `OLLAMA_MODEL` | `llama3.2:3b` | Model used for review analysis. |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | Ollama request timeout in seconds. |
| `PRODUCT_SEARCH_TIMEOUT_SECONDS` | `15` | SerpApi request timeout in seconds. |

If `.env` does not already exist, create it from the safe example and edit it locally:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Example values (replace the SerpApi placeholder with your own key in the local `.env` only):

```text
SERPAPI_API_KEY=your_serpapi_api_key_here
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
OLLAMA_TIMEOUT_SECONDS=120
PRODUCT_SEARCH_TIMEOUT_SECONDS=15
```

Never commit `.env`, paste a real key into source control, or share it in support messages. `.gitignore` already excludes `.env`. Product search uses SerpApi Google Shopping; restaurant search uses Google Maps. Provider quotas and pricing depend on the SerpApi account.

## Ollama installation

1. Install Ollama for Windows from [ollama.com/download/windows](https://ollama.com/download/windows).
2. Start the Ollama application; it normally runs the local API at `http://localhost:11434`.
3. In PowerShell, download the configured default model:

```powershell
ollama pull llama3.2:3b
ollama list
```

The application does not download models automatically. If you set a different `OLLAMA_MODEL` in `.env`, pull that model instead. To check the local API from the project directory:

```powershell
.\.venv\Scripts\python.exe -c "from modules.ollama_client import verify_connection, is_model_available; print('Ollama connected:', verify_connection()); print('Configured model available:', is_model_available())"
```

## Start the application

From `D:\SmartReview.AI`:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit (normally `http://localhost:8501`). Use **Automatic Search** to search and select a product or restaurant, choose 5 or 10 reviews, and collect/analyze what the provider returns. Use **Manual Reviews** to paste one review per line and analyze it without SerpApi. JSON downloads are available from the workflow report controls.

## Automated tests and code checks

Run the complete `unittest` suite without making live SerpApi or Ollama requests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Compile the application and test modules:

```powershell
.\.venv\Scripts\python.exe -m compileall -q app.py config modules pages tests
```

Automated provider and AI tests use mocks. A passing test run does not verify external API credentials, account quota, live provider data, or a running Ollama service.

## Troubleshooting

- **Search says SerpApi is not configured:** check that `SERPAPI_API_KEY` is set in the project-root `.env` and restart Streamlit. Do not include quotes or share the value.
- **SerpApi rejects the key:** confirm it is valid in your SerpApi account. Authentication errors do not display the key.
- **Rate limit or quota reached:** check your account usage and wait or adjust your plan; the app does not automatically retry requests.
- **Search times out or cannot connect:** check the network and provider availability. Adjust `PRODUCT_SEARCH_TIMEOUT_SECONDS` only if needed.
- **No listings or reviews:** try a more specific query or another listing. Providers may return no results or fewer reviews than requested; the app reports the actual count.
- **Ollama connection refused or times out:** start the Ollama application and confirm `OLLAMA_BASE_URL`; adjust `OLLAMA_TIMEOUT_SECONDS` for slower local hardware if needed.
- **Ollama model unavailable:** run `ollama list` and `ollama pull llama3.2:3b` (or pull the configured model).
- **AI response is invalid:** the app validates the required JSON fields and will not present an invalid analysis as successful. Retry after confirming the configured model is available.
- **JSON download cannot be prepared:** retry the download; report generation and Streamlit download-control errors are shown in the page. A browser or operating-system download restriction must be checked in that browser.
- **Port 8501 is already in use:** start Streamlit on another port, for example `.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502`.
#   S m a r t R e v i e w . A I  
 #   S m a r t R e v i e w . A I  
 