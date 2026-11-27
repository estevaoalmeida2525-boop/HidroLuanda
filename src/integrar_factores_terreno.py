import argparse
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from sqlalchemy import text

from db import engine

# ============================================================
# CONFIGURACAO DOS RASTERS
# ============================================================

RASTERS = {
    "declive_graus": Path(
        "data/processed/hidrologia/declive/"
        "declive_dem_condicionado.tif"
    ),
    "elevacao_relativa_m": Path(
        "data/processed/topografia/"
        "elevacao_relativa_m.tif"
    ),
    "acumulacao_fluxo": Path(
        "data/processed/hidrologia/acumulacao_fluxo/"
        "acumulacao_fluxo_d8.tif"
    ),
    "twi": Path(
        "data/processed/hidrologia/twi/"
        "twi_d8.tif"
    ),
}


# ============================================================
# ARGUMENTOS
# ============================================================

parser = argparse.ArgumentParser(
    description="Integra factores topograficos na tabela celulas."
)

parser.add_argument(
    "--aplicar",
    action="store_true",
    help="Grava os valores na base de dados."
)

args = parser.parse_args()


# ============================================================
# CARREGAR CELULAS
# ============================================================

print("=" * 95)
print("INTEGRACAO DOS FACTORES TOPOGRAFICOS E HIDROLOGICOS")
print("=" * 95)

with engine.connect() as conn:
    celulas = conn.execute(
        text("""
            SELECT
                id,
                latitude,
                longitude,
                declive_graus,
                elevacao_relativa_m,
                acumulacao_fluxo,
                twi
            FROM celulas
            ORDER BY id
        """)
    ).mappings().all()

if not celulas:
    raise RuntimeError("A tabela celulas nao contem registos.")

print(f"\nCelulas carregadas: {len(celulas)}")


# ============================================================
# VALIDAR OS RASTERS
# ============================================================

for campo, caminho in RASTERS.items():

    if not caminho.exists():
        raise FileNotFoundError(
            f"Raster nao encontrado para {campo}: {caminho}"
        )

    print(f"\nRaster: {campo}")
    print(f"Ficheiro: {caminho}")

    with rasterio.open(caminho) as src:

        if src.count < 1:
            raise RuntimeError(
                f"O raster {caminho} nao possui bandas."
            )

        if src.crs is None:
            raise RuntimeError(
                f"O raster {caminho} nao possui CRS definido."
            )

        print(f"CRS: {src.crs}")
        print(f"Resolucao: {src.res}")
        print(f"Dimensoes: {src.width} x {src.height}")
        print(f"NoData: {src.nodata}")


# ============================================================
# AMOSTRAGEM DOS RASTERS
# ============================================================

resultados = {}

for campo, caminho in RASTERS.items():

    print("\n" + "-" * 95)
    print(f"PROCESSANDO: {campo}")
    print("-" * 95)

    with rasterio.open(caminho) as src:

        transformador = Transformer.from_crs(
            "EPSG:4326",
            src.crs,
            always_xy=True
        )

        coordenadas = []

        for celula in celulas:

            longitude = celula["longitude"]
            latitude = celula["latitude"]

            if longitude is None or latitude is None:
                coordenadas.append(None)
                continue

            x, y = transformador.transform(
                float(longitude),
                float(latitude)
            )

            coordenadas.append((x, y))

        coordenadas_validas = [
            coord if coord is not None else (float("nan"), float("nan"))
            for coord in coordenadas
        ]

        amostras = src.sample(
            coordenadas_validas,
            masked=True
        )

        valores = {}
        valores_validos = []

        for celula, amostra in zip(celulas, amostras):

            valor = amostra[0]

            if np.ma.is_masked(valor):
                continue

            valor = float(valor)

            if not np.isfinite(valor):
                continue

            if src.nodata is not None and np.isclose(
                valor,
                src.nodata,
                equal_nan=True
            ):
                continue

            valores[celula["id"]] = valor
            valores_validos.append(valor)

        resultados[campo] = valores

        total_validos = len(valores)
        total_nulos = len(celulas) - total_validos

        print(f"Celulas validas: {total_validos}")
        print(f"Celulas sem valor: {total_nulos}")

        if valores_validos:
            print(f"Minimo: {min(valores_validos):.6f}")
            print(f"Maximo: {max(valores_validos):.6f}")
            print(f"Media: {np.mean(valores_validos):.6f}")


# ============================================================
# PREPARAR ACTUALIZACOES
# ============================================================

print("\n" + "=" * 95)
print("RESUMO DAS ACTUALIZACOES")
print("=" * 95)

actualizacoes = {}

for campo, valores in resultados.items():

    existentes = sum(
        1
        for celula in celulas
        if celula[campo] is not None
    )

    pendentes = [
        {"id": celula["id"], "valor": valores[celula["id"]]}
        for celula in celulas
        if celula[campo] is None
        and celula["id"] in valores
    ]

    actualizacoes[campo] = pendentes

    print(f"\nCampo: {campo}")
    print(f"Valores ja existentes: {existentes}")
    print(f"Novos valores validos: {len(pendentes)}")
    print(f"Sem valor raster valido: {len(celulas) - len(valores)}")


# ============================================================
# GRAVAR NA BASE DE DADOS
# ============================================================

if args.aplicar:

    print("\nA aplicar actualizacoes...")

    total_actualizado = 0

    with engine.begin() as conn:

        for campo, pendentes in actualizacoes.items():

            if not pendentes:
                continue

            query = text(f"""
                UPDATE celulas
                SET
                    {campo} = :valor,
                    actualizado_em = CURRENT_TIMESTAMP
                WHERE
                    id = :id
                    AND {campo} IS NULL
            """)

            resultado = conn.execute(
                query,
                pendentes
            )

            quantidade = resultado.rowcount

            total_actualizado += quantidade

            print(
                f"{campo}: {quantidade} registos actualizados."
            )

    print("\n" + "=" * 95)
    print("INTEGRACAO CONCLUIDA")
    print("=" * 95)
    print(f"Total de campos actualizados: {total_actualizado}")

else:

    print("\n" + "=" * 95)
    print("MODO DE SIMULACAO")
    print("=" * 95)
    print("Nenhum dado foi alterado.")
    print("Para gravar, executa o script com --aplicar.")
