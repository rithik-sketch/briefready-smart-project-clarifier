from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from main import app
from services.air_quality import (
    CityNotFoundError,
    parse_open_meteo_response,
)


def _sample_open_meteo_payload(base_pm25: float = 18.0, base_aqi: int = 64) -> dict:
    times = [f"2026-11-29T{h:02d}:00" for h in range(24)] + [
        f"2026-11-30T{h:02d}:00" for h in range(6)
    ]
    pm25_series = []
    aqi_series = []
    for i in range(len(times)):
        # Make hours 05:00-07:00 clearly the cleanest window
        if 5 <= i <= 7:
            pm25_series.append(6.0)
            aqi_series.append(25)
        else:
            pm25_series.append(round(base_pm25 + (i % 5) * 2.5, 1))
            aqi_series.append(base_aqi + (i % 5) * 6)

    return {
        "latitude": 9.9252,
        "longitude": 78.1198,
        "timezone": "Asia/Kolkata",
        "current": {
            "time": "2026-11-29T00:00",
            "us_aqi": base_aqi,
            "european_aqi": 48,
            "pm2_5": base_pm25,
            "pm10": 34.2,
            "nitrogen_dioxide": 14.5,
            "ozone": 62.0,
            "carbon_monoxide": 310.0,
        },
        "hourly": {
            "time": times,
            "pm2_5": pm25_series,
            "pm10": [32.0] * len(times),
            "us_aqi": aqi_series,
            "nitrogen_dioxide": [15.0] * len(times),
            "ozone": [55.0] * len(times),
            "carbon_monoxide": [300.0] * len(times),
        },
    }


def _sample_city_response(city: str = "Madurai", aqi: int = 64, pm25: float = 18.0):
    return parse_open_meteo_response(
        _sample_open_meteo_payload(base_pm25=pm25, base_aqi=aqi),
        {
            "name": city,
            "admin1": "Tamil Nadu" if city == "Madurai" else "National Capital Territory",
            "country": "India",
            "latitude": 9.9252,
            "longitude": 78.1198,
        },
    )


@pytest.fixture
def client():
    return TestClient(app)


