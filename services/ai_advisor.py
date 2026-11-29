from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Optional

from google import genai
from google.genai import types

from models import (
    AdvisorResponse,
    ChatResponse,
    ChatTurn,
    CityAirQualityResponse,
)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash",
    "gemini-2.5-flash-lite",
]

DEMO_BANNER_MISSING_KEY = (
    "Demo Fallback Mode: GEMINI_API_KEY is not configured. Showing rule-based "
    "health and commute advice. Add GEMINI_API_KEY to .env to enable live Gemini 2.5 Flash AI insights."
)


def get_gemini_api_key() -> str:
    """Strictly load GEMINI_API_KEY from environment variables."""
    return os.environ.get("GEMINI_API_KEY", "").strip()


def get_genai_client(api_key: str) -> genai.Client:
    """Create a google-genai Client instance (isolated for clean unit testing)."""
    return genai.Client(api_key=api_key)


def _generate_with_model_fallback(
    client: genai.Client,
    contents: str,
    config: types.GenerateContentConfig,
) -> tuple[str, str]:
    """Call primary GEMINI_MODEL and fall back across newer Flash models on 404/503."""
    primary = os.environ.get("GEMINI_MODEL", GEMINI_MODEL).strip() or GEMINI_MODEL
    candidates = [primary] + [m for m in GEMINI_FALLBACK_MODELS if m != primary]
    last_exc: Optional[Exception] = None

    for model_name in candidates:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            return (response.text or ""), model_name
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            # Only retry next model on retired/not-found (404) or transient overload (503/429)
            if any(code in msg for code in ("404", "NOT_FOUND", "503", "UNAVAILABLE", "429")):
                continue
            raise

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No Gemini model candidates available.")


def _build_pollutant_context(aq: CityAirQualityResponse) -> dict[str, Any]:
    return {
        "city": aq.city,
        "region": aq.region,
        "country": aq.country,
        "observed_at": aq.observed_at,
        "us_aqi": aq.current.us_aqi,
        "european_aqi": aq.current.european_aqi,
        "category": aq.current.category,
        "dominant_pollutant": aq.current.dominant_pollutant,
        "pm2_5_ugm3": aq.current.pm2_5,
        "pm10_ugm3": aq.current.pm10,
        "no2_ugm3": aq.current.no2,
        "o3_ugm3": aq.current.o3,
        "co_ugm3": aq.current.co,
        "safe_window": {
            "start": aq.safe_window.start_label,
            "end": aq.safe_window.end_label,
            "avg_pm2_5": aq.safe_window.avg_pm2_5,
            "avg_aqi": aq.safe_window.avg_aqi,
        },
    }


