from __future__ import annotations

import asyncio
from typing import Any, Optional
import httpx

from models import (
    CityAirQualityResponse,
    CompareResponse,
    HourlyForecastPoint,
    PollutantMetrics,
    SafeWindow,
)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
REVERSE_GEOCODE_URL = "https://nominatim.openstreetmap.org/reverse"

HTTP_TIMEOUT = httpx.Timeout(12.0, connect=6.0)


class CityNotFoundError(Exception):
    """Raised when geocoding yields no matching city."""


class UpstreamServiceError(Exception):
    """Raised when an upstream weather/air-quality API fails."""


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def estimate_us_aqi_from_pm25(pm25: float) -> int:
    """Estimate US EPA AQI from PM2.5 (µg/m³) when upstream us_aqi is unavailable."""
    breakpoints = [
        (0.0, 9.0, 0, 50),
        (9.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 125.4, 151, 200),
        (125.5, 225.4, 201, 300),
        (225.5, 500.4, 301, 500),
    ]
    c = max(0.0, min(pm25, 500.4))
    for c_low, c_high, i_low, i_high in breakpoints:
        if c <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (c - c_low) + i_low)
    return 500


def classify_us_aqi(us_aqi: int) -> dict[str, str]:
    """Return high-contrast WCAG-friendly category metadata for US AQI."""
    if us_aqi <= 50:
        return {
            "category": "Good",
            "severity_level": "good",
            "color_hex": "#15803d",
            "health_implication": "Air quality is satisfactory with minimal health risk.",
        }
    if us_aqi <= 100:
        return {
            "category": "Moderate",
            "severity_level": "moderate",
            "color_hex": "#a16207",
            "health_implication": "Acceptable air quality; unusually sensitive individuals should monitor symptoms.",
        }
    if us_aqi <= 150:
        return {
            "category": "Unhealthy for Sensitive Groups",
            "severity_level": "sensitive",
            "color_hex": "#c2410c",
            "health_implication": "Sensitive groups (children, elderly, respiratory conditions) may experience effects.",
        }
    if us_aqi <= 200:
        return {
            "category": "Unhealthy",
            "severity_level": "unhealthy",
            "color_hex": "#b91c1c",
            "health_implication": "Everyone may begin to experience health effects; reduce prolonged outdoor exertion.",
        }
    if us_aqi <= 300:
        return {
            "category": "Very Unhealthy",
            "severity_level": "very_unhealthy",
            "color_hex": "#7e22ce",
            "health_implication": "Health alert: everyone is more likely to experience serious health effects.",
        }
    return {
        "category": "Hazardous",
        "severity_level": "hazardous",
        "color_hex": "#7f1d1d",
        "health_implication": "Emergency conditions: avoid outdoor physical activity and keep indoor air filtered.",
    }


def determine_dominant_pollutant(
    pm2_5: float, pm10: float, no2: float, o3: float, co: float
) -> str:
    """Identify the dominant pollutant relative to WHO 24h/short-term guideline benchmarks."""
    ratios = {
        "PM2.5": pm2_5 / 15.0,
        "PM10": pm10 / 45.0,
        "NO2": no2 / 25.0,
        "O3": o3 / 100.0,
        "CO": co / 4000.0,
    }
    return max(ratios, key=ratios.get)


def _format_hour_label(iso_time: str) -> str:
    if "T" in iso_time:
        return iso_time.split("T", 1)[1][:5]
    return iso_time[-5:]


