import json
from datetime import date
from decimal import Decimal

from sqlalchemy import text

from db import engine


def _number(value):
    if value is None:
        return None

    if isinstance(value, Decimal):
        return float(value)

    return float(value)


def obter_resumo_analise() -> dict:
    with engine.connect() as connection:
        forecast_rows = connection.execute(
            text("""
                SELECT
                    data_previsao AS date,
                    COUNT(*) AS cells,
                    AVG(precipitacao_mm) AS average_rainfall_mm,
                    MAX(precipitacao_mm) AS maximum_rainfall_mm,
                    AVG(precipitacao_max_horaria_mm)
                        AS average_hourly_max_mm,
                    MAX(precipitacao_max_horaria_mm)
                        AS maximum_hourly_rainfall_mm,
                    AVG(chuva_antecedente_3d_mm)
                        AS average_antecedent_3d_mm,
                    AVG(chuva_antecedente_7d_mm)
                        AS average_antecedent_7d_mm,
                    AVG(chuva_antecedente_14d_mm)
                        AS average_antecedent_14d_mm
                FROM previsao_chuva
                GROUP BY data_previsao
                ORDER BY data_previsao
            """)
        ).mappings().all()

        risk_rows = connection.execute(
            text("""
                SELECT
                    data_risco AS date,
                    COUNT(*) AS cells,
                    AVG(perigo) AS average_danger,
                    AVG(susceptibilidade) AS average_susceptibility,
                    AVG(risco) AS average_risk,
                    MAX(risco) AS maximum_risk
                FROM risco_diario
                GROUP BY data_risco
                ORDER BY data_risco
            """)
        ).mappings().all()

        susceptibility = connection.execute(
            text("""
                SELECT
                    COUNT(*) AS total_cells,
                    COUNT(susceptibilidade) AS available_cells,
                    AVG(susceptibilidade) AS average_value,
                    MIN(susceptibilidade) AS minimum_value,
                    MAX(susceptibilidade) AS maximum_value,
                    SUM(susceptibilidade < 0.25) AS low_count,
                    SUM(susceptibilidade >= 0.25
                        AND susceptibilidade < 0.50) AS moderate_count,
                    SUM(susceptibilidade >= 0.50
                        AND susceptibilidade < 0.75) AS high_count,
                    SUM(susceptibilidade >= 0.75) AS very_high_count
                FROM celulas
            """)
        ).mappings().one()

        threshold_rows = connection.execute(
            text("""
                SELECT
                    t.periodo_horas,
                    t.percentil_90,
                    t.percentil_95,
                    t.percentil_99,
                    t.dias_amostrados,
                    t.data_inicio,
                    t.data_fim
                FROM limiares_chuva AS t
                INNER JOIN (
                    SELECT periodo_horas, MAX(data_fim) AS data_fim
                    FROM limiares_chuva
                    GROUP BY periodo_horas
                ) AS latest
                    ON latest.periodo_horas = t.periodo_horas
                    AND latest.data_fim = t.data_fim
                ORDER BY t.periodo_horas
            """)
        ).mappings().all()

    total_cells = int(susceptibility["total_cells"] or 0)
    available_cells = int(susceptibility["available_cells"] or 0)

    return {
        "forecast_daily": [
            {
                key: (
                    int(row[key])
                    if key == "cells"
                    else row[key].isoformat()
                    if key == "date"
                    else _number(row[key])
                )
                for key in row.keys()
            }
            for row in forecast_rows
        ],
        "risk_daily": [
            {
                key: (
                    int(row[key])
                    if key == "cells"
                    else row[key].isoformat()
                    if key == "date"
                    else _number(row[key])
                )
                for key in row.keys()
            }
            for row in risk_rows
        ],
        "susceptibility": {
            "total_cells": total_cells,
            "available_cells": available_cells,
            "missing_cells": total_cells - available_cells,
            "coverage_pct": (
                round(available_cells / total_cells * 100, 2)
                if total_cells
                else 0.0
            ),
            "average_value": _number(susceptibility["average_value"]),
            "minimum_value": _number(susceptibility["minimum_value"]),
            "maximum_value": _number(susceptibility["maximum_value"]),
            "classes": [
                {"level": "Baixa", "count": int(susceptibility["low_count"] or 0)},
                {"level": "Moderada", "count": int(susceptibility["moderate_count"] or 0)},
                {"level": "Alta", "count": int(susceptibility["high_count"] or 0)},
                {"level": "Muito alta", "count": int(susceptibility["very_high_count"] or 0)},
            ],
        },
        "rainfall_thresholds": [
            {
                "hours": int(row["periodo_horas"]),
                "p90_mm": _number(row["percentil_90"]),
                "p95_mm": _number(row["percentil_95"]),
                "p99_mm": _number(row["percentil_99"]),
                "sample_days": int(row["dias_amostrados"]),
                "start_date": row["data_inicio"].isoformat(),
                "end_date": row["data_fim"].isoformat(),
            }
            for row in threshold_rows
        ],
    }