def build_rule_based_advice(
    aq: CityAirQualityResponse,
    profile: str,
    activity: str,
    banner_message: str = DEMO_BANNER_MISSING_KEY,
) -> AdvisorResponse:
    """Deterministic fallback advisor when GEMINI_API_KEY is absent or unavailable."""
    aqi = aq.current.us_aqi
    pm25 = aq.current.pm2_5
    dom = aq.current.dominant_pollutant
    win = aq.safe_window

    sensitive_profile = profile in ("Children/Elderly", "Asthma/Respiratory")
    athlete_profile = profile == "Outdoor Athlete"

    if aqi <= 50:
        risk_level = "Low Risk"
        headline = f"{aq.city} air is clean (AQI {aqi}) — ideal for {activity.lower()}"
    elif aqi <= 100:
        risk_level = "Moderate Risk" if sensitive_profile else "Low-Moderate Risk"
        headline = f"{aq.city} has Moderate air (AQI {aqi}, {dom} leading)"
    elif aqi <= 150:
        risk_level = "High Risk" if sensitive_profile else "Elevated Risk"
        headline = f"Caution in {aq.city}: Unhealthy for Sensitive Groups (AQI {aqi})"
    elif aqi <= 200:
        risk_level = "High Risk"
        headline = f"Unhealthy air in {aq.city} (AQI {aqi}) — modify {activity.lower()}"
    else:
        risk_level = "Severe Risk"
        headline = f"Health Alert in {aq.city} (AQI {aqi}) — avoid outdoor exposure"

    recs: list[str] = []

    # Profile-specific guidance
    if profile == "Asthma/Respiratory":
        if aqi > 100:
            recs.append(
                "Keep quick-relief rescue inhaler accessible and avoid high-traffic intersections where NO2 and PM2.5 spike."
            )
        else:
            recs.append(
                f"Current PM2.5 is {pm25} µg/m³; monitor breathing comfort and pace exertion."
            )
    elif profile == "Children/Elderly":
        if aqi > 100:
            recs.append(
                "Limit outdoor playtime or walks to short durations; prioritize shaded, low-traffic streets."
            )
        else:
            recs.append(
                "Conditions are generally comfortable, though sensitive individuals should watch for irritation near busy roads."
            )
    elif athlete_profile:
        if aqi > 100:
            recs.append(
                "Shift high-intensity intervals indoors or reschedule to the cleanest 3-hour window to reduce lung dose."
            )
        else:
            recs.append(
                "Aerobic training is safe today; stay hydrated and avoid running immediately beside congested arterial roads."
            )
    else:
        if aqi > 100:
            recs.append(
                f"Reduce prolonged outdoor exertion while {dom} remains elevated ({pm25} µg/m³ PM2.5)."
            )
        else:
            recs.append(
                "Normal outdoor routines are appropriate; keep an eye on afternoon/evening traffic peaks."
            )

    # Activity-specific guidance
    if activity == "Commuting":
        if aqi > 100:
            recs.append(
                "Use vehicle cabin air recirculation (AC on recirculate) or wear a well-fitted N95/FFP2 respirator on two-wheelers or transit walks."
            )
        else:
            recs.append(
                "Choose greener side-streets over main junctions to minimize exposure to localized NO2 tailpipe plumes."
            )
    elif activity == "Outdoor Running":
        if aqi > 150:
            recs.append(
                "Move today's run to an indoor treadmill or filtered gym; high ventilation multiplies fine-particle inhalation."
            )
        else:
            recs.append(
                f"Target your run between {win.start_label} and {win.end_label}, when forecasted PM2.5 drops to ~{win.avg_pm2_5} µg/m³."
            )
    else:  # Indoor Ventilation
        if aqi <= 75:
            recs.append(
                "Cross-ventilate rooms now or during the safe window to flush indoor CO2 and cooking particulates."
            )
        else:
            recs.append(
                f"Keep exterior windows closed during high AQI ({aqi}); wait until {win.start_label}–{win.end_label} for brief airing or run a HEPA purifier."
            )

    # Pollutant-specific third tip
    if dom in ("PM2.5", "PM10"):
        recs.append(
            f"Particulate matter is dominant (PM2.5: {aq.current.pm2_5} µg/m³, PM10: {aq.current.pm10} µg/m³). Wet-mop dust rather than dry sweeping indoors."
        )
    elif dom == "O3":
        recs.append(
            f"Ground-level ozone ({aq.current.o3} µg/m³) peaks in strong afternoon sun; plan outdoor errands before 10:00 or after sunset."
        )
    else:
        recs.append(
            f"Traffic-related gas {dom} is elevated (NO2: {aq.current.no2} µg/m³, CO: {aq.current.co} µg/m³); avoid idling vehicles."
        )

    best_window = (
        f"{win.start_label}–{win.end_label} (forecast avg PM2.5 {win.avg_pm2_5} µg/m³, AQI {win.avg_aqi})"
    )

    if aqi > 150:
        mask_tip = "N95/FFP2 mask strongly recommended outdoors; keep windows sealed and run HEPA filtration on medium-high."
    elif aqi > 100:
        mask_tip = "Wear N95/FFP2 along busy corridors or if in a sensitive group; ventilate only during the cleanest 3-hour window."
    else:
        mask_tip = "No mask needed for most people; open windows for natural ventilation away from heavy traffic."

    summary_md = (
        f"**{headline}**\n\n"
        + "\n".join(f"- {r}" for r in recs)
        + f"\n\n**Cleanest Window:** {best_window}"
    )

    return AdvisorResponse(
        mode="fallback",
        model="rule-based-fallback",
        banner_message=banner_message,
        city=aq.city,
        profile=profile,
        activity=activity,
        headline=headline,
        risk_level=risk_level,
        recommendations=recs,
        best_time_window=best_window,
        mask_and_ventilation_tip=mask_tip,
        summary_markdown=summary_md,
    )