def compute_safe_window(hourly_points: list[HourlyForecastPoint]) -> SafeWindow:
    """Identify the cleanest contiguous 3-hour window across the 24-hour forecast."""
    if not hourly_points:
        return SafeWindow(
            start_time="",
            end_time="",
            start_label="--:--",
            end_label="--:--",
            avg_pm2_5=0.0,
            avg_aqi=0,
            summary="Hourly forecast unavailable.",
        )

    window_size = min(3, len(hourly_points))
    best_idx = 0
    best_score = (float("inf"), float("inf"))

    for i in range(len(hourly_points) - window_size + 1):
        chunk = hourly_points[i : i + window_size]
        avg_pm25 = sum(p.pm2_5 for p in chunk) / window_size
        avg_aqi = sum(p.us_aqi for p in chunk) / window_size
        score = (round(avg_pm25, 2), round(avg_aqi, 2))
        if score < best_score:
            best_score = score
            best_idx = i

    for idx, point in enumerate(hourly_points):
        point.is_clean_window = best_idx <= idx < best_idx + window_size

    chosen = hourly_points[best_idx : best_idx + window_size]
    avg_pm25 = round(sum(p.pm2_5 for p in chosen) / len(chosen), 1)
    avg_aqi = round(sum(p.us_aqi for p in chosen) / len(chosen))
    start_pt = chosen[0]
    end_pt = chosen[-1]

    return SafeWindow(
        start_time=start_pt.time,
        end_time=end_pt.time,
        start_label=start_pt.label,
        end_label=end_pt.label,
        avg_pm2_5=avg_pm25,
        avg_aqi=avg_aqi,
        summary=(
            f"Cleanest outdoor window is {start_pt.label}–{end_pt.label} "
            f"(avg PM2.5 {avg_pm25} µg/m³, AQI {avg_aqi})."
        ),
    )


def parse_open_meteo_response(
    payload: dict[str, Any],
    location_meta: dict[str, Any],
) -> CityAirQualityResponse:
    """Parse raw Open-Meteo Air Quality JSON into structured dashboard and forecast models."""
    current_raw = payload.get("current") or {}
    hourly_raw = payload.get("hourly") or {}

    pm2_5 = round(_safe_float(current_raw.get("pm2_5")), 1)
    pm10 = round(_safe_float(current_raw.get("pm10")), 1)
    no2 = round(_safe_float(current_raw.get("nitrogen_dioxide")), 1)
    o3 = round(_safe_float(current_raw.get("ozone")), 1)
    co = round(_safe_float(current_raw.get("carbon_monoxide")), 1)

    raw_us_aqi = current_raw.get("us_aqi")
    us_aqi = (
        _safe_int(raw_us_aqi)
        if raw_us_aqi is not None
        else estimate_us_aqi_from_pm25(pm2_5)
    )
    eu_aqi_raw = current_raw.get("european_aqi")
    european_aqi = _safe_int(eu_aqi_raw) if eu_aqi_raw is not None else None

    aqi_meta = classify_us_aqi(us_aqi)
    dominant = determine_dominant_pollutant(pm2_5, pm10, no2, o3, co)

    current_metrics = PollutantMetrics(
        us_aqi=us_aqi,
        european_aqi=european_aqi,
        pm2_5=pm2_5,
        pm10=pm10,
        no2=no2,
        o3=o3,
        co=co,
        category=aqi_meta["category"],
        severity_level=aqi_meta["severity_level"],
        color_hex=aqi_meta["color_hex"],
        health_implication=aqi_meta["health_implication"],
        dominant_pollutant=dominant,
    )

    times = hourly_raw.get("time") or []
    h_pm25 = hourly_raw.get("pm2_5") or []
    h_pm10 = hourly_raw.get("pm10") or []
    h_aqi = hourly_raw.get("us_aqi") or []
    h_no2 = hourly_raw.get("nitrogen_dioxide") or []
    h_o3 = hourly_raw.get("ozone") or []
    h_co = hourly_raw.get("carbon_monoxide") or []

    observed_at = str(current_raw.get("time") or (times[0] if times else ""))
    start_idx = 0
    if observed_at and times:
        hour_prefix = observed_at[:13]
        for idx, t in enumerate(times):
            if str(t).startswith(hour_prefix):
                start_idx = idx
                break

    end_idx = min(len(times), start_idx + 24)
    hourly_points: list[HourlyForecastPoint] = []
    for i in range(start_idx, end_idx):
        p25 = round(_safe_float(h_pm25[i] if i < len(h_pm25) else None), 1)
        p10 = round(_safe_float(h_pm10[i] if i < len(h_pm10) else None), 1)
        raw_h_aqi = h_aqi[i] if i < len(h_aqi) else None
        aqi_val = (
            _safe_int(raw_h_aqi)
            if raw_h_aqi is not None
            else estimate_us_aqi_from_pm25(p25)
        )
        point_time = str(times[i])
        hourly_points.append(
            HourlyForecastPoint(
                time=point_time,
                label=_format_hour_label(point_time),
                pm2_5=p25,
                pm10=p10,
                us_aqi=aqi_val,
                no2=round(_safe_float(h_no2[i] if i < len(h_no2) else None), 1),
                o3=round(_safe_float(h_o3[i] if i < len(h_o3) else None), 1),
                co=round(_safe_float(h_co[i] if i < len(h_co) else None), 1),
            )
        )

    safe_window = compute_safe_window(hourly_points)

    return CityAirQualityResponse(
        city=str(location_meta.get("name") or "Unknown City"),
        region=location_meta.get("admin1"),
        country=location_meta.get("country"),
        latitude=round(_safe_float(payload.get("latitude"), _safe_float(location_meta.get("latitude"))), 4),
        longitude=round(_safe_float(payload.get("longitude"), _safe_float(location_meta.get("longitude"))), 4),
        timezone=str(payload.get("timezone") or "GMT"),
        observed_at=observed_at,
        current=current_metrics,
        hourly=hourly_points,
        safe_window=safe_window,
    )


