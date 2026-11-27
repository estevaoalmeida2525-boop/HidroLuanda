from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from api_app.schemas.cell import CellDetailResponse
from api_app.services.cell_service import obter_detalhe_celula


router = APIRouter(
    prefix="/risk/cells",
    tags=["Células"],
)


@router.get(
    "/{cell_id}",
    response_model=CellDetailResponse,
    summary="Consultar detalhe e histórico de risco de uma célula",
)
def detalhe_celula(cell_id: int):

    if cell_id <= 0:

        raise HTTPException(
            status_code=400,
            detail="O identificador da célula deve ser positivo.",
        )

    try:

        resultado = obter_detalhe_celula(cell_id)

        if resultado is None:

            raise HTTPException(
                status_code=404,
                detail=f"Célula {cell_id} não encontrada.",
            )

        return resultado

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os dados da célula.",
        ) from error
