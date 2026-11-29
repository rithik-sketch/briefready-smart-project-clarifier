from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


UserProfile = Literal[
    "General Public",
    "Children/Elderly",
    "Asthma/Respiratory",
    "Outdoor Athlete",
]

ActivityType = Literal[
    "Commuting",
    "Outdoor Running",
    "Indoor Ventilation",
]


class PollutantMetrics(BaseModel):
    us_aqi: int = Field(..., description="US EPA Air Quality Index")
    european_aqi: Optional[int] = Field(None, description="European Air Quality Index")
    pm2_5: float = Field(..., description="Fine particulate matter PM2.5 in µg/m³")
    pm10: float = Field(..., description="Coarse particulate matter PM10 in µg/m³")
    no2: float = Field(..., description="Nitrogen dioxide NO2 in µg/m³")
    o3: float = Field(..., description="Ozone O3 in µg/m³")
    co: float = Field(..., description="Carbon monoxide CO in µg/m³")
    category: str = Field(..., description="Human-readable AQI category")
    severity_level: str = Field(..., description="Normalized severity key")
    color_hex: str = Field(..., description="High-contrast badge hex color")
    health_implication: str = Field(..., description="Brief summary of health impact")
    dominant_pollutant: str = Field(..., description="Pollutant driving current air quality")


class HourlyForecastPoint(BaseModel):
    time: str
    label: str
    pm2_5: float
    pm10: float
    us_aqi: int
    no2: float
    o3: float
    co: float
    is_clean_window: bool = False


class SafeWindow(BaseModel):
    start_time: str
    end_time: str
    start_label: str
    end_label: str
    avg_pm2_5: float
    avg_aqi: int
    summary: str


class CityAirQualityResponse(BaseModel):
    city: str
    region: Optional[str] = None
    country: Optional[str] = None
    latitude: float
    longitude: float
    timezone: str
    observed_at: str
    current: PollutantMetrics
    hourly: list[HourlyForecastPoint]
    safe_window: SafeWindow
    source: str = "Open-Meteo Air Quality API"


class CompareResponse(BaseModel):
    city_a: CityAirQualityResponse
    city_b: CityAirQualityResponse
    aqi_difference: int
    cleaner_city: str
    comparison_summary: str
    commuter_recommendation: str


class AdvisorRequest(BaseModel):
    city: str = Field(..., min_length=1, max_length=120)
    profile: UserProfile = "General Public"
    activity: ActivityType = "Commuting"
    compare_city: Optional[str] = Field(None, max_length=120)
    air_quality: Optional[CityAirQualityResponse] = None


class AdvisorResponse(BaseModel):
    mode: Literal["gemini", "fallback"]
    model: str
    banner_message: Optional[str] = None
    city: str
    profile: str
    activity: str
    headline: str
    risk_level: str
    recommendations: list[str]
    best_time_window: str
    mask_and_ventilation_tip: str
    summary_markdown: str


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class ChatRequest(BaseModel):
    city: str = Field(..., min_length=1, max_length=120)
    question: str = Field(..., min_length=1, max_length=1000)
    profile: UserProfile = "General Public"
    activity: ActivityType = "Commuting"
    history: list[ChatTurn] = Field(default_factory=list)
    air_quality: Optional[CityAirQualityResponse] = None


class ChatResponse(BaseModel):
    mode: Literal["gemini", "fallback"]
    model: str
    banner_message: Optional[str] = None
    city: str
    answer: str
    context_snapshot: dict[str, Any]


class AppStatusResponse(BaseModel):
    status: str
    gemini_configured: bool
    mode: Literal["gemini", "fallback"]
    model: str
    banner_message: Optional[str] = None
