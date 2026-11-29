# Urban Air Quality Assistant

A full-stack **Urban Air Quality Assistant** built with **FastAPI**, **Open-Meteo Air Quality & Geocoding APIs**, **Google Gemini 2.5 Flash (`google-genai`)**, and an accessible **HTML / Tailwind CSS / JavaScript** frontend, containerized for **Google Cloud Run** on port `8080`.

---

## Core Features

1. **Live City Air Quality Dashboard**
   - Defaults to **Madurai** on initial load, with one-click presets for **Delhi**, **Bengaluru**, **Chennai**, and **Mumbai**.
   - Search any global or Indian city or use **Browser Geolocation** (`Use My Location`) to inspect live **US AQI**, **European AQI**, **PM2.5**, **PM10**, **NO2**, **O3**, and **CO** readings.
2. **City-to-City AQI Comparison Mode**
   - Toggle **Compare Two Cities** to evaluate two cities side-by-side with AQI delta, cleaner-air winner, pollutant breakdown, and commuter/traveler guidance.
3. **Gemini AI Health & Commute Advisor (`gemini-2.5-flash`)**
   - Generates structured health advice tailored to user profile (**General Public**, **Children/Elderly**, **Asthma/Respiratory**, **Outdoor Athlete**) and planned activity (**Commuting**, **Outdoor Running**, **Indoor Ventilation**).
   - **Graceful Demo Fallback Mode**: If `GEMINI_API_KEY` is absent or unavailable, displays a clear banner and returns deterministic rule-based health advice without errors.
4. **Interactive AI Air-Quality Q&A Chat**
   - Automatically injects the selected city's live pollutant metrics and 24-hour safe window into every Q&A turn.
5. **24-Hour Safe-Window Forecast**
   - Interactive, keyboard-accessible SVG forecast chart highlighting the cleanest contiguous 3-hour window for outdoor exercise.

---

## Architecture Diagram

```mermaid
flowchart LR
    U["User Browser<br/>(HTML + Tailwind + JS)"] -->|"GET / & /api/*"| F["FastAPI Backend<br/>(main.py, Port 8080)"]
    F -->|"Geocode & Telemetry"| OM["Open-Meteo APIs<br/>(Geocoding + Air Quality)"]
    F -->|"Reverse Geocode (GPS)"| NOM["OpenStreetMap Nominatim"]
    F -->|"GEMINI_API_KEY present"| GEM["Google Gemini 2.5 Flash<br/>(google-genai SDK)"]
    F -->|"GEMINI_API_KEY missing"| FB["Rule-Based Demo<br/>Fallback Advisor"]
```

---

## Project Structure

```text
.
├── main.py                  # FastAPI app, API routes, static file serving
├── models.py                # Pydantic schemas for telemetry, comparison, advisor, chat
├── services/
│   ├── __init__.py
│   ├── air_quality.py       # Open-Meteo fetching, parsing, 24h safe-window & comparison
│   └── ai_advisor.py        # google-genai Gemini 2.5 Flash & Demo Fallback logic
├── static/
│   ├── index.html           # Accessible semantic UI (WCAG contrast, ARIA, keyboard nav)
│   ├── app.js               # State management, SVG chart, comparison, advisor & chat
│   └── styles.css           # Focus rings & high-contrast AQI badge classes
├── tests/
│   ├── __init__.py
│   └── test_app.py          # Pytest unit tests
├── Dockerfile               # Cloud Run container (port 8080)
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## Local Setup

### 1. Create a Virtual Environment & Install Dependencies

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment Variables (Optional for Demo Mode)

```bash
cp .env.example .env
```

Edit `.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_actual_gemini_api_key_here
```

> **Security Note:** `GEMINI_API_KEY` is loaded strictly via `os.environ.get("GEMINI_API_KEY")` (with `python-dotenv` loading local `.env` without overriding container environment variables). Never commit `.env`.

### 3. Run Automated Unit Tests

```bash
pytest -v
```

### 4. Start the Local Server on Port 8080

```bash
uvicorn main:app --host 0.0.0.0 --port 8080
```

Open `http://localhost:8080` in your browser.

---

## Google Cloud Run Deployment

1. **Build and push container image (using Cloud Build):**
   ```bash
   gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/urban-air-quality-assistant
   ```
2. **Deploy to Cloud Run on port 8080:**
   ```bash
   gcloud run deploy urban-air-quality-assistant \
     --image gcr.io/YOUR_PROJECT_ID/urban-air-quality-assistant \
     --platform managed \
     --region asia-south1 \
     --allow-unauthenticated \
     --port 8080 \
     --set-secrets GEMINI_API_KEY=gemini-api-key:latest
   ```
   *(Or omit `--set-secrets` to test in Demo Fallback Mode.)*

---

## Prompt Design Notes

- **Grounded Context Injection:** Both `/api/advisor` and `/api/chat` serialize a compact JSON snapshot (`us_aqi`, `european_aqi`, `pm2_5_ugm3`, `pm10_ugm3`, `no2_ugm3`, `o3_ugm3`, `co_ugm3`, `dominant_pollutant`, and `safe_window`) directly into the prompt so `gemini-2.5-flash` cites live measurements rather than generic disclaimers.
- **Structured JSON Output for Advisor:** `/api/advisor` uses `GenerateContentConfig(response_mime_type="application/json", temperature=0.3)` to return predictable fields (`headline`, `risk_level`, `recommendations`, `best_time_window`, `mask_and_ventilation_tip`) that map cleanly onto accessible UI cards.
- **Resilient Fallback:** If `GEMINI_API_KEY` is missing or an upstream Gemini call fails, `generate_health_advice` and `generate_chat_reply` transparently degrade to deterministic rule-based guidance anchored on US EPA AQI breakpoints, WHO PM2.5 thresholds (`15 µg/m³`), and the computed 3-hour safe window.
