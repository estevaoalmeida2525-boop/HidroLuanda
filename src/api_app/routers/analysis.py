from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError

from api_app.schemas.analysis import (
    AnalysisMapResponse,
    AnalysisSummaryResponse,
)
from api_app.services.analysis_service import (
    obter_mapa_analise,
    obter_resumo_analise,
)


router = APIRouter(
    prefix="/analysis",
    tags=["Análise"],
)


@router.get(
    "/summary",
    response_model=AnalysisSummaryResponse,
    summary="Obter séries de precipitação, risco, susceptibilidade e limiares",
)
def resumo_analise():
    try:
        return obter_resumo_analise()
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os dados de análise.",
        ) from error


@router.get(
    "/map",
    response_model=AnalysisMapResponse,
    summary="Obter dados geográficos de todas as células para uma data",
)
def mapa_analise(
    data: Optional[date] = Query(
        default=None,
        alias="date",
        description="Data da previsão. Se omitida, utiliza a data mais recente.",
    ),
):
    try:
        return obter_mapa_analise(data)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os dados geográficos.",
        ) from error
