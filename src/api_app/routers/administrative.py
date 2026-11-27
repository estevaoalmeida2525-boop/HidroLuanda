from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError

from api_app.services.administrative_service import (
    obter_estatisticas_regiao,
    obter_rede_drenagem,
    obter_regioes_administrativas,
)


router = APIRouter(
    prefix="/administrative",
    tags=["Divisões administrativas"],
)


@router.get(
    "/regions",
    summary="Obter polígonos administrativos de Luanda em GeoJSON",
)
def regioes_administrativas():
    return obter_regioes_administrativas()


@router.get(
    "/regions/{region_id}/statistics",
    summary="Consultar estatísticas reais das células numa região",
)
def estatisticas_regiao(
    region_id: str,
    data: Optional[date] = Query(
        default=None,
        alias="date",
        description=(
            "Data do risco. Se omitida, utiliza a data mais recente "
            "disponível."
        ),
    ),
):
    try:
        result = obter_estatisticas_regiao(region_id, data)
        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Divisão administrativa não encontrada.",
            )
        return result
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar as estatísticas da região.",
        ) from error


@router.get(
    "/drainage",
    summary="Obter rede de drenagem armazenada na base de dados",
)
def rede_drenagem():
    try:
        return obter_rede_drenagem()
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar a rede de drenagem.",
        ) from error
