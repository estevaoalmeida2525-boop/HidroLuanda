from sqlalchemy import text
from db import engine

with engine.connect() as conn:

    print("=" * 80)
    print("VALIDACAO DA ETAPA 07")
    print("=" * 80)

    total = conn.execute(text("""
        SELECT COUNT(*)
        FROM risco_diario
    """)).scalar()

    print("\nTotal de registos:", total)

    por_dia = conn.execute(text("""
        SELECT
            data_risco,
            COUNT(*) AS total,
            ROUND(AVG(perigo), 6) AS perigo_medio,
            ROUND(AVG(risco), 6) AS risco_medio,
            ROUND(MAX(risco), 6) AS risco_maximo
        FROM risco_diario
        GROUP BY data_risco
        ORDER BY data_risco
    """)).mappings().all()

    print("\nRESULTADOS POR DIA")

    for r in por_dia:
        print(dict(r))

    classes = conn.execute(text("""
        SELECT
            nivel_risco,
            COUNT(*) AS quantidade
        FROM risco_diario
        GROUP BY nivel_risco
        ORDER BY nivel_risco
    """)).mappings().all()

    print("\nDISTRIBUICAO POR CLASSE")

    for r in classes:
        print(dict(r))

    integridade = conn.execute(text("""
        SELECT
            COUNT(*) AS total,
            SUM(risco < 0 OR risco > 1) AS risco_invalido,
            SUM(perigo < 0 OR perigo > 1) AS perigo_invalido,
            SUM(susceptibilidade < 0 OR susceptibilidade > 1)
                AS susceptibilidade_invalida
        FROM risco_diario
    """)).mappings().first()

    print("\nINTEGRIDADE:")
    print(dict(integridade))