def obter_mapa_analise(data_referencia: date | None) -> dict:
    with engine.connect() as connection:
        if data_referencia is None:
            data_referencia = connection.execute(
                text("SELECT MAX(data_previsao) FROM previsao_chuva")
            ).scalar_one_or_none()

        if data_referencia is None:
            raise LookupError("Não existem previsões disponíveis.")

        rows = connection.execute(
            text("""
                SELECT
                    c.id AS cell_id,
                    c.codigo AS cell_code,
                    c.latitude,
                    c.longitude,
                    c.altitude_m,
                    c.declive_graus AS slope_deg,
                    c.elevacao_relativa_m AS relative_elevation_m,
                    c.acumulacao_fluxo AS flow_accumulation,
                    c.twi,
                    c.susceptibilidade AS susceptibility,
                    p.precipitacao_mm AS rainfall_mm,
                    p.precipitacao_max_horaria_mm AS max_hourly_rainfall_mm,
                    p.chuva_antecedente_3d_mm AS antecedent_rainfall_3d_mm,
                    p.chuva_antecedente_7d_mm AS antecedent_rainfall_7d_mm,
                    p.chuva_antecedente_14d_mm AS antecedent_rainfall_14d_mm,
                    r.perigo AS danger,
                    r.risco AS risk,
                    r.nivel_risco AS risk_level,
                    ST_AsGeoJSON(c.geometria) AS geometry
                FROM celulas AS c
                LEFT JOIN previsao_chuva AS p
                    ON p.celula_id = c.id
                    AND p.data_previsao = :date
                LEFT JOIN risco_diario AS r
                    ON r.celula_id = c.id
                    AND r.data_risco = :date
                ORDER BY c.id
            """),
            {"date": data_referencia},
        ).mappings().all()

    features = []
    for row in rows:
        geometry = row["geometry"]
        if geometry is None:
            continue
        if isinstance(geometry, bytes):
            geometry = geometry.decode("utf-8")
        if isinstance(geometry, str):
            geometry = json.loads(geometry)

        properties = {
            "cell_id": int(row["cell_id"]),
            "cell_code": row["cell_code"],
            "latitude": _number(row["latitude"]),
            "longitude": _number(row["longitude"]),
            "altitude_m": _number(row["altitude_m"]),
            "slope_deg": _number(row["slope_deg"]),
            "relative_elevation_m": _number(row["relative_elevation_m"]),
            "flow_accumulation": _number(row["flow_accumulation"]),
            "twi": _number(row["twi"]),
            "susceptibility": _number(row["susceptibility"]),
            "rainfall_mm": _number(row["rainfall_mm"]),
            "max_hourly_rainfall_mm": _number(row["max_hourly_rainfall_mm"]),
            "antecedent_rainfall_3d_mm": _number(row["antecedent_rainfall_3d_mm"]),
            "antecedent_rainfall_7d_mm": _number(row["antecedent_rainfall_7d_mm"]),
            "antecedent_rainfall_14d_mm": _number(row["antecedent_rainfall_14d_mm"]),
            "danger": _number(row["danger"]),
            "risk": _number(row["risk"]),
            "risk_level": int(row["risk_level"]) if row["risk_level"] is not None else None,
        }
        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": properties,
        })

    return {
        "type": "FeatureCollection",
        "metadata": {
            "date": data_referencia.isoformat(),
            "total_cells": len(rows),
            "returned_features": len(features),
        },
        "features": features,
    }
