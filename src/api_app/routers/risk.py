from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError

from api_app.schemas.risk import RiskMapResponse
from api_app.services.risk_service import obter_mapa_risco


router = APIRouter(
    prefix="/risk",
    tags=["Risco"],
)


@router.get(
    "/map",
    response_model=RiskMapResponse,
    summary="Obter mapa geográfico de risco em GeoJSON",
)
def mapa_risco(
    data: Optional[date] = Query(
        default=None,
        alias="date",
        description=(
            "Data dos resultados de risco. "
            "Se omitida, utiliza a data mais recente disponível."
        ),
    ),
    limit: int = Query(
        default=2000,
        ge=1,
        le=2000,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):

    try:

        return obter_mapa_risco(
            data_risco=data,
            limit=limit,
            offset=offset,
        )

    except LookupError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar o mapa de risco.",
        ) from error
