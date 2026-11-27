import argparse
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from sqlalchemy import text

from db import engine

# ============================================================
# CONFIGURACAO
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

RASTER_CONTINUO = (
    ROOT
    / "data/processed/susceptibilidade/"
    / "susceptibilidade_continua.tif"
)

RASTER_CLASSES = (
    ROOT
    / "data/processed/susceptibilidade/"
    / "susceptibilidade_classes.tif"
)

# Classes utilizadas no calculo original
def classificar_susceptibilidade(valor):
    if valor < 0.25:
        return 1
    elif valor < 0.50:
        return 2
    elif valor < 0.75:
        return 3
    return 4


# ============================================================
# ARGUMENTOS
# ============================================================

parser = argparse.ArgumentParser(
    description="Integra susceptibilidade raster na MariaDB."
)

parser.add_argument(
    "--aplicar",
    action="store_true",
    help="Executa a actualizacao na MariaDB."
)

parser.add_argument(
    "--force",
    action="store_true",
    help="Permite substituir valores ja existentes."
)

args = parser.parse_args()

if args.force and not args.aplicar:
    parser.error("--force requer também --aplicar")


# ============================================================
# VALIDAR FICHEIROS
# ============================================================

print("=" * 75)
print("INTEGRACAO DA SUSCEPTIBILIDADE - LUANDA")
print("=" * 75)

for caminho in [RASTER_CONTINUO, RASTER_CLASSES]:

    if not caminho.exists():
        raise FileNotFoundError(
            f"Raster nao encontrado: {caminho}"
        )

print("\nRasters encontrados.")


# ============================================================
# 1. LER CELULAS DA BASE DE DADOS
# ============================================================

with engine.connect() as conn:

    celulas = conn.execute(text("""
        SELECT
            id,
            latitude,
            longitude,
            susceptibilidade
        FROM celulas
        ORDER BY id
    """)).mappings().all()

if not celulas:
    raise RuntimeError("A tabela celulas esta vazia.")

print("\nCelulas lidas:", len(celulas))


# ============================================================
# 2. PREPARAR TRANSFORMACAO DE COORDENADAS
# ============================================================

with rasterio.open(RASTER_CONTINUO) as src:

    crs_raster = src.crs

    if crs_raster is None:
        raise RuntimeError("O raster continuo nao possui CRS.")

    transformer = Transformer.from_crs(
        "EPSG:4326",
        crs_raster,
        always_xy=True
    )

    coordenadas_geograficas = [
        (
            float(celula["longitude"]),
            float(celula["latitude"])
        )
        for celula in celulas
    ]

    coordenadas_raster = [
        transformer.transform(lon, lat)
        for lon, lat in coordenadas_geograficas
    ]

    amostras_continuas = list(
        src.sample(
            coordenadas_raster,
            indexes=1,
            masked=True
        )
    )

    valores_continuos = []

    for amostra in amostras_continuas:

        valor = amostra[0]

        if np.ma.is_masked(valor):
            valores_continuos.append(None)
            continue

        valor = float(valor)

        if not np.isfinite(valor):
            valores_continuos.append(None)
            continue

        if valor < 0 or valor > 1:
            raise ValueError(
                f"Valor de susceptibilidade fora de 0-1: {valor}"
            )

        valores_continuos.append(valor)


# ============================================================
# 3. VALIDAR CLASSES DO RASTER
# ============================================================

with rasterio.open(RASTER_CLASSES) as src:

    if src.crs != crs_raster:
        raise RuntimeError(
            "Os rasters continuo e de classes possuem CRS diferentes."
        )

    amostras_classes = list(
        src.sample(
            coordenadas_raster,
            indexes=1,
            masked=True
        )
    )

    valores_classes = []

    for amostra in amostras_classes:

        valor = amostra[0]

        if np.ma.is_masked(valor):
            valores_classes.append(None)
            continue

        valor = int(round(float(valor)))

        if valor not in (1, 2, 3, 4):
            valores_classes.append(None)
        else:
            valores_classes.append(valor)


# ============================================================
# 4. CONSTRUIR RESULTADOS
# ============================================================

resultados = []

