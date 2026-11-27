from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from api_app.schemas.dashboard import DashboardOverview
from api_app.services.dashboard_service import (
    obter_dashboard_overview,
)


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/overview",
    response_model=DashboardOverview,
    summary="Obter indicadores gerais da plataforma",
)
def dashboard_overview():

    try:
        return obter_dashboard_overview()

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os indicadores da base de dados.",
        ) from error