async def generate_health_advice(
    aq: CityAirQualityResponse,
    profile: str,
    activity: str,
    compare_aq: Optional[CityAirQualityResponse] = None,
) -> AdvisorResponse:
    """Generate personalized health & commute advice using Gemini 2.5 Flash or graceful fallback."""
    api_key = get_gemini_api_key()
    if not api_key:
        return build_rule_based_advice(aq, profile, activity)

    context_payload: dict[str, Any] = {
        "primary_city": _build_pollutant_context(aq),
        "user_profile": profile,
        "planned_activity": activity,
    }
    if compare_aq is not None:
        context_payload["comparison_city"] = _build_pollutant_context(compare_aq)

    prompt = (
        "You are an Urban Air Quality & Environmental Health Advisor. "
        "Analyze the live Open-Meteo pollutant readings and 24-hour safe window below, "
        "then produce practical, medically grounded, hyper-specific guidance tailored to the user's profile and activity.\n\n"
        f"LIVE DATA CONTEXT (JSON):\n{json.dumps(context_payload, indent=2)}\n\n"
        "Respond strictly as valid JSON with keys:\n"
        '- "headline": concise 1-sentence status summary citing the city and AQI\n'
        '- "risk_level": one of "Low Risk", "Moderate Risk", "Elevated Risk", "High Risk", "Severe Risk"\n'
        '- "recommendations": array of 3-4 concise, actionable bullet strings referencing actual pollutant numbers and safe window times\n'
        '- "best_time_window": recommended time window string based on safe_window\n'
        '- "mask_and_ventilation_tip": specific mask grade (e.g. N95/FFP2 vs none) and indoor ventilation advice\n'
        '- "summary_markdown": short cohesive markdown summary'
    )

    try:
        client = get_genai_client(api_key)
        config = types.GenerateContentConfig(
            temperature=0.3,
            response_mime_type="application/json",
        )

        raw_text, used_model = await asyncio.to_thread(
            _generate_with_model_fallback, client, prompt, config
        )
        parsed = json.loads(raw_text)

        recs = parsed.get("recommendations") or []
        if isinstance(recs, str):
            recs = [recs]

        return AdvisorResponse(
            mode="gemini",
            model=used_model,
            banner_message=None,
            city=aq.city,
            profile=profile,
            activity=activity,
            headline=str(parsed.get("headline") or f"Live AI Advice for {aq.city}"),
            risk_level=str(parsed.get("risk_level") or "Moderate Risk"),
            recommendations=[str(r) for r in recs[:5]] or [
                f"Monitor PM2.5 ({aq.current.pm2_5} µg/m³) and plan {activity.lower()} during {aq.safe_window.start_label}–{aq.safe_window.end_label}."
            ],
            best_time_window=str(
                parsed.get("best_time_window")
                or f"{aq.safe_window.start_label}–{aq.safe_window.end_label}"
            ),
            mask_and_ventilation_tip=str(
                parsed.get("mask_and_ventilation_tip")
                or "Follow AQI-appropriate mask and ventilation precautions."
            ),
            summary_markdown=str(
                parsed.get("summary_markdown") or parsed.get("headline") or ""
            ),
        )
    except Exception as exc:
        fallback_banner = (
            f"Demo Fallback Mode: Gemini API request could not complete ({type(exc).__name__}). "
            "Showing rule-based health advice instead."
        )
        return build_rule_based_advice(aq, profile, activity, banner_message=fallback_banner)


