import json
from datetime import date
from decimal import Decimal

from sqlalchemy import text

from db import engine


RISK_LABELS = {
    1: "Baixo",
    2: "Moderado",
    3: "Alto",
    4: "Muito alto",
}


def _to_float(value):
    if value is None:
        return None

    if isinstance(value, Decimal):
        return float(value)

    return float(value)


def obter_mapa_risco(
    data_risco: date | None,
    limit: int = 2000,
    offset: int = 0,
) -> dict:

    with engine.connect() as connection:

        # --------------------------------------------------
        # 1. DETERMINAR A DATA
        # --------------------------------------------------

        if data_risco is None:

            data_risco = connection.execute(
                text("""
                    SELECT MAX(data_risco)
                    FROM risco_diario
                """)
            ).scalar_one_or_none()

        if data_risco is None:
            raise LookupError(
                "Não existem resultados de risco disponíveis."
            )

        # --------------------------------------------------
        # 2. CONTAR AS FEATURES PARA A DATA
        # --------------------------------------------------

        total = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM risco_diario
                WHERE data_risco = :data
            """),
            {"data": data_risco},
        ).scalar_one()

        total = int(total or 0)

        if total == 0:
            raise LookupError(
                f"Não existem resultados de risco para {data_risco}."
            )

        # --------------------------------------------------
        # 3. CONSULTAR AS CELULAS E AS GEOMETRIAS
        # --------------------------------------------------

        resultados = connection.execute(
            text("""
                SELECT
                    c.id AS cell_id,
                    c.codigo AS cell_code,
                    c.latitude,
                    c.longitude,

                    c.altitude_m,
                    c.declive_graus,
                    c.elevacao_relativa_m,
                    c.acumulacao_fluxo,
                    c.twi,

                    r.perigo,
                    r.susceptibilidade,
                    r.risco,
                    r.nivel_risco,

                    r.precipitacao_prevista_mm,

                    p.precipitacao_max_horaria_mm,
                    p.chuva_antecedente_3d_mm,
                    p.chuva_antecedente_7d_mm,
                    p.chuva_antecedente_14d_mm,

                    ST_AsGeoJSON(c.geometria) AS geometry

                FROM risco_diario AS r

                INNER JOIN celulas AS c
                    ON c.id = r.celula_id

                LEFT JOIN previsao_chuva AS p
                    ON p.celula_id = r.celula_id
                    AND p.data_previsao = r.data_risco

                WHERE r.data_risco = :data

                ORDER BY r.risco DESC, c.id ASC

                LIMIT :limit
                OFFSET :offset
            """),
            {
                "data": data_risco,
                "limit": limit,
                "offset": offset,
            },
        ).mappings().all()

        # --------------------------------------------------
        # 4. CONSTRUIR A FEATURE COLLECTION
        # --------------------------------------------------

        features = []

        for row in resultados:

            geometria = row["geometry"]

            if geometria is None:
                continue

            if isinstance(geometria, bytes):
                geometria = geometria.decode("utf-8")

            if isinstance(geometria, str):
                geometria = json.loads(geometria)

            nivel = int(row["nivel_risco"])

            properties = {
                "cell_id": int(row["cell_id"]),
                "cell_code": row["cell_code"],

                "latitude": _to_float(row["latitude"]),
                "longitude": _to_float(row["longitude"]),

                "altitude_m": _to_float(row["altitude_m"]),
                "slope_deg": _to_float(row["declive_graus"]),
                "relative_elevation_m": _to_float(
                    row["elevacao_relativa_m"]
                ),
                "flow_accumulation": _to_float(
                    row["acumulacao_fluxo"]
                ),
                "twi": _to_float(row["twi"]),

                "danger": _to_float(row["perigo"]),
                "susceptibility": _to_float(
                    row["susceptibilidade"]
                ),
                "risk": _to_float(row["risco"]),
                "risk_level": nivel,
                "risk_label": RISK_LABELS.get(
                    nivel,
                    "Desconhecido",
                ),

                "rainfall_mm": _to_float(
                    row["precipitacao_prevista_mm"]
                ),
                "max_hourly_rainfall_mm": _to_float(
                    row["precipitacao_max_horaria_mm"]
                ),
                "antecedent_rainfall_3d_mm": _to_float(
                    row["chuva_antecedente_3d_mm"]
                ),
                "antecedent_rainfall_7d_mm": _to_float(
                    row["chuva_antecedente_7d_mm"]
                ),
                "antecedent_rainfall_14d_mm": _to_float(
                    row["chuva_antecedente_14d_mm"]
                ),
            }

            features.append({
                "type": "Feature",
                "geometry": geometria,
                "properties": properties,
            })

        return {
            "type": "FeatureCollection",
            "metadata": {
                "date": data_risco,
                "total_features": total,
                "limit": limit,
                "offset": offset,
                "returned_features": len(features),
            },
            "features": features,
        }