for celula, continuo, classe_raster in zip(
    celulas,
    valores_continuos,
    valores_classes
):

    if continuo is None:

        resultados.append({
            "id": celula["id"],
            "valor": None,
            "classe": None,
            "estado": "NODATA"
        })

        continue

    classe_calculada = classificar_susceptibilidade(
        continuo
    )

    if classe_raster is None:
        raise RuntimeError(
            f"Celula {celula['id']}: "
            "valor continuo valido, mas classe NoData."
        )

    if classe_calculada != classe_raster:
        raise RuntimeError(
            f"Inconsistencia na celula {celula['id']}: "
            f"classe calculada={classe_calculada}, "
            f"classe raster={classe_raster}"
        )

    resultados.append({
        "id": celula["id"],
        "valor": round(continuo, 6),
        "classe": classe_raster,
        "estado": "VALIDO"
    })


# ============================================================
# 5. DIAGNOSTICO
# ============================================================

validos = [
    r for r in resultados
    if r["estado"] == "VALIDO"
]

nodata = [
    r for r in resultados
    if r["estado"] == "NODATA"
]

valores = [
    r["valor"] for r in validos
]

print("\n" + "=" * 75)
print("RESULTADO DA AMOSTRAGEM ESPACIAL")
print("=" * 75)

print("Total de celulas:", len(resultados))
print("Valores validos:", len(validos))
print("Pontos NoData:", len(nodata))

if valores:

    print("Susceptibilidade minima:", min(valores))
    print("Susceptibilidade maxima:", max(valores))
    print("Susceptibilidade media:", round(
        sum(valores) / len(valores), 6
    ))

print("\nDISTRIBUICAO DAS CLASSES")

for classe in (1, 2, 3, 4):

    quantidade = sum(
        r["classe"] == classe for r in validos
    )

    nomes = {
        1: "Baixa",
        2: "Moderada",
        3: "Alta",
        4: "Muito alta"
    }

    print(
        f"Classe {classe} - {nomes[classe]}: {quantidade}"
    )

print("\nAMOSTRA DAS CELULAS")

for resultado in resultados[:10]:

    print(resultado)


# ============================================================
# 6. IDENTIFICAR REGISTOS QUE PODEM SER ACTUALIZADOS
# ============================================================

ids_validos = [r["id"] for r in validos]

with engine.connect() as conn:

    estado_bd = conn.execute(text("""
        SELECT
            COUNT(*) AS total,
            SUM(susceptibilidade IS NULL) AS nulos,
            SUM(susceptibilidade IS NOT NULL) AS preenchidos
        FROM celulas
    """)).mappings().one()

print("\nESTADO ACTUAL DA BASE DE DADOS")

print("Total:", estado_bd["total"])
print("Nulos:", estado_bd["nulos"])
print("Preenchidos:", estado_bd["preenchidos"])

if not args.aplicar:

    print("\nMODO DIAGNOSTICO")
    print("Nenhum registo foi alterado.")
    print("\nPara aplicar a integracao:")
    print("python src/integrar_susceptibilidade.py --aplicar")

    raise SystemExit(0)


# ============================================================
# 7. ACTUALIZAR A BASE DE DADOS
# ============================================================

if args.force:

    print("\nMODO FORCE: valores existentes podem ser substituidos.")

else:

    print("\nModo seguro: apenas valores NULL serao preenchidos.")


if not validos:

    raise RuntimeError(
        "Nenhuma celula possui susceptibilidade valida."
    )


comando = text("""
    UPDATE celulas
    SET
        susceptibilidade = :valor,
        actualizado_em = CURRENT_TIMESTAMP
    WHERE id = :id
      AND (
          susceptibilidade IS NULL
          OR :force = 1
      )
""")


parametros = [
    {
        "id": r["id"],
        "valor": r["valor"],
        "force": 1 if args.force else 0
    }
    for r in validos
]

with engine.begin() as conn:

    conn.execute(comando, parametros)


# ============================================================
# 8. VALIDACAO FINAL
# ============================================================

with engine.connect() as conn:

    verificacao = conn.execute(text("""
        SELECT
            COUNT(*) AS total,
            SUM(susceptibilidade IS NULL) AS nulos,
            SUM(susceptibilidade IS NOT NULL) AS preenchidos,
            MIN(susceptibilidade) AS minimo,
            MAX(susceptibilidade) AS maximo,
            AVG(susceptibilidade) AS media
        FROM celulas
    """)).mappings().one()

print("\n" + "=" * 75)
print("VALIDACAO FINAL DA MARIA DB")
print("=" * 75)

print("Total:", verificacao["total"])
print("Nulos:", verificacao["nulos"])
print("Preenchidos:", verificacao["preenchidos"])
print("Minimo:", verificacao["minimo"])
print("Maximo:", verificacao["maximo"])
print("Media:", verificacao["media"])

print("\nINTEGRACAO CONCLUIDA.")
print("=" * 75)

