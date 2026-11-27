from sqlalchemy import text

from db import engine

CAMPOS = [
    "altitude_m",
    "declive_graus",
    "elevacao_relativa_m",
    "acumulacao_fluxo",
    "twi",
    "profundidade_depressao_m",
    "distancia_drenagem_m",
    "densidade_drenagem",
    "ocupacao_urbana_pct",
    "distancia_costa_m",
    "susceptibilidade",
]


print("=" * 95)
print("DIAGNOSTICO DA INTEGRACAO DOS FACTORES GEOESPACIAIS")
print("=" * 95)

with engine.connect() as conn:

    total = conn.execute(
        text("SELECT COUNT(*) FROM celulas")
    ).scalar_one()

    print(f"\nTotal de celulas: {total}\n")

    for campo in CAMPOS:

        query = text(f"""
            SELECT
                COUNT(*) AS total,
                COUNT({campo}) AS preenchidos,
                COUNT(*) - COUNT({campo}) AS nulos,
                MIN({campo}) AS minimo,
                MAX({campo}) AS maximo
            FROM celulas
        """)

        resultado = conn.execute(query).mappings().one()

        preenchidos = resultado["preenchidos"]
        nulos = resultado["nulos"]

        percentagem = (
            preenchidos / total * 100
            if total else 0
        )

        print("-" * 95)
        print(f"Campo: {campo}")
        print(f"Preenchidos: {preenchidos}")
        print(f"Nulos: {nulos}")
        print(f"Cobertura: {percentagem:.2f}%")
        print(f"Mínimo: {resultado['minimo']}")
        print(f"Máximo: {resultado['maximo']}")

print("\nDiagnostico concluido. Nenhum dado foi alterado.")
