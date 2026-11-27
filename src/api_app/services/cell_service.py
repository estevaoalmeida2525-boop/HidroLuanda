from decimal import Decimal

from sqlalchemy import text

from api_app.services.administrative_service import (
    obter_localizacao_administrativa,
)
from db import engine


RISK_LABELS = {
    1: "Baixo",
    2: "Moderado",
    3: "Alto",
    4: "Muito alto",
}


METHODOLOGY = (
    "O risco é um índice relativo calculado a partir do perigo "
    "associado à precipitação prevista e da susceptibilidade "
    "topográfica. Não representa uma probabilidade calibrada "
    "de inundação."
)


def to_float(value):

    if value is None:
        return None

    if isinstance(value, Decimal):
        return float(value)

    return float(value)


def obter_detalhe_celula(cell_id: int) -> dict | None:

    with engine.connect() as connection:

        # --------------------------------------------------
        # 1. CONSULTAR DADOS ESTATICOS DA CELULA
        # --------------------------------------------------

        celula = connection.execute(
            text("""
                SELECT
                    id,
                    codigo,
                    latitude,
                    longitude,

                    altitude_m,
                    declive_graus,
                    elevacao_relativa_m,
                    acumulacao_fluxo,
                    twi,

                    profundidade_depressao_m,
                    distancia_drenagem_m,
                    densidade_drenagem,
                    ocupacao_urbana_pct,
                    distancia_costa_m,

                    susceptibilidade

                FROM celulas

                WHERE id = :cell_id

                LIMIT 1
            """),
            {"cell_id": cell_id},
        ).mappings().first()

        if celula is None:
            return None

        # --------------------------------------------------
        # 2. CONSULTAR HISTORICO DE RISCO E PRECIPITACAO
        # --------------------------------------------------

        resultados = connection.execute(
            text("""
                SELECT
                    r.data_risco,
                    r.perigo,
                    r.susceptibilidade,
                    r.risco,
                    r.nivel_risco,
                    r.precipitacao_prevista_mm,
                    r.calculado_em,

                    p.precipitacao_max_horaria_mm,
                    p.chuva_antecedente_3d_mm,
                    p.chuva_antecedente_7d_mm,
                    p.chuva_antecedente_14d_mm

                FROM risco_diario AS r

                LEFT JOIN previsao_chuva AS p
                    ON p.celula_id = r.celula_id
                    AND p.data_previsao = r.data_risco

                WHERE r.celula_id = :cell_id

                ORDER BY r.data_risco ASC
            """),
            {"cell_id": cell_id},
        ).mappings().all()

        # --------------------------------------------------
        # 3. CONSTRUIR A SERIE TEMPORAL
        # --------------------------------------------------

        daily_risk = []

        for row in resultados:

            nivel = int(row["nivel_risco"])

            daily_risk.append({
                "date": row["data_risco"],

                "danger": to_float(row["perigo"]),
                "susceptibility": to_float(
                    row["susceptibilidade"]
                ),
                "risk": to_float(row["risco"]),

                "risk_level": nivel,
                "risk_label": RISK_LABELS.get(
                    nivel,
                    "Desconhecido",
                ),

                "rainfall_mm": to_float(
                    row["precipitacao_prevista_mm"]
                ),
                "max_hourly_rainfall_mm": to_float(
                    row["precipitacao_max_horaria_mm"]
                ),

                "antecedent_rainfall_3d_mm": to_float(
                    row["chuva_antecedente_3d_mm"]
                ),
                "antecedent_rainfall_7d_mm": to_float(
                    row["chuva_antecedente_7d_mm"]
                ),
                "antecedent_rainfall_14d_mm": to_float(
                    row["chuva_antecedente_14d_mm"]
                ),

                "calculated_at": row["calculado_em"],
            })

        # --------------------------------------------------
        # 4. CALCULAR RESUMO DOS RESULTADOS DISPONIVEIS
        # --------------------------------------------------

        if daily_risk:

            riscos = [
                item["risk"]
                for item in daily_risk
            ]

            risco_maximo = max(riscos)

            registo_maximo = max(
                daily_risk,
                key=lambda item: item["risk"],
            )

            average_risk = sum(riscos) / len(riscos)

            maximum_risk_level = (
                registo_maximo["risk_level"]
            )

        else:

            average_risk = None
            risco_maximo = None
            maximum_risk_level = None

        # --------------------------------------------------
        # 5. DEVOLVER RESPOSTA
        # --------------------------------------------------

        return {
            "cell_id": int(celula["id"]),
            "cell_code": celula["codigo"],

            "location": {
                "latitude": to_float(celula["latitude"]),
                "longitude": to_float(celula["longitude"]),
            },

            "administrative_location": obter_localizacao_administrativa(
                to_float(celula["longitude"]),
                to_float(celula["latitude"]),
            ),

            "terrain": {
                "altitude_m": to_float(celula["altitude_m"]),
                "slope_deg": to_float(
                    celula["declive_graus"]
                ),
                "relative_elevation_m": to_float(
                    celula["elevacao_relativa_m"]
                ),
                "flow_accumulation": to_float(
                    celula["acumulacao_fluxo"]
                ),
                "twi": to_float(celula["twi"]),

                "depression_depth_m": to_float(
                    celula["profundidade_depressao_m"]
                ),
                "drainage_distance_m": to_float(
                    celula["distancia_drenagem_m"]
                ),
                "drainage_density": to_float(
                    celula["densidade_drenagem"]
                ),
                "urban_occupancy_pct": to_float(
                    celula["ocupacao_urbana_pct"]
                ),
                "coast_distance_m": to_float(
                    celula["distancia_costa_m"]
                ),
            },

            "susceptibility": to_float(
                celula["susceptibilidade"]
            ),

            "susceptibility_available": (
                celula["susceptibilidade"] is not None
            ),

            "risk_summary": {
                "available_days": len(daily_risk),
                "average_risk": average_risk,
                "maximum_risk": risco_maximo,
                "maximum_risk_level": maximum_risk_level,
                "maximum_risk_label": (
                    RISK_LABELS.get(maximum_risk_level)
                    if maximum_risk_level is not None
                    else None
                ),
            },

            "daily_risk": daily_risk,

            "methodology": METHODOLOGY,
        }
