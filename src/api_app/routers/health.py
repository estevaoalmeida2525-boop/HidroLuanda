from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from db import engine


router = APIRouter(
    prefix="/health",
    tags=["Sistema"],
)


@router.get(
    "",
    summary="Verificar a saúde da API e da base de dados",
)
def verificar_saude():

    try:
        with engine.connect() as connection:

            connection.execute(text("SELECT 1"))

            versao = connection.execute(
                text("SELECT VERSION()")
            ).scalar_one()

        return {
            "status": "healthy",
            "api": "online",
            "database": {
                "status": "connected",
                "engine": "MariaDB",
                "version": versao,
            },
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
        }

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "api": "online",
                "database": "disconnected",
                "message": "Não foi possível estabelecer ligação à base de dados.",
            },
        ) from error
