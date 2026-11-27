from sqlalchemy import text
from db import engine

campos = [
    "declive_graus",
    "elevacao_relativa_m",
    "acumulacao_fluxo",
    "twi",
]

print("=" * 85)
print("VALIDACAO DA INTEGRACAO DOS FACTORES")
print("=" * 85)

with engine.connect() as conn:

    total = conn.execute(
        text("SELECT COUNT(*) FROM celulas")
    ).scalar_one()

    print(f"\nTotal de celulas: {total}")

    for campo in campos:

        resultado = conn.execute(
            text(f"""
                SELECT
                    COUNT({campo}) AS preenchidos,
                    COUNT(*) - COUNT({campo}) AS nulos,
                    MIN({campo}) AS minimo,
                    MAX({campo}) AS maximo,
                    AVG({campo}) AS media
                FROM celulas
            """)
        ).mappings().one()

        print("\n" + "-" * 85)
        print(f"Campo: {campo}")
        print(f"Preenchidos: {resultado['preenchidos']}")
        print(f"Nulos: {resultado['nulos']}")
        print(f"Minimo: {resultado['minimo']}")
        print(f"Maximo: {resultado['maximo']}")
        print(f"Media: {resultado['media']}")

    total_susceptibilidade = conn.execute(
        text("""
            SELECT COUNT(*)
            FROM celulas
            WHERE susceptibilidade IS NOT NULL
        """)
    ).scalar_one()

    total_risco = conn.execute(
        text("SELECT COUNT(*) FROM risco_diario")
    ).scalar_one()

    print("\n" + "=" * 85)
    print("INTEGRIDADE DOS RESULTADOS ANTERIORES")
    print("=" * 85)
    print(f"Celulas com susceptibilidade: {total_susceptibilidade}")
    print(f"Registos de risco diario: {total_risco}")

print("\nValidacao concluida. Nenhum dado foi alterado.")
