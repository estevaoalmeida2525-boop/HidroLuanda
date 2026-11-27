from sqlalchemy import text

from db import engine


def obter_dashboard_overview() -> dict:

    with engine.connect() as connection:

        # --------------------------------------------------
        # 1. COBERTURA DAS CELULAS
        # --------------------------------------------------

        cobertura = connection.execute(
            text("""
                SELECT
                    COUNT(*) AS total_cells,
                    SUM(
                        susceptibilidade IS NOT NULL
                    ) AS cells_with_susceptibility
                FROM celulas
            """)
        ).mappings().one()

        total_cells = int(cobertura["total_cells"] or 0)

        cells_with_susceptibility = int(
            cobertura["cells_with_susceptibility"] or 0
        )

        cells_without_susceptibility = (
            total_cells - cells_with_susceptibility
        )

        susceptibility_coverage_pct = (
            round(
                cells_with_susceptibility / total_cells * 100,
                2,
            )
            if total_cells > 0
            else 0.0
        )

        # --------------------------------------------------
        # 2. RESUMO DOS REGISTOS DE RISCO
        # --------------------------------------------------

        resumo_risco = connection.execute(
            text("""
                SELECT
                    COUNT(*) AS total_risk_records,
                    MAX(data_risco) AS latest_risk_date
                FROM risco_diario
            """)
        ).mappings().one()

        total_risk_records = int(
            resumo_risco["total_risk_records"] or 0
        )

        latest_risk_date = resumo_risco["latest_risk_date"]

        # Valores iniciais para o caso de ainda não haver risco.
        cells_with_risk_latest_date = 0
        average_risk = None
        maximum_risk = None
        last_calculation_at = None

        distribution = {
            1: {"label": "Baixo", "count": 0},
            2: {"label": "Moderado", "count": 0},
            3: {"label": "Alto", "count": 0},
            4: {"label": "Muito alto", "count": 0},
        }

        if latest_risk_date is not None:

            estatisticas = connection.execute(
                text("""
                    SELECT
                        COUNT(DISTINCT celula_id)
                            AS cells_with_risk,
                        AVG(risco) AS average_risk,
                        MAX(risco) AS maximum_risk,
                        MAX(calculado_em) AS last_calculation_at
                    FROM risco_diario
                    WHERE data_risco = :data
                """),
                {"data": latest_risk_date},
            ).mappings().one()

            cells_with_risk_latest_date = int(
                estatisticas["cells_with_risk"] or 0
            )

            average_risk = (
                float(estatisticas["average_risk"])
                if estatisticas["average_risk"] is not None
                else None
            )

            maximum_risk = (
                float(estatisticas["maximum_risk"])
                if estatisticas["maximum_risk"] is not None
                else None
            )

            last_calculation_at = estatisticas[
                "last_calculation_at"
            ]

            # Distribuição dos níveis na data mais recente.
            niveis = connection.execute(
                text("""
                    SELECT
                        nivel_risco,
                        COUNT(*) AS quantidade
                    FROM risco_diario
                    WHERE data_risco = :data
                    GROUP BY nivel_risco
                """),
                {"data": latest_risk_date},
            ).mappings().all()

            for nivel in niveis:

                codigo = int(nivel["nivel_risco"])

                if codigo in distribution:
                    distribution[codigo]["count"] = int(
                        nivel["quantidade"]
                    )

        # --------------------------------------------------
        # 3. COBERTURA DA PREVISAO METEOROLOGICA
        # --------------------------------------------------

        previsao = connection.execute(
            text("""
                SELECT
                    COUNT(*) AS forecast_records,
                    COUNT(DISTINCT celula_id) AS forecast_cells,
                    MIN(data_previsao) AS forecast_start_date,
                    MAX(data_previsao) AS forecast_end_date
                FROM previsao_chuva
            """)
        ).mappings().one()

        risk_distribution = [
            {
                "level": codigo,
                "label": valores["label"],
                "count": valores["count"],
            }
            for codigo, valores in distribution.items()
        ]

        # --------------------------------------------------
        # 4. RESPOSTA
        # --------------------------------------------------

        return {
            "total_cells": total_cells,
            "cells_with_susceptibility": (
                cells_with_susceptibility
            ),
            "cells_without_susceptibility": (
                cells_without_susceptibility
            ),
            "susceptibility_coverage_pct": (
                susceptibility_coverage_pct
            ),

            "total_risk_records": total_risk_records,
            "cells_with_risk_latest_date": (
                cells_with_risk_latest_date
            ),

            "forecast_records": int(
                previsao["forecast_records"] or 0
            ),
            "forecast_cells": int(
                previsao["forecast_cells"] or 0
            ),
            "forecast_start_date": (
                previsao["forecast_start_date"]
            ),
            "forecast_end_date": (
                previsao["forecast_end_date"]
            ),

            "latest_risk_date": latest_risk_date,
            "risk_distribution": risk_distribution,

            "average_risk": average_risk,
            "maximum_risk": maximum_risk,
            "last_calculation_at": last_calculation_at,

            "methodology": (
                "O risco é um índice relativo calculado a partir "
                "do perigo associado à precipitação prevista e "
                "da susceptibilidade topográfica. Não representa "
                "uma probabilidade calibrada de inundação."
            ),
        }
