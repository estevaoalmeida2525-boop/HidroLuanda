from sqlalchemy import text
from db import engine

print("=" * 90)
print("ETAPA 07 - DIAGNOSTICO DOS LIMIARES E DAS PREVISOES")
print("=" * 90)

with engine.connect() as conn:

    # 1. Valores dos limiares historicos
    print("\n1. LIMIARES HISTORICOS")

    limiares = conn.execute(text("""
        SELECT
            periodo_horas,
            percentil_90,
            percentil_95,
            percentil_99,
            dias_amostrados,
            data_inicio,
            data_fim
        FROM limiares_chuva
        ORDER BY periodo_horas
    """)).mappings().all()

    for l in limiares:
        print(dict(l))

    # 2. Cobertura das previsoes nas celulas com susceptibilidade
    print("\n2. COBERTURA DAS PREVISOES")

    cobertura = conn.execute(text("""
        SELECT
            COUNT(*) AS total_pares,
            COUNT(DISTINCT c.id) AS total_celulas,
            COUNT(DISTINCT p.data_previsao) AS total_dias,
            SUM(p.id IS NOT NULL) AS previsoes_encontradas,
            SUM(p.precipitacao_mm IS NULL) AS chuva_diaria_nula,
            SUM(p.precipitacao_max_horaria_mm IS NULL) AS max_horaria_nula,
            SUM(p.chuva_antecedente_3d_mm IS NULL) AS antecedente_3d_nula,
            SUM(p.chuva_antecedente_7d_mm IS NULL) AS antecedente_7d_nula,
            SUM(p.chuva_antecedente_14d_mm IS NULL) AS antecedente_14d_nula
        FROM celulas c
        CROSS JOIN (
            SELECT DISTINCT data_previsao
            FROM previsao_chuva
        ) d
        LEFT JOIN previsao_chuva p
            ON p.celula_id = c.id
            AND p.data_previsao = d.data_previsao
        WHERE c.susceptibilidade IS NOT NULL
    """)).mappings().first()

    print(dict(cobertura))

    # 3. Cobertura por dia
    print("\n3. PREVISOES POR DIA NAS CELULAS VALIDAS")

    por_dia = conn.execute(text("""
        SELECT
            p.data_previsao,
            COUNT(*) AS total_registos,
            COUNT(DISTINCT p.celula_id) AS celulas,
            SUM(p.precipitacao_mm IS NULL) AS chuva_nula,
            SUM(p.precipitacao_max_horaria_mm IS NULL) AS max_horaria_nula,
            SUM(p.chuva_antecedente_3d_mm IS NULL) AS antecedente_3d_nula,
            SUM(p.chuva_antecedente_7d_mm IS NULL) AS antecedente_7d_nula
        FROM previsao_chuva p
        INNER JOIN celulas c
            ON c.id = p.celula_id
        WHERE c.susceptibilidade IS NOT NULL
        GROUP BY p.data_previsao
        ORDER BY p.data_previsao
    """)).mappings().all()

    for linha in por_dia:
        print(dict(linha))

    # 4. Duplicados nas previsoes
    print("\n4. DUPLICADOS")

    duplicados = conn.execute(text("""
        SELECT COUNT(*) AS grupos_duplicados
        FROM (
            SELECT celula_id, data_previsao
            FROM previsao_chuva
            GROUP BY celula_id, data_previsao
            HAVING COUNT(*) > 1
        ) x
    """)).scalar()

    print("Grupos duplicados:", duplicados)

print("\nDiagnostico concluido. Nenhum dado foi alterado.")
