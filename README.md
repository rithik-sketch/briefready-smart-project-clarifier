# BriefReady - Smart Project Clarifier

BriefReady is a Flask application that turns unclear client project requests into structured requirement analyses, evidence-backed briefs, clarification questions, deliverables and project history.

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

```powershell
python app.py
```

Open `http://127.0.0.1:5000`.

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
