# BriefReady - Smart Project Clarifier

BriefReady turns unclear client project requests into structured requirement analyses, evidence-backed briefs, clarification questions, deliverables and project history. It includes a Streamlit interface for Streamlit Community Cloud and the original Flask API.

## Features

- Requirement analysis in Demo or Gemini AI mode
- Confirmed, unclear and missing requirement classification
- Evidence checker for supporting client text
- Editable project brief
- PDF download
- Clarification questions
- Deliverables checklist
- SQLite project history
- Search and status filtering

## Requirements

- Python 3.10 or newer
- Streamlit
- Flask
- python-dotenv
- google-genai
- pytest

## Setup

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Set `GEMINI_API_KEY` in `.env` to use live Gemini analysis. If the key is omitted or the live service is unavailable, BriefReady uses Demo Mode.

## Run

Run the Streamlit interface locally:

```powershell
streamlit run streamlit_app.py
```

Or run the original Flask application and API:

```powershell
python app.py
```

Streamlit opens its local URL (normally `http://localhost:8501`). Flask runs at `http://127.0.0.1:5000`.

## Deploy on Streamlit Community Cloud

1. Push this repository to GitHub.
2. In Streamlit Community Cloud, create an app from this repository.
3. Select the `main` branch and `streamlit_app.py` as the main file.
4. Add `GEMINI_API_KEY` in the app's Secrets settings to enable live Gemini analysis. `GEMINI_MODEL` is optional.

Without a key, the app uses Demo Mode. SQLite storage on Streamlit Community Cloud is local to the running app and may not persist across restarts.

## Test

```powershell
python -m pytest -q
```

## Configuration

Environment variables:

- `GEMINI_API_KEY`: Google Gemini API key
- `GEMINI_MODEL`: Optional Gemini model name
- `PORT`: Optional Flask port, default `5000`

The `.env` file and local SQLite database are intentionally excluded from Git.