def build_rule_based_chat_answer(
    aq: CityAirQualityResponse,
    question: str,
    profile: str,
    activity: str,
) -> str:
    """Answer user air-quality follow-up questions deterministically from live city data."""
    q = question.lower()
    m = aq.current
    win = aq.safe_window

    if any(w in q for w in ("run", "jog", "exercise", "workout", "walk", "outside", "time", "when")):
        return (
            f"In **{aq.city}**, the cleanest 3-hour window over the next 24 hours is "
            f"**{win.start_label}–{win.end_label}**, when PM2.5 averages **{win.avg_pm2_5} µg/m³** "
            f"(US AQI ~{win.avg_aqi}). Right now, US AQI is **{m.us_aqi} ({m.category})** with "
            f"PM2.5 at **{m.pm2_5} µg/m³**. For **{profile}** doing **{activity}**, "
            + (
                "outdoor exercise is well-supported right now."
                if m.us_aqi <= 100
                else "wait for the clean window or move intense workouts indoors."
            )
        )

    if any(w in q for w in ("mask", "n95", "ffp2", "respirator")):
        if m.us_aqi > 150:
            return (
                f"With **{aq.city}** at US AQI **{m.us_aqi} ({m.category})** and PM2.5 at **{m.pm2_5} µg/m³**, "
                "a well-sealed **N95 or FFP2** mask is strongly recommended for outdoor commuting or time near traffic."
            )
        if m.us_aqi > 100 or profile in ("Asthma/Respiratory", "Children/Elderly"):
            return (
                f"At US AQI **{m.us_aqi}** in **{aq.city}**, an **N95/FFP2** mask is helpful for "
                f"**{profile}** or along busy roads where PM2.5 ({m.pm2_5} µg/m³) and NO2 ({m.no2} µg/m³) concentrate."
            )
        return (
            f"Current air in **{aq.city}** is **{m.category} (AQI {m.us_aqi})**, so a mask is generally unnecessary "
            "unless you are directly behind heavy diesel exhaust or have severe respiratory sensitivity."
        )

    if any(w in q for w in ("window", "ventilat", "indoor", "purifier", "fan", "ac")):
        if m.us_aqi <= 75:
            return (
                f"Air quality in **{aq.city}** is **{m.category} (AQI {m.us_aqi})**. Opening windows for cross-ventilation "
                f"is safe, especially during **{win.start_label}–{win.end_label}**."
            )
        return (
            f"Because **{aq.city}** is currently at AQI **{m.us_aqi}** (PM2.5: **{m.pm2_5} µg/m³**), keep windows closed "
            f"during peak pollution and briefly ventilate during **{win.start_label}–{win.end_label}** (avg PM2.5 {win.avg_pm2_5} µg/m³) "
            "or use a HEPA purifier."
        )

    if any(w in q for w in ("pm2.5", "pm10", "no2", "o3", "ozone", "co", "pollutant", "why", "cause")):
        who_ratio = round(m.pm2_5 / 15.0, 1)
        return (
            f"Live readings for **{aq.city}**: US AQI **{m.us_aqi} ({m.category})**, dominant pollutant **{m.dominant_pollutant}**. "
            f"PM2.5 is **{m.pm2_5} µg/m³** (~{who_ratio}× the WHO 24h guideline of 15 µg/m³), PM10 is **{m.pm10} µg/m³**, "
            f"NO2 is **{m.no2} µg/m³**, O3 is **{m.o3} µg/m³**, and CO is **{m.co} µg/m³**."
        )

    return (
        f"Based on live Open-Meteo data for **{aq.city}**, US AQI is **{m.us_aqi} ({m.category})** "
        f"with PM2.5 at **{m.pm2_5} µg/m³** and **{m.dominant_pollutant}** as the main driver. "
        f"For **{profile}** ({activity}), {m.health_implication} "
        f"Your best upcoming outdoor window is **{win.start_label}–{win.end_label}** (avg PM2.5 {win.avg_pm2_5} µg/m³)."
    )


async def generate_chat_reply(
    aq: CityAirQualityResponse,
    question: str,
    profile: str,
    activity: str,
    history: list[ChatTurn],
) -> ChatResponse:
    """Answer user air-quality questions with live city readings automatically injected."""
    snapshot = _build_pollutant_context(aq)
    api_key = get_gemini_api_key()

    if not api_key:
        answer = build_rule_based_chat_answer(aq, question, profile, activity)
        return ChatResponse(
            mode="fallback",
            model="rule-based-fallback",
            banner_message=DEMO_BANNER_MISSING_KEY,
            city=aq.city,
            answer=answer,
            context_snapshot=snapshot,
        )

    formatted_history = "\n".join(
        f"{turn.role.upper()}: {turn.text}" for turn in history[-8:]
    )
    prompt = (
        "You are an Urban Air Quality Assistant answering a user's question in real time. "
        "Always ground your answer in the LIVE CITY READINGS below, cite exact numbers where helpful, "
        "and keep advice concise, practical, and tailored to the user's profile and activity.\n\n"
        f"LIVE CITY READINGS:\n{json.dumps(snapshot, indent=2)}\n\n"
        f"USER PROFILE: {profile}\n"
        f"ACTIVITY: {activity}\n"
    )
    if formatted_history:
        prompt += f"\nRECENT CHAT HISTORY:\n{formatted_history}\n"
    prompt += f"\nUSER QUESTION: {question}\n\nProvide a clear, helpful response in concise markdown."

    try:
        client = get_genai_client(api_key)
        config = types.GenerateContentConfig(temperature=0.4)

        answer_text, used_model = await asyncio.to_thread(
            _generate_with_model_fallback, client, prompt, config
        )
        return ChatResponse(
            mode="gemini",
            model=used_model,
            banner_message=None,
            city=aq.city,
            answer=answer_text.strip() or build_rule_based_chat_answer(aq, question, profile, activity),
            context_snapshot=snapshot,
        )
    except Exception as exc:
        fallback_answer = build_rule_based_chat_answer(aq, question, profile, activity)
        return ChatResponse(
            mode="fallback",
            model="rule-based-fallback",
            banner_message=(
                f"Demo Fallback Mode: Gemini chat request failed ({type(exc).__name__}); "
                "using live data with rule-based response."
            ),
            city=aq.city,
            answer=fallback_answer,
            context_snapshot=snapshot,
        )
