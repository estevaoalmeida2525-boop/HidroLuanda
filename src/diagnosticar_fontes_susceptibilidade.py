from pathlib import Path
from collections import Counter

import numpy as np
import rasterio
from pyproj import Transformer
from sqlalchemy import text

from db import engine


# ============================================================
# CONFIGURACAO
# ============================================================

FONTES = {
    "TWI_D8": Path(
        "data/processed/hidrologia/twi/twi_d8.tif"
    ),
    "ELEVACAO_RELATIVA": Path(
        "data/processed/topografia/elevacao_relativa_m.tif"
    ),
    "DECLIVE_CONDICIONADO": Path(
        "data/processed/hidrologia/declive/"
        "declive_dem_condicionado.tif"
    ),
    "ACUMULACAO_D8": Path(
        "data/processed/hidrologia/acumulacao_fluxo/"
        "acumulacao_fluxo_d8.tif"
    ),
}


print("=" * 85)
print("DIAGNOSTICO INDIVIDUAL DAS FONTES DE SUSCEPTIBILIDADE")
print("=" * 85)


# ============================================================
# 1. VALIDAR FICHEIROS
# ============================================================

for nome, caminho in FONTES.items():

    if not caminho.exists():
        raise FileNotFoundError(
            f"Fonte nao encontrada: {nome} -> {caminho}"
        )


# ============================================================
# 2. LER CELULAS DA BD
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


print("\nCelulas:", len(celulas))


# ============================================================
# 3. PREPARAR COORDENADAS
# ============================================================

longitudes = [
    float(c["longitude"]) for c in celulas
]

latitudes = [
    float(c["latitude"]) for c in celulas
]

resultados = {
    c["id"]: {
        "id": c["id"],
        "latitude": float(c["latitude"]),
        "longitude": float(c["longitude"]),
        "susceptibilidade_bd": (
            float(c["susceptibilidade"])
            if c["susceptibilidade"] is not None
            else None
        ),
        "fontes": {}
    }
    for c in celulas
}


# ============================================================
# 4. AMOSTRAR CADA FONTE
# ============================================================

crs_referencia = None

for nome, caminho in FONTES.items():

    print("\n" + "-" * 85)
    print("FONTE:", nome)
    print("Ficheiro:", caminho)

    with rasterio.open(caminho) as src:

        print("CRS:", src.crs)
        print("NoData:", src.nodata)
        print("Dimensoes:", src.width, "x", src.height)
        print("Resolucao:", src.res)

        if crs_referencia is None:
            crs_referencia = src.crs

        elif src.crs != crs_referencia:
            raise RuntimeError(
                f"CRS diferente na fonte {nome}: {src.crs}"
            )

        transformer = Transformer.from_crs(
            "EPSG:4326",
            src.crs,
            always_xy=True
        )

        coordenadas = [
            transformer.transform(lon, lat)
            for lon, lat in zip(longitudes, latitudes)
        ]

        amostras = list(
            src.sample(
                coordenadas,
                indexes=1,
                masked=True
            )
        )

        validos = 0
        nodata = 0
        fora = 0

        for celula, coordenada, amostra in zip(
            celulas,
            coordenadas,
            amostras
        ):

            x, y = coordenada

            dentro = (
                src.bounds.left <= x <= src.bounds.right
                and src.bounds.bottom <= y <= src.bounds.top
            )

            valor = amostra[0]

            valido = (
                dentro
                and not np.ma.is_masked(valor)
                and np.isfinite(float(valor))
            )

            if not dentro:
                estado = "FORA"
                fora += 1
                valor_final = None

            elif not valido:
                estado = "NODATA"
                nodata += 1
                valor_final = None

            else:
                estado = "VALIDO"
                validos += 1
                valor_final = float(valor)

            resultados[celula["id"]]["fontes"][nome] = {
                "estado": estado,
                "valor": valor_final
            }

        print("Pontos validos:", validos)
        print("Pontos NoData:", nodata)
        print("Pontos fora:", fora)


# ============================================================
# 5. COMBINACOES DE VALIDADE
# ============================================================

print("\n" + "=" * 85)
print("COMBINACOES DE VALIDADE")
print("=" * 85)

combinacoes = Counter()

for item in resultados.values():

    assinatura = tuple(
        item["fontes"][nome]["estado"] == "VALIDO"
        for nome in FONTES
    )

    combinacoes[assinatura] += 1


for assinatura, quantidade in combinacoes.most_common():

    estados = [
        nome if valido else f"{nome}=NODATA"
        for nome, valido in zip(FONTES, assinatura)
    ]

    print(
        " | ".join(estados),
        "=>",
        quantidade,
        "celulas"
    )


# ============================================================
# 6. CONTAR AUSENCIA POR FONTE
# ============================================================

print("\n" + "=" * 85)
print("CELULAS EXCLUIDAS POR FONTE")
print("=" * 85)

for nome in FONTES:

    quantidade = sum(
        item["fontes"][nome]["estado"] != "VALIDO"
        for item in resultados.values()
    )

    print(
        f"{nome:<25}: {quantidade:>5} sem valor valido"
    )


# ============================================================
# 7. ANALISAR CELULAS COM TODAS AS FONTES VALIDAS
# ============================================================

todas_validas = []

for item in resultados.values():

    if all(
        item["fontes"][nome]["estado"] == "VALIDO"
        for nome in FONTES
    ):
        todas_validas.append(item)


print("\nCelulas com as quatro fontes validas:", len(todas_validas))


# ============================================================
# 8. MOSTRAR AS PRIMEIRAS CELULAS EXCLUIDAS
# ============================================================

print("\n" + "=" * 85)
print("PRIMEIRAS 20 CELULAS COM FONTES EM FALTA")
print("=" * 85)

contador = 0

for item in resultados.values():

    ausentes = [
        nome
        for nome in FONTES
        if item["fontes"][nome]["estado"] != "VALIDO"
    ]

    if not ausentes:
        continue

    print(
        f"ID={item['id']} | "
        f"Lat={item['latitude']:.7f} | "
        f"Lon={item['longitude']:.7f} | "
        f"Fontes ausentes={', '.join(ausentes)}"
    )

    contador += 1

    if contador >= 20:
        break


# ============================================================
# 9. VALIDAR CORRESPONDENCIA COM O RASTER FINAL
# ============================================================

raster_final = Path(
    "data/processed/susceptibilidade/"
    "susceptibilidade_continua.tif"
)

with rasterio.open(raster_final) as src:

    transformer = Transformer.from_crs(
        "EPSG:4326",
        src.crs,
        always_xy=True
    )

    coordenadas = [
        transformer.transform(lon, lat)
        for lon, lat in zip(longitudes, latitudes)
    ]

    amostras = list(
        src.sample(
            coordenadas,
            indexes=1,
            masked=True
        )
    )

    divergencias = 0

    for celula, amostra in zip(celulas, amostras):

        item = resultados[celula["id"]]

        valor = amostra[0]

        raster_valido = (
            not np.ma.is_masked(valor)
            and np.isfinite(float(valor))
        )

        fontes_validas = all(
            item["fontes"][nome]["estado"] == "VALIDO"
            for nome in FONTES
        )

        if raster_valido != fontes_validas:
            divergencias += 1


print("\n" + "=" * 85)
print("VALIDACAO FINAL")
print("=" * 85)

print("Celulas:", len(celulas))
print("Quatro fontes validas:", len(todas_validas))
print("Divergencias com raster final:", divergencias)

print("\nNenhum dado foi alterado na MariaDB.")
print("=" * 85)

