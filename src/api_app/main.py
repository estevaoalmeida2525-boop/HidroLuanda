from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api_app.routers import (
    administrative,
    analysis,
    cells,
    dashboard,
    health,
    risk,
)


# ============================================================
# IDENTIDADE INSTITUCIONAL
# ============================================================

PROJECT_NAME = "HidroLuanda"

INSTITUTIONAL_NAME = (
    "Sistema de Monitorização e Previsão "
    "do Risco de Inundações"
)

PROJECT_DESCRIPTION = (
    "Plataforma geoespacial para monitorização e previsão "
    "do risco relativo de inundações na província de Luanda, "
    "Angola. Integra precipitação prevista, susceptibilidade "
    "topográfica e análise espacial."
)


# ============================================================
# APLICAÇÃO FASTAPI
# ============================================================

app = FastAPI(
    title=f"{PROJECT_NAME} API",
    summary=INSTITUTIONAL_NAME,
    description=PROJECT_DESCRIPTION,
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["GET"],
    allow_headers=["Accept"],
)


# ============================================================
# ROTAS DA API
# ============================================================

app.include_router(
    health.router,
    prefix="/api/v1",
)

app.include_router(
    dashboard.router,
    prefix="/api/v1",
)

app.include_router(
    risk.router,
    prefix="/api/v1",
)

app.include_router(
    cells.router,
    prefix="/api/v1",
)

app.include_router(
    analysis.router,
    prefix="/api/v1",
)

app.include_router(
    administrative.router,
    prefix="/api/v1",
)


# ============================================================
# METADADOS INSTITUCIONAIS
# ============================================================

@app.get(
    "/api/v1/system",
    tags=["Sistema"],
    summary="Identidade e informações institucionais",
)
def informacoes_sistema():

    return {
        "name": PROJECT_NAME,
        "institutional_name": INSTITUTIONAL_NAME,
        "description": PROJECT_DESCRIPTION,
        "version": app.version,
        "territory": {
            "province": "Luanda",
            "country": "Angola",
        },
        "documentation": "/docs",
        "health": "/api/v1/health",
        "dashboard": "/api/v1/dashboard/overview",
        "risk_map": "/api/v1/risk/map",
        "cell_detail": "/api/v1/risk/cells/{cell_id}",
        "analysis_summary": "/api/v1/analysis/summary",
        "analysis_map": "/api/v1/analysis/map",
        "administrative_regions": "/api/v1/administrative/regions",
        "administrative_region_statistics": (
            "/api/v1/administrative/regions/{region_id}/statistics"
        ),
        "administrative_drainage": "/api/v1/administrative/drainage",
        "methodological_note": (
            "O índice de risco é relativo e não representa "
            "uma probabilidade calibrada de inundação."
        ),
    }


# ============================================================
# FRONTEND
# ============================================================

WEB_DIRECTORY = (
    Path(__file__).resolve().parents[2] / "web"
)

ASSETS_DIRECTORY = WEB_DIRECTORY / "assets"


if WEB_DIRECTORY.exists():

    @app.get(
        "/",
        include_in_schema=False,
    )
    def frontend():

        index_file = WEB_DIRECTORY / "index.html"

        if not index_file.exists():
            return {
                "project": PROJECT_NAME,
                "error": "Ficheiro index.html não encontrado.",
            }

        return FileResponse(
            path=index_file,
            media_type="text/html",
        )


    if ASSETS_DIRECTORY.exists():

        app.mount(
            "/assets",
            StaticFiles(
                directory=str(ASSETS_DIRECTORY),
            ),
            name="assets",
        )