async def geocode_city(
    city_name: str, client: Optional[httpx.AsyncClient] = None
) -> dict[str, Any]:
    """Resolve a global or Indian city name to coordinates via Open-Meteo Geocoding API."""
    cleaned = city_name.strip()
    if not cleaned:
        raise CityNotFoundError("City name cannot be empty.")

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)

    try:
        resp = await client.get(
            GEOCODING_URL,
            params={"name": cleaned, "count": 5, "language": "en", "format": "json"},
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPError as exc:
        raise UpstreamServiceError(f"Failed to geocode '{cleaned}': {exc}") from exc
    finally:
        if owns_client:
            await client.aclose()

    results = data.get("results") or []
    if not results:
        raise CityNotFoundError(f"No matching city found for '{cleaned}'.")

    # Prefer exact case-insensitive match when available
    lower_query = cleaned.lower()
    for candidate in results:
        if str(candidate.get("name", "")).strip().lower() == lower_query:
            return candidate
    return results[0]


async def reverse_geocode_coords(
    lat: float, lon: float, client: Optional[httpx.AsyncClient] = None
) -> dict[str, Any]:
    """Best-effort reverse geocoding for browser geolocation coordinates."""
    fallback = {
        "name": f"My Location ({lat:.2f}, {lon:.2f})",
        "admin1": None,
        "country": None,
        "latitude": lat,
        "longitude": lon,
    }
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0))

    try:
        resp = await client.get(
            REVERSE_GEOCODE_URL,
            params={"format": "jsonv2", "lat": lat, "lon": lon},
            headers={"User-Agent": "UrbanAirQualityAssistant/1.0"},
        )
        if resp.status_code != 200:
            return fallback
        data = resp.json()
        addr = data.get("address") or {}
        name = (
            addr.get("city")
            or addr.get("town")
            or addr.get("village")
            or addr.get("suburb")
            or addr.get("state_district")
            or fallback["name"]
        )
        return {
            "name": name,
            "admin1": addr.get("state"),
            "country": addr.get("country"),
            "latitude": lat,
            "longitude": lon,
        }
    except httpx.HTTPError:
        return fallback
    finally:
        if owns_client:
            await client.aclose()


