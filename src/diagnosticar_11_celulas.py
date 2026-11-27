from sqlalchemy import text
from db import engine

import rasterio
from pyproj import Transformer
import numpy as np


FONTES = {
    "DEM_PRELIMINAR": "data/processed/hidrologia/preparacao/dem_luanda_terrestre_preliminar.tif",
    "DECLIVE": "data/processed/hidrologia/declive/declive_dem_condicionado.tif",
    "TWI": "data/processed/hidrologia/twi/twi_d8.tif",
    "ELEVACAO_RELATIVA": "data/processed/topografia/elevacao_relativa_m.tif",
    "ACUMULACAO": "data/processed/hidrologia/acumulacao_fluxo/acumulacao_fluxo_d8.tif",
}

with engine.connect() as conn:
    celulas = conn.execute(text("""
        SELECT id, latitude, longitude
        FROM celulas
        ORDER BY id
    """)).mappings().all()

rasters = {}

for nome, caminho in FONTES.items():
    rasters[nome] = rasterio.open(caminho)

transformer = Transformer.from_crs(
    "EPSG:4326",
    rasters["DEM_PRELIMINAR"].crs,
    always_xy=True
)

print("=" * 80)
print("CELULAS TERRESTRES COM FONTES INCOMPLETAS")
print("=" * 80)

total = 0

for c in celulas:

    x, y = transformer.transform(
        float(c["longitude"]),
        float(c["latitude"])
    )

    valores = {}

    for nome, src in rasters.items():

        amostra = next(
            src.sample([(x, y)], masked=True)
        )[0]

        valores[nome] = (
            None if np.ma.is_masked(amostra)
            else float(amostra)
        )

    # Considerar apenas pontos com DEM preliminar válido.
    if valores["DEM_PRELIMINAR"] is None:
        continue

    ausentes = [
        nome for nome, valor in valores.items()
        if valor is None
    ]

    if ausentes:

        total += 1

        print(
            f"\nID={c['id']} | "
            f"Lat={c['latitude']} | "
            f"Lon={c['longitude']}"
        )

        print("Ausentes:", ", ".join(ausentes))

        for nome, valor in valores.items():
            print(f"  {nome}: {valor}")

print("\nTotal de celulas incompletas:", total)

for src in rasters.values():
    src.close()

