from pathlib import Path
import json
from collections import Counter

import numpy as np
import rasterio

from pyproj import CRS, Transformer
from shapely.geometry import shape, Point
from shapely.ops import transform as shapely_transform

from sqlalchemy import text
from db import engine


# ============================================================
# 1. CONFIGURACAO
# ============================================================

MASCARA = Path(
    "data/processed/hidrologia/preparacao/"
    "mascara_terrestre.tif"
)

DEM = Path(
    "data/processed/dem/dem_luanda_utm33s.tif"
)

GEOJSON = Path(
    "data/processed/diagnostico/"
    "poligonos_costeiros_analisados.geojson"
)

JANELA = 11


# ============================================================
# 2. CARREGAR POLIGONOS
# ============================================================

print("=" * 90)
print("AUDITORIA DA MASCARA TERRESTRE")
print("=" * 90)

with open(GEOJSON, "r", encoding="utf-8") as f:
    geojson = json.load(f)

crs_info = geojson.get("crs")

if crs_info:
    crs_nome = crs_info.get("properties", {}).get("name")
    crs_poligonos = CRS.from_user_input(crs_nome)
else:
    crs_poligonos = CRS.from_epsg(4326)

print("\nCRS dos poligonos:", crs_poligonos)
print("Numero de features:", len(geojson["features"]))

contador_tipos = Counter()
poligonos = []

for i, feature in enumerate(geojson["features"]):

    geom = shape(feature["geometry"])
    props = feature.get("properties", {})

    contador_tipos[geom.geom_type] += 1

    poligonos.append({
        "indice": i,
        "id": feature.get("id"),
        "properties": props,
        "geometry": geom
    })

    print("\nFeature:", i)
    print("ID:", feature.get("id"))
    print("Tipo:", geom.geom_type)
    print("Propriedades:", props)
    print("Area geometrica:", geom.area)

print("\nTipos de geometria:", dict(contador_tipos))


# ============================================================
# 3. LER CELULAS DA BD
# ============================================================

with engine.connect() as conn:

    celulas = conn.execute(text("""
        SELECT id, latitude, longitude
        FROM celulas
        ORDER BY id
    """)).mappings().all()


# ============================================================
# 4. PREPARAR TRANSFORMACOES
# ============================================================

