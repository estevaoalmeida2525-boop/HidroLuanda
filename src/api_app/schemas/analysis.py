from datetime import date
from typing import Any, Optional

from pydantic import BaseModel


class ForecastDay(BaseModel):
    date: date
    cells: int
    average_rainfall_mm: Optional[float]
    maximum_rainfall_mm: Optional[float]
    average_hourly_max_mm: Optional[float]
    maximum_hourly_rainfall_mm: Optional[float]
    average_antecedent_3d_mm: Optional[float]
    average_antecedent_7d_mm: Optional[float]
    average_antecedent_14d_mm: Optional[float]


class RiskDay(BaseModel):
    date: date
    cells: int
    average_danger: Optional[float]
    average_susceptibility: Optional[float]
    average_risk: Optional[float]
    maximum_risk: Optional[float]


class SusceptibilityClass(BaseModel):
    level: str
    count: int


class SusceptibilitySummary(BaseModel):
    total_cells: int
    available_cells: int
    missing_cells: int
    coverage_pct: float
    average_value: Optional[float]
    minimum_value: Optional[float]
    maximum_value: Optional[float]
    classes: list[SusceptibilityClass]


class RainfallThreshold(BaseModel):
    hours: int
    p90_mm: float
    p95_mm: float
    p99_mm: float
    sample_days: int
    start_date: date
    end_date: date


class AnalysisSummaryResponse(BaseModel):
    forecast_daily: list[ForecastDay]
    risk_daily: list[RiskDay]
    susceptibility: SusceptibilitySummary
    rainfall_thresholds: list[RainfallThreshold]


class AnalysisMapProperties(BaseModel):
    cell_id: int
    cell_code: str
    latitude: float
    longitude: float
    altitude_m: Optional[float] = None
    slope_deg: Optional[float] = None
    relative_elevation_m: Optional[float] = None
    flow_accumulation: Optional[float] = None
    twi: Optional[float] = None
    susceptibility: Optional[float] = None
    rainfall_mm: Optional[float] = None
    max_hourly_rainfall_mm: Optional[float] = None
    antecedent_rainfall_3d_mm: Optional[float] = None
    antecedent_rainfall_7d_mm: Optional[float] = None
    antecedent_rainfall_14d_mm: Optional[float] = None
    danger: Optional[float] = None
    risk: Optional[float] = None
    risk_level: Optional[int] = None


class AnalysisMapFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any]
    properties: AnalysisMapProperties


class AnalysisMapMetadata(BaseModel):
    date: date
    total_cells: int
    returned_features: int


class AnalysisMapResponse(BaseModel):
    type: str = "FeatureCollection"
    metadata: AnalysisMapMetadata
    features: list[AnalysisMapFeature]
