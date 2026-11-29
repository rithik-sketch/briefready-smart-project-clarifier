from __future__ import annotations

from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from models import (
    AdvisorRequest,
    AdvisorResponse,
    AppStatusResponse,
    ChatRequest,
    ChatResponse,
    CityAirQualityResponse,
    CompareResponse,
)
from services.ai_advisor import (
    DEMO_BANNER_MISSING_KEY,
    GEMINI_MODEL,
    generate_chat_reply,
    generate_health_advice,
    get_gemini_api_key,
)
from services.air_quality import (
    CityNotFoundError,
    UpstreamServiceError,
    compare_cities,
    fetch_air_quality_by_city,
    fetch_air_quality_by_coords,
)

# Load .env locally if present; never override explicit process environment variables
load_dotenv(override=False)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Urban Air Quality Assistant",
    description=(
        "Full-stack real-time air quality dashboard, city-to-city comparator, "
        "24-hour safe-window planner, and Gemini 2.5 Flash health advisor."
    ),
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    """Serve the single-page semantic HTML frontend."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/health")
async def health_check() -> dict[str, object]:
    """Liveness and readiness probe endpoint for Cloud Run and local checks."""
    has_key = bool(get_gemini_api_key())
    return {
        "status": "ok",
        "service": "urban-air-quality-assistant",
        "gemini_configured": has_key,
        "mode": "gemini" if has_key else "fallback",
    }


@app.get("/api/status", response_model=AppStatusResponse)
async def app_status() -> AppStatusResponse:
    """Return AI configuration status so the UI can show Demo Fallback Mode when needed."""
    has_key = bool(get_gemini_api_key())
    return AppStatusResponse(
        status="ok",
        gemini_configured=has_key,
        mode="gemini" if has_key else "fallback",
        model=GEMINI_MODEL if has_key else "rule-based-fallback",
        banner_message=None if has_key else DEMO_BANNER_MISSING_KEY,
    )


@app.get("/api/air-quality", response_model=CityAirQualityResponse)
async def get_air_quality(
    city: Optional[str] = Query(default=None, description="City name (e.g. Madurai, Delhi)"),
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0, description="Latitude"),
    lon: Optional[float] = Query(default=None, ge=-180.0, le=180.0, description="Longitude"),
) -> CityAirQualityResponse:
    """Fetch live Open-Meteo pollutant readings and 24h safe window by city or coordinates."""
    try:
        if lat is not None and lon is not None:
            return await fetch_air_quality_by_coords(lat=lat, lon=lon)
        target_city = (city or "Madurai").strip()
        return await fetch_air_quality_by_city(target_city)
    except CityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UpstreamServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/compare", response_model=CompareResponse)
async def compare_two_cities(
    city_a: str = Query(..., min_length=1, description="Primary city name"),
    city_b: str = Query(..., min_length=1, description="Comparison city name"),
) -> CompareResponse:
    """Compare live air quality and health exposure between two cities side-by-side."""
    try:
        return await compare_cities(city_a.strip(), city_b.strip())
    except CityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UpstreamServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/advisor", response_model=AdvisorResponse)
async def get_ai_advisor(request: AdvisorRequest) -> AdvisorResponse:
    """Generate personalized health & commute guidance via Gemini 2.5 Flash or Demo Fallback."""
    try:
        aq = request.air_quality or await fetch_air_quality_by_city(request.city)
        compare_aq = (
            await fetch_air_quality_by_city(request.compare_city)
            if request.compare_city
            else None
        )
    except CityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UpstreamServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return await generate_health_advice(
        aq=aq,
        profile=request.profile,
        activity=request.activity,
        compare_aq=compare_aq,
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat_with_advisor(request: ChatRequest) -> ChatResponse:
    """Interactive Q&A chat automatically grounded in the selected city's live pollutant readings."""
    try:
        aq = request.air_quality or await fetch_air_quality_by_city(request.city)
    except CityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UpstreamServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return await generate_chat_reply(
        aq=aq,
        question=request.question,
        profile=request.profile,
        activity=request.activity,
        history=request.history,
    )
