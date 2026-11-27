
from sqlalchemy import text

from db import engine

print("=" * 100)
print("AUDITORIA ESPACIAL DOS DEZ MAIORES INDICES DE RISCO")
print("=" * 100)

with engine.connect() as conn:

    resultados = conn.execute(text("""
        SELECT
            r.celula_id,
            r.data_risco,
            c.latitude,
            c.longitude,
            c.altitude_m,
            c.declive_graus,
            c.elevacao_relativa_m,
            c.acumulacao_fluxo,
            c.twi,
            c.distancia_drenagem_m,
            c.susceptibilidade,

            r.perigo,
            r.risco,
            r.nivel_risco,
            r.precipitacao_prevista_mm,

            p.precipitacao_max_horaria_mm,
            p.chuva_antecedente_3d_mm,
            p.chuva_antecedente_7d_mm,
            p.chuva_antecedente_14d_mm

        FROM risco_diario r

        INNER JOIN celulas c
            ON c.id = r.celula_id

        INNER JOIN previsao_chuva p
            ON p.celula_id = r.celula_id
            AND p.data_previsao = r.data_risco

        ORDER BY r.risco DESC

        LIMIT 10
    """)).mappings().all()

    for i, r in enumerate(resultados, start=1):

        print(f"\n{'-' * 100}")
        print(f"POSICAO: {i}")
        print("-" * 100)

        for campo, valor in r.items():
            print(f"{campo:<35}: {valor}")

print("\nAuditoria concluida. Nenhum dado foi alterado.")
