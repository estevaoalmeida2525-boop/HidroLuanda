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

RASTER = Path(
    "data/processed/susceptibilidade/"
    "susceptibilidade_continua.tif"
)


print("=" * 80)
print("DIAGNOSTICO ESPACIAL DOS PONTOS DE SUSCEPTIBILIDADE")
print("=" * 80)


# ============================================================
# 1. LER COORDENADAS DA BASE DE DADOS
# ============================================================

with engine.connect() as conn:

    celulas = conn.execute(text("""
        SELECT
            id,
            codigo,
            latitude,
            longitude,
            susceptibilidade
        FROM celulas
        ORDER BY id
    """)).mappings().all()


print("\nTotal de celulas:", len(celulas))


# ============================================================
# 2. ABRIR RASTER E TRANSFORMAR COORDENADAS
# ============================================================

with rasterio.open(RASTER) as src:

    transformer = Transformer.from_crs(
        "EPSG:4326",
        src.crs,
        always_xy=True
    )

    print("\nINFORMACAO DO RASTER")
    print("CRS:", src.crs)
    print("Bounds:", src.bounds)
    print("Resolucao:", src.res)
    print("Dimensoes:", src.width, "x", src.height)

    pontos = []

    for celula in celulas:

        lon = float(celula["longitude"])
        lat = float(celula["latitude"])

        x, y = transformer.transform(lon, lat)

        dentro = (
            src.bounds.left <= x <= src.bounds.right
            and src.bounds.bottom <= y <= src.bounds.top
        )

        if dentro:

            row, col = src.index(x, y)

            pixel = src.read(
                1,
                window=((row, row + 1), (col, col + 1)),
                masked=True
            )[0, 0]

            pixel_valido = (
                not np.ma.is_masked(pixel)
                and np.isfinite(float(pixel))
            )

            valor = (
                float(pixel)
                if pixel_valido
                else None
            )

        else:

            row = None
            col = None
            valor = None
            pixel_valido = False

        pontos.append({
            "id": celula["id"],
            "codigo": celula["codigo"],
            "latitude": lat,
            "longitude": lon,
            "x": x,
            "y": y,
            "dentro_raster": dentro,
            "row": row,
            "col": col,
            "pixel_valido": pixel_valido,
            "valor_raster": valor,
            "valor_bd": (
                float(celula["susceptibilidade"])
                if celula["susceptibilidade"] is not None
                else None
            )
        })


# ============================================================
# 3. CLASSIFICAR OS PONTOS
# ============================================================

fora = [
    p for p in pontos
    if not p["dentro_raster"]
]

dentro_valido = [
    p for p in pontos
    if p["dentro_raster"] and p["pixel_valido"]
]

dentro_nodata = [
    p for p in pontos
    if p["dentro_raster"] and not p["pixel_valido"]
]


print("\n" + "=" * 80)
print("COBERTURA ESPACIAL")
print("=" * 80)

print("Total:", len(pontos))
print("Fora dos limites do raster:", len(fora))
print("Dentro do raster com pixel valido:", len(dentro_valido))
print("Dentro do raster sobre NoData:", len(dentro_nodata))


# ============================================================
# 4. EXTENSAO GEOGRAFICA DOS PONTOS
# ============================================================

latitudes = [p["latitude"] for p in pontos]
longitudes = [p["longitude"] for p in pontos]

print("\nEXTENSAO DAS CELULAS")

print(
    "Latitude:",
    min(latitudes),
    "ate",
    max(latitudes)
)

print(
    "Longitude:",
    min(longitudes),
    "ate",
    max(longitudes)
)


# ============================================================
# 5. DISTRIBUICAO POR FAIXAS DE COORDENADAS
# ============================================================

print("\nDISTRIBUICAO POR FAIXAS DE LATITUDE")

faixas_lat = {}

for p in pontos:

    faixa = round(p["latitude"] * 2) / 2

    if faixa not in faixas_lat:
        faixas_lat[faixa] = {
            "total": 0,
            "validos": 0,
            "nodata": 0
        }

    faixas_lat[faixa]["total"] += 1

    if p["pixel_valido"]:
        faixas_lat[faixa]["validos"] += 1
    else:
        faixas_lat[faixa]["nodata"] += 1


for faixa in sorted(faixas_lat):

    item = faixas_lat[faixa]

    print(
        f"Latitude {faixa:>6}: "
        f"Total={item['total']:>4} | "
        f"Validos={item['validos']:>4} | "
        f"NoData={item['nodata']:>4}"
    )


# ============================================================
# 6. AMOSTRA DOS PONTOS VALIDOS
# ============================================================

print("\nPRIMEIRAS 15 CELULAS VALIDAS")

for p in dentro_valido[:15]:

    print(
        f"ID={p['id']} | "
        f"Lat={p['latitude']:.7f} | "
        f"Lon={p['longitude']:.7f} | "
        f"Pixel=({p['row']},{p['col']}) | "
        f"Valor={p['valor_raster']:.6f}"
    )


# ============================================================
# 7. AMOSTRA DOS PONTOS FORA DO RASTER
# ============================================================

print("\nPRIMEIRAS 15 CELULAS FORA DO RASTER")

for p in fora[:15]:

    print(
        f"ID={p['id']} | "
        f"Lat={p['latitude']:.7f} | "
        f"Lon={p['longitude']:.7f} | "
        f"X={p['x']:.2f} | "
        f"Y={p['y']:.2f}"
    )


# ============================================================
# 8. AMOSTRA DOS PONTOS DENTRO DO RASTER MAS NODATA
# ============================================================

print("\nPRIMEIRAS 15 CELULAS DENTRO DO RASTER MAS NODATA")

for p in dentro_nodata[:15]:

    print(
        f"ID={p['id']} | "
        f"Lat={p['latitude']:.7f} | "
        f"Lon={p['longitude']:.7f} | "
        f"Pixel=({p['row']},{p['col']})"
    )


# ============================================================
# 9. VERIFICAR CONSISTENCIA ENTRE BD E RASTER
# ============================================================

inconsistencias = [
    p for p in dentro_valido
    if p["valor_bd"] is None
    or abs(p["valor_bd"] - p["valor_raster"]) > 0.00001
]

print("\nCONSISTENCIA ENTRE RASTER E MARIA DB")
print("Pontos validos:", len(dentro_valido))
print("Inconsistencias:", len(inconsistencias))


# ============================================================
# 10. RESULTADO
# ============================================================

print("\n" + "=" * 80)
print("FIM DO DIAGNOSTICO")
print("=" * 80)

