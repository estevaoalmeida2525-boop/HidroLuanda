from sqlalchemy import inspect, text
from db import engine

inspector = inspect(engine)

tabelas = [
    "celulas",
    "limiares_chuva",
    "previsao_chuva",
    "risco_diario",
]

print("=" * 90)
print("ETAPA 07 - INSPECCAO DA ESTRUTURA DA BASE DE DADOS")
print("=" * 90)

for tabela in tabelas:
    print(f"\n{'=' * 90}")
    print(f"TABELA: {tabela}")
    print("=" * 90)

    if not inspector.has_table(tabela):
        print("TABELA NÃO ENCONTRADA!")
        continue

    for coluna in inspector.get_columns(tabela):
        print(
            f"{coluna['name']:<40} "
            f"{str(coluna['type']):<25} "
            f"nullable={coluna['nullable']}"
        )

    print("\nCHAVES PRIMÁRIAS:")
    print(inspector.get_pk_constraint(tabela))

    print("\nCHAVES ESTRANGEIRAS:")
    print(inspector.get_foreign_keys(tabela))


print("\n" + "=" * 90)
print("RESUMO DOS DADOS")
print("=" * 90)

consultas = {
    "Células": """
        SELECT
            COUNT(*) AS total,
            SUM(susceptibilidade IS NOT NULL) AS com_susceptibilidade,
            SUM(susceptibilidade IS NULL) AS sem_susceptibilidade
        FROM celulas
    """,

    "Previsões": """
        SELECT
            COUNT(*) AS total,
            COUNT(DISTINCT celula_id) AS celulas,
            MIN(data_previsao) AS primeira_data,
            MAX(data_previsao) AS ultima_data
        FROM previsao_chuva
    """,

    "Limiares": """
        SELECT COUNT(*) AS total
        FROM limiares_chuva
    """,

    "Risco existente": """
        SELECT COUNT(*) AS total
        FROM risco_diario
    """
}

with engine.connect() as conn:
    for nome, sql in consultas.items():
        print(f"\n{nome}:")
        try:
            resultado = conn.execute(text(sql)).mappings().first()
            print(dict(resultado))
        except Exception as erro:
            print("Não foi possível executar:", erro)