async def fetch_air_quality_by_coords(
    lat: float,
    lon: float,
    location_meta: Optional[dict[str, Any]] = None,
    client: Optional[httpx.AsyncClient] = None,
) -> CityAirQualityResponse:
    """Fetch live and 24-hour forecast air quality data from Open-Meteo."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)

    try:
        if location_meta is None:
            location_meta = await reverse_geocode_coords(lat, lon, client=client)

        resp = await client.get(
            AIR_QUALITY_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "us_aqi,european_aqi,pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,ozone",
                "hourly": "pm2_5,pm10,us_aqi,nitrogen_dioxide,ozone,carbon_monoxide",
                "timezone": "auto",
                "forecast_days": 2,
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        return parse_open_meteo_response(payload, location_meta)
    except httpx.HTTPError as exc:
        raise UpstreamServiceError(f"Open-Meteo Air Quality request failed: {exc}") from exc
    finally:
        if owns_client:
            await client.aclose()


async def fetch_air_quality_by_city(
    city: str, client: Optional[httpx.AsyncClient] = None
) -> CityAirQualityResponse:
    """Geocode a city name and fetch its live Open-Meteo air quality data."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)

    try:
        location_meta = await geocode_city(city, client=client)
        return await fetch_air_quality_by_coords(
            lat=float(location_meta["latitude"]),
            lon=float(location_meta["longitude"]),
            location_meta=location_meta,
            client=client,
        )
    finally:
        if owns_client:
            await client.aclose()


async def compare_cities(
    city_a_name: str,
    city_b_name: str,
    client: Optional[httpx.AsyncClient] = None,
) -> CompareResponse:
    """Fetch and compare live air quality for two cities side-by-side."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)

    try:
        city_a, city_b = await asyncio.gather(
            fetch_air_quality_by_city(city_a_name, client=client),
            fetch_air_quality_by_city(city_b_name, client=client),
        )
    finally:
        if owns_client:
            await client.aclose()

    diff = city_a.current.us_aqi - city_b.current.us_aqi
    abs_diff = abs(diff)

    if diff == 0:
        cleaner_city = "Tie"
        summary = (
            f"{city_a.city} and {city_b.city} currently share the same US AQI "
            f"({city_a.current.us_aqi}, {city_a.current.category})."
        )
        commuter_rec = (
            "Air exposure is similar in both cities today; schedule outdoor travel "
            "around each city's cleanest 3-hour window."
        )
    elif diff < 0:
        cleaner_city = city_a.city
        pm_delta = round(city_b.current.pm2_5 - city_a.current.pm2_5, 1)
        summary = (
            f"{city_a.city} has cleaner air than {city_b.city} by {abs_diff} AQI points "
            f"({city_a.current.us_aqi} vs {city_b.current.us_aqi}; PM2.5 difference {pm_delta:+.1f} µg/m³)."
        )
        commuter_rec = (
            f"Travelers moving from {city_a.city} to {city_b.city} will encounter heavier pollution "
            f"({city_b.current.category}); consider an N95/FFP2 mask during peak traffic in {city_b.city}."
        )
    else:
        cleaner_city = city_b.city
        pm_delta = round(city_a.current.pm2_5 - city_b.current.pm2_5, 1)
        summary = (
            f"{city_b.city} has cleaner air than {city_a.city} by {abs_diff} AQI points "
            f"({city_b.current.us_aqi} vs {city_a.current.us_aqi}; PM2.5 difference {pm_delta:+.1f} µg/m³)."
        )
        commuter_rec = (
            f"Travelers moving from {city_a.city} to {city_b.city} will enjoy noticeably cleaner air "
            f"({city_b.current.category}); prioritize outdoor errands in {city_b.city} or during "
            f"{city_a.city}'s safe window ({city_a.safe_window.start_label}–{city_a.safe_window.end_label})."
        )

    return CompareResponse(
        city_a=city_a,
        city_b=city_b,
        aqi_difference=diff,
        cleaner_city=cleaner_city,
        comparison_summary=summary,
        commuter_recommendation=commuter_rec,
    )
