from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class RiskMapProperties(BaseModel):
    cell_id: int
    cell_code: str

    latitude: float
    longitude: float

    altitude_m: Optional[float] = None
    slope_deg: Optional[float] = None
    relative_elevation_m: Optional[float] = None
    flow_accumulation: Optional[float] = None
    twi: Optional[float] = None

    danger: float
    susceptibility: float
    risk: float
    risk_level: int
    risk_label: str

    rainfall_mm: Optional[float] = None
    max_hourly_rainfall_mm: Optional[float] = None
    antecedent_rainfall_3d_mm: Optional[float] = None
    antecedent_rainfall_7d_mm: Optional[float] = None
    antecedent_rainfall_14d_mm: Optional[float] = None


class RiskMapFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any]
    properties: RiskMapProperties


class RiskMapMetadata(BaseModel):
    date: date
    total_features: int
    limit: int
    offset: int
    returned_features: int


class RiskMapResponse(BaseModel):
    type: str = "FeatureCollection"
    metadata: RiskMapMetadata
    features: list[RiskMapFeature]

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "type": "FeatureCollection",
                "metadata": {
                    "date": "2026-11-23",
                    "total_features": 408,
                    "limit": 2000,
                    "offset": 0,
                    "returned_features": 408
                },
                "features": []
            }
        }
    )