with rasterio.open(MASCARA) as mascara, \
     rasterio.open(DEM) as dem:

    transformer_raster = Transformer.from_crs(
        "EPSG:4326",
        mascara.crs,
        always_xy=True
    )

    transformer_poligonos = Transformer.from_crs(
        "EPSG:4326",
        crs_poligonos,
        always_xy=True
    )

    # Transformar poligonos para o CRS do raster.
    poligonos_raster = []

    for item in poligonos:

        geometria = shapely_transform(
            transformer_poligonos.transform,
            item["geometry"]
        )

        poligonos_raster.append({
            **item,
            "geometry_raster": geometria
        })

    print("\n" + "=" * 90)
    print("RESUMO DA MASCARA")
    print("=" * 90)

    print("CRS:", mascara.crs)
    print("Dimensoes:", mascara.width, "x", mascara.height)
    print("Resolucao:", mascara.res)
    print("NoData:", mascara.nodata)

    # ========================================================
    # 5. IDENTIFICAR CELULAS CLASSIFICADAS COMO AGUA
    # ========================================================

    excluidas = []

    for celula in celulas:

        lon = float(celula["longitude"])
        lat = float(celula["latitude"])

        x, y = transformer_raster.transform(lon, lat)

        valor_mascara = next(
            mascara.sample([(x, y)], masked=True)
        )[0]

        valor_dem = next(
            dem.sample([(x, y)], masked=True)
        )[0]

        if (
            not np.ma.is_masked(valor_mascara)
            and float(valor_mascara) == 0.0
        ):

            altitude = (
                None
                if np.ma.is_masked(valor_dem)
                else float(valor_dem)
            )

            ponto = Point(x, y)

            correspondencias = []

            for item in poligonos_raster:

                if item["geometry_raster"].covers(ponto):

                    correspondencias.append({
                        "indice": item["indice"],
                        "id": item["id"],
                        "properties": item["properties"]
                    })

            row, col = mascara.index(x, y)

            inicio_row = max(0, row - JANELA // 2)
            fim_row = min(
                mascara.height,
                row + JANELA // 2 + 1
            )

            inicio_col = max(0, col - JANELA // 2)
            fim_col = min(
                mascara.width,
                col + JANELA // 2 + 1
            )

            janela = mascara.read(
                1,
                window=(
                    (inicio_row, fim_row),
                    (inicio_col, fim_col)
                ),
                masked=True
            )

            valores = np.asarray(janela.compressed())

            distribuicao = Counter(
                np.round(valores, 6).tolist()
            )

            excluidas.append({
                "id": celula["id"],
                "latitude": lat,
                "longitude": lon,
                "altitude": altitude,
                "linha": row,
                "coluna": col,
                "janela": dict(distribuicao),
                "poligonos": correspondencias
            })


    # ========================================================
    # 6. ESTATISTICAS DAS CELULAS EXCLUIDAS
    # ========================================================

    print("\n" + "=" * 90)
    print("CELULAS CLASSIFICADAS COMO AGUA")
    print("=" * 90)

    print("Total:", len(excluidas))

    altitudes = [
        item["altitude"]
        for item in excluidas
        if item["altitude"] is not None
    ]

    if altitudes:

        print("DEM valido:", len(altitudes))
        print("Altitude minima:", min(altitudes))
        print("Altitude maxima:", max(altitudes))
        print("Altitude media:", np.mean(altitudes))

    # ========================================================
    # 7. DISTRIBUICAO DA VIZINHANCA
    # ========================================================

    print("\n" + "=" * 90)
    print("DISTRIBUICAO DA MASCARA NA VIZINHANCA")
    print("=" * 90)

    assinaturas = Counter()

    for item in excluidas:

        dist = item["janela"]

        agua = dist.get(0.0, 0)
        terra = dist.get(1.0, 0)

        assinatura = (
            "MAIORIA_AGUA" if agua > terra
            else "MAIORIA_TERRA" if terra > agua
            else "EMPATE"
        )

        assinaturas[assinatura] += 1

    for nome, quantidade in assinaturas.items():

        print(f"{nome}: {quantidade}")

    # ========================================================
    # 8. PRIMEIRAS 60 CELULAS EXCLUIDAS
    # ========================================================

    print("\n" + "=" * 90)
    print("AMOSTRA DE CELULAS EXCLUIDAS")
    print("=" * 90)

    for item in excluidas[:60]:

        print(
            f"\nID={item['id']} | "
            f"Lat={item['latitude']:.7f} | "
            f"Lon={item['longitude']:.7f} | "
            f"Altitude={item['altitude']} | "
            f"Pixel=({item['linha']},{item['coluna']})"
        )

        print("Vizinhança:", item["janela"])
        print("Poligonos que contem o ponto:", item["poligonos"])

    # ========================================================
    # 9. CELULAS TERRESTRES PARA COMPARACAO
    # ========================================================

    print("\n" + "=" * 90)
    print("AMOSTRA DE CELULAS CLASSIFICADAS COMO TERRA")
    print("=" * 90)

    contador = 0

    for celula in celulas:

        lon = float(celula["longitude"])
        lat = float(celula["latitude"])

        x, y = transformer_raster.transform(lon, lat)

        valor = next(
            mascara.sample([(x, y)], masked=True)
        )[0]

        if np.ma.is_masked(valor) or float(valor) != 1.0:
            continue

        altitude = next(
            dem.sample([(x, y)], masked=True)
        )[0]

        ponto = Point(x, y)

        correspondencias = [
            {
                "indice": item["indice"],
                "id": item["id"],
                "properties": item["properties"]
            }
            for item in poligonos_raster
            if item["geometry_raster"].covers(ponto)
        ]

        altitude_valida = (
            None if np.ma.is_masked(altitude)
            else float(altitude)
        )

        print(
            f"ID={celula['id']} | "
            f"Lat={lat:.7f} | "
            f"Lon={lon:.7f} | "
            f"Altitude={altitude_valida} | "
            f"Poligonos={correspondencias}"
        )

        contador += 1

        if contador >= 15:
            break


print("\n" + "=" * 90)
print("AUDITORIA CONCLUIDA")
print("Nenhum ficheiro ou registo foi alterado.")
print("=" * 90)

