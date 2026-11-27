from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class RiskDistribution(BaseModel):
    level: int
    label: str
    count: int


class DashboardOverview(BaseModel):
    total_cells: int
    cells_with_susceptibility: int
    cells_without_susceptibility: int
    susceptibility_coverage_pct: float

    total_risk_records: int
    cells_with_risk_latest_date: int

    forecast_records: int
    forecast_cells: int
    forecast_start_date: Optional[date]
    forecast_end_date: Optional[date]

    latest_risk_date: Optional[date]
    risk_distribution: list[RiskDistribution]

    average_risk: Optional[float]
    maximum_risk: Optional[float]
    last_calculation_at: Optional[datetime]

    methodology: str = Field(
        description="Nota sobre a interpretação dos índices de risco."
    )