def test_health_endpoint_without_gemini_key(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is False
    assert body["mode"] == "fallback"


def test_health_endpoint_with_gemini_key(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-123")
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is True
    assert body["mode"] == "gemini"


def test_parse_open_meteo_response_and_safe_window():
    parsed = parse_open_meteo_response(
        _sample_open_meteo_payload(base_pm25=22.5, base_aqi=74),
        {"name": "Madurai", "admin1": "Tamil Nadu", "country": "India"},
    )
    assert parsed.city == "Madurai"
    assert parsed.current.us_aqi == 74
    assert parsed.current.category == "Moderate"
    assert parsed.current.pm2_5 == 22.5
    assert parsed.current.pm10 == 34.2
    assert parsed.current.no2 == 14.5
    assert parsed.current.o3 == 62.0
    assert parsed.current.co == 310.0
    assert parsed.current.dominant_pollutant == "PM2.5"
    assert len(parsed.hourly) == 24

    # Hours 05:00 to 07:00 were seeded with PM2.5=6.0 and AQI=25
    assert parsed.safe_window.start_label == "05:00"
    assert parsed.safe_window.end_label == "07:00"
    assert parsed.safe_window.avg_pm2_5 == 6.0
    assert parsed.safe_window.avg_aqi == 25
    clean_hours = [pt.label for pt in parsed.hourly if pt.is_clean_window]
    assert clean_hours == ["05:00", "06:00", "07:00"]


def test_air_quality_endpoint_success_and_404(client, monkeypatch):
    async def mock_fetch_city(city: str, client=None):
        if city.lower() == "unknownville":
            raise CityNotFoundError("No matching city found.")
        return _sample_city_response(city=city)

    monkeypatch.setattr("main.fetch_air_quality_by_city", mock_fetch_city)

    ok_res = client.get("/api/air-quality?city=Madurai")
    assert ok_res.status_code == 200
    assert ok_res.json()["city"] == "Madurai"

    not_found_res = client.get("/api/air-quality?city=Unknownville")
    assert not_found_res.status_code == 404


def test_compare_cities_endpoint(client, monkeypatch):
    async def mock_fetch_city(city: str, client=None):
        if city.lower() == "madurai":
            return _sample_city_response(city="Madurai", aqi=62, pm25=17.0)
        return _sample_city_response(city="Delhi", aqi=185, pm25=96.0)

    monkeypatch.setattr("services.air_quality.fetch_air_quality_by_city", mock_fetch_city)

    res = client.get("/api/compare?city_a=Madurai&city_b=Delhi")
    assert res.status_code == 200
    data = res.json()
    assert data["city_a"]["city"] == "Madurai"
    assert data["city_b"]["city"] == "Delhi"
    assert data["cleaner_city"] == "Madurai"
    assert data["aqi_difference"] == -123
    assert "Madurai" in data["comparison_summary"]
    assert "N95" in data["commuter_recommendation"]


def test_advisor_demo_fallback_when_api_key_missing(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sample = _sample_city_response(city="Madurai", aqi=132, pm25=48.0)

    res = client.post(
        "/api/advisor",
        json={
            "city": "Madurai",
            "profile": "Asthma/Respiratory",
            "activity": "Outdoor Running",
            "air_quality": sample.model_dump(),
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "fallback"
    assert body["model"] == "rule-based-fallback"
    assert "Demo Fallback Mode" in body["banner_message"]
    assert body["risk_level"] == "High Risk"
    assert len(body["recommendations"]) >= 3
    assert "05:00" in body["best_time_window"]


def test_advisor_mocked_gemini_response(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    sample = _sample_city_response(city="Madurai", aqi=68, pm25=19.5)

    gemini_payload = {
        "headline": "Madurai shows Moderate air (AQI 68); schedule runs early.",
        "risk_level": "Moderate Risk",
        "recommendations": [
            "Run between 05:00 and 07:00 when PM2.5 dips to 6.0 µg/m³.",
            "Avoid main arterial junctions to lower NO2 exposure.",
            "Hydrate well and monitor breathing comfort.",
        ],
        "best_time_window": "05:00–07:00 (avg PM2.5 6.0 µg/m³)",
        "mask_and_ventilation_tip": "No mask required for light errands; ventilate rooms at dawn.",
        "summary_markdown": "**Madurai Moderate AQI 68** — target 05:00–07:00 for outdoor exercise.",
    }

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(gemini_payload)
    )
    monkeypatch.setattr("services.ai_advisor.get_genai_client", lambda key: mock_client)

    res = client.post(
        "/api/advisor",
        json={
            "city": "Madurai",
            "profile": "Outdoor Athlete",
            "activity": "Outdoor Running",
            "air_quality": sample.model_dump(),
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "gemini"
    assert body["model"] == "gemini-2.5-flash"
    assert body["banner_message"] is None
    assert body["headline"] == gemini_payload["headline"]
    assert body["recommendations"] == gemini_payload["recommendations"]

    mock_client.models.generate_content.assert_called_once()
    call_kwargs = mock_client.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-2.5-flash"
    assert "Madurai" in call_kwargs["contents"]


def test_chat_endpoint_fallback_and_mocked_gemini(client, monkeypatch):
    sample = _sample_city_response(city="Madurai", aqi=72, pm25=21.0)

    # 1. Fallback mode without key
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    fb_res = client.post(
        "/api/chat",
        json={
            "city": "Madurai",
            "question": "When is the safest time to run today?",
            "profile": "Outdoor Athlete",
            "activity": "Outdoor Running",
            "history": [],
            "air_quality": sample.model_dump(),
        },
    )
    assert fb_res.status_code == 200
    fb_body = fb_res.json()
    assert fb_body["mode"] == "fallback"
    assert "05:00–07:00" in fb_body["answer"]
    assert fb_body["context_snapshot"]["us_aqi"] == 72

    # 2. Mocked Gemini mode with key
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        text="In Madurai (AQI 72, PM2.5 21.0 µg/m³), the cleanest run window is 05:00–07:00."
    )
    monkeypatch.setattr("services.ai_advisor.get_genai_client", lambda key: mock_client)

    ai_res = client.post(
        "/api/chat",
        json={
            "city": "Madurai",
            "question": "Should I run now?",
            "profile": "Outdoor Athlete",
            "activity": "Outdoor Running",
            "history": [{"role": "user", "text": "Hi"}],
            "air_quality": sample.model_dump(),
        },
    )
    assert ai_res.status_code == 200
    ai_body = ai_res.json()
    assert ai_body["mode"] == "gemini"
    assert ai_body["model"] == "gemini-2.5-flash"
    assert "05:00–07:00" in ai_body["answer"]
    prompt_sent = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert '"pm2_5_ugm3": 21.0' in prompt_sent
