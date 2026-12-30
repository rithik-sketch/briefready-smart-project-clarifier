# BriefReady - Smart Project Clarifier

BriefReady turns unclear client project requests into structured requirement analyses, evidence-backed briefs, clarification questions, deliverables and project history. It is implemented as a Flask application with a static web interface and is ready for Vercel deployment.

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

Run the Flask application and API locally:

```powershell
python app.py
```

The Flask app runs at `http://127.0.0.1:5000`.

## Deploy on Vercel

The original Flask application and static web interface are the Vercel deployment target.

1. Push this repository to GitHub.
2. Import the repository in Vercel.
3. Keep the framework preset and build settings at their defaults.
4. Add `GEMINI_API_KEY` in Vercel Project Settings under Environment Variables.
5. Optionally add `GEMINI_MODEL`.
6. Deploy the project.

The included `api/index.py` exposes the Flask WSGI application and `vercel.json` routes requests to it. The SQLite database is stored in `/tmp` on Vercel, so project history is temporary unless you replace SQLite with a Vercel-compatible database such as Vercel Postgres or Neon.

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
