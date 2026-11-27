from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class CellLocation(BaseModel):
    latitude: float
    longitude: float


class CellAdministrativeLocation(BaseModel):
    province: Optional[str] = None
    municipality: Optional[str] = None
    district: Optional[str] = None
    commune: Optional[str] = None
    neighborhood: Optional[str] = None


class CellTerrain(BaseModel):
    altitude_m: Optional[float] = None
    slope_deg: Optional[float] = None
    relative_elevation_m: Optional[float] = None
    flow_accumulation: Optional[float] = None
    twi: Optional[float] = None
    depression_depth_m: Optional[float] = None
    drainage_distance_m: Optional[float] = None
    drainage_density: Optional[float] = None
    urban_occupancy_pct: Optional[float] = None
    coast_distance_m: Optional[float] = None


class CellDailyRisk(BaseModel):
    date: date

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

    calculated_at: datetime


class CellRiskSummary(BaseModel):
    available_days: int
    average_risk: Optional[float] = None
    maximum_risk: Optional[float] = None
    maximum_risk_level: Optional[int] = None
    maximum_risk_label: Optional[str] = None


class CellDetailResponse(BaseModel):
    cell_id: int
    cell_code: str

    location: CellLocation
    administrative_location: Optional[CellAdministrativeLocation] = None
    terrain: CellTerrain

    susceptibility: Optional[float] = None
    susceptibility_available: bool

    risk_summary: CellRiskSummary
    daily_risk: list[CellDailyRisk]

    methodology: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cell_id": 632,
                "cell_code": "LUANDA_-8.94809_13.34460",
                "location": {
                    "latitude": -8.9480908,
                    "longitude": 13.3445966
                },
                "terrain": {
                    "altitude_m": 123.0,
                    "slope_deg": 0.7603,
                    "relative_elevation_m": -6.45,
                    "flow_accumulation": 16039.0,
                    "twi": 17.427364
                },
                "susceptibility": 0.941310,
                "susceptibility_available": True,
                "risk_summary": {
                    "available_days": 7,
                    "average_risk": 0.0,
                    "maximum_risk": 0.0,
                    "maximum_risk_level": 1,
                    "maximum_risk_label": "Baixo"
                },
                "daily_risk": [],
                "methodology": "Índice relativo de risco, não representa probabilidade calibrada de inundação."
            }
        }
    )
