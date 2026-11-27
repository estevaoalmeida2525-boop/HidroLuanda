
from pathlib import Path

import numpy as np
import rasterio
from scipy.ndimage import correlate

# ============================================================
# ETAPA 04.3 — DECLIVE E ORIENTAÇÃO DO TERRENO
# ============================================================

ficheiro_dem = Path(
    "data/processed/dem/dem_luanda_utm33s.tif"
)

pasta_saida = Path("data/processed/topografia")
pasta_saida.mkdir(parents=True, exist_ok=True)

ficheiro_declive = pasta_saida / "declive_graus.tif"
ficheiro_orientacao = pasta_saida / "orientacao_graus.tif"

NODATA = -9999.0

# ============================================================
# 1. VALIDAR ENTRADAS
# ============================================================

if not ficheiro_dem.exists():
    raise FileNotFoundError(
        f"DEM não encontrado: {ficheiro_dem}"
    )

if ficheiro_declive.exists() or ficheiro_orientacao.exists():
    raise FileExistsError(
        "Já existem ficheiros de saída. "
        "Não vou sobrescrever resultados anteriores."
    )

print("=" * 65)
print("ETAPA 04.3 — ANÁLISE TOPOGRÁFICA")
print("=" * 65)

# ============================================================
# 2. ABRIR DEM
# ============================================================

with rasterio.open(ficheiro_dem) as src:

    if src.crs.to_epsg() != 32733:
        raise ValueError(
            f"CRS inesperado: {src.crs}. "
            "Esperado EPSG:32733."
        )

    if src.transform.b != 0 or src.transform.d != 0:
        raise ValueError(
            "O raster possui rotação. "
            "Este cálculo pressupõe um raster norte-sul alinhado."
        )

    resolucao_x = abs(src.transform.a)
    resolucao_y = abs(src.transform.e)

    if not np.isclose(resolucao_x, resolucao_y):
        raise ValueError(
            "Os pixels não são quadrados. "
            "É necessário adaptar o cálculo."
        )

    resolucao = (resolucao_x + resolucao_y) / 2

    print("[OK] DEM carregado.")
    print("CRS:", src.crs)
    print("Dimensões:", src.width, "x", src.height)
    print("Resolução:", round(resolucao, 3), "metros")

    dem = src.read(1).astype(np.float64)

    nodata_original = src.nodata

    perfil = src.profile.copy()

# ============================================================
# 3. IDENTIFICAR PIXELS VÁLIDOS
# ============================================================

validos = np.isfinite(dem)

if nodata_original is not None:
    validos &= dem != nodata_original

validos &= dem != NODATA

if not validos.any():
    raise RuntimeError("O DEM não possui pixels válidos.")

print("\n[INFO] Pixels válidos:", int(validos.sum()))

# ============================================================
# 4. PREPARAR VIZINHANÇA 3 x 3
# ============================================================

# Os pixels inválidos recebem zero apenas temporariamente.
# Não serão utilizados nos resultados finais.

dem_calculo = np.where(validos, dem, 0.0)

# Máscara que exige os nove pixels válidos.
kernel_validacao = np.ones((3, 3), dtype=np.uint8)

contagem_validos = correlate(
    validos.astype(np.uint8),
    kernel_validacao,
    mode="constant",
    cval=0
)

validos_calculo = contagem_validos == 9

# ============================================================
# 5. CALCULAR GRADIENTE HORIZONTAL (DZ/DX)
# ============================================================

kernel_x = np.array([
    [-1,  0,  1],
    [-2,  0,  2],
    [-1,  0,  1]
], dtype=np.float64)

dz_dx = correlate(
    dem_calculo,
    kernel_x,
    mode="constant",
    cval=0
) / (8 * resolucao)

# ============================================================
# 6. CALCULAR GRADIENTE VERTICAL (DZ/DY)
# ============================================================

# Positivo significa aumento de altitude para norte.

kernel_y = np.array([
    [ 1,  2,  1],
    [ 0,  0,  0],
    [-1, -2, -1]
], dtype=np.float64)

dz_dy = correlate(
    dem_calculo,
    kernel_y,
    mode="constant",
    cval=0
) / (8 * resolucao)

# ============================================================
# 7. CALCULAR DECLIVE
# ============================================================

print("\n[INFO] A calcular declive...")

declive = np.degrees(
    np.arctan(
        np.hypot(dz_dx, dz_dy)
    )
).astype(np.float32)

declive[~validos_calculo] = NODATA

# ============================================================
# 8. CALCULAR ORIENTAÇÃO
# ============================================================

print("[INFO] A calcular orientação...")

orientacao = np.degrees(
    np.arctan2(-dz_dx, -dz_dy)
)

orientacao = np.mod(
    orientacao + 360.0,
    360.0
).astype(np.float32)

# Superfícies praticamente planas não têm orientação definida.
plano = np.hypot(dz_dx, dz_dy) < 1e-8

orientacao[plano & validos_calculo] = -1.0
orientacao[~validos_calculo] = NODATA

# ============================================================
# 9. GUARDAR RASTERS
# ============================================================

perfil.update(
    driver="GTiff",
    count=1,
    dtype="float32",
    nodata=NODATA,
    compress="DEFLATE",
    predictor=3,
    tiled=True,
    BIGTIFF="IF_SAFER"
)

print("\n[INFO] A guardar declive...")

with rasterio.open(
    ficheiro_declive,
    "w",
    **perfil
) as dst:

    dst.write(declive, 1)

    dst.update_tags(
        metodo="Horn 3x3",
        unidade="graus",
        descricao="Declive do terreno"
    )

print("[OK] Declive guardado.")

print("[INFO] A guardar orientação...")

with rasterio.open(
    ficheiro_orientacao,
    "w",
    **perfil
) as dst:

    dst.write(orientacao, 1)

    dst.update_tags(
        metodo="Horn 3x3",
        unidade="graus",
        convencao="0=Norte, 90=Este, 180=Sul, 270=Oeste",
        valor_plano="-1",
        descricao="Orientação da encosta"
    )

print("[OK] Orientação guardada.")

# ============================================================
# 10. ESTATÍSTICAS
# ============================================================

declive_valido = declive != NODATA
orientacao_valida = orientacao != NODATA

valores_declive = declive[declive_valido]
valores_orientacao = orientacao[
    orientacao_valida & (orientacao >= 0)
]

print("\n========== ESTATÍSTICAS ==========")

print("\nDECLIVE")
print("Pixels válidos:", len(valores_declive))
print("Mínimo:", round(float(valores_declive.min()), 3), "graus")
print("Máximo:", round(float(valores_declive.max()), 3), "graus")
print("Média:", round(float(valores_declive.mean()), 3), "graus")
print("Mediana:", round(float(np.median(valores_declive)), 3), "graus")

print("\nORIENTAÇÃO")
print("Pixels com orientação definida:", len(valores_orientacao))
print("Mínimo:", round(float(valores_orientacao.min()), 3), "graus")
print("Máximo:", round(float(valores_orientacao.max()), 3), "graus")

print("\n========== FICHEIROS ==========")
print("Declive:", ficheiro_declive)
print("Tamanho:", ficheiro_declive.stat().st_size, "bytes")
print("Orientação:", ficheiro_orientacao)
print("Tamanho:", ficheiro_orientacao.stat().st_size, "bytes")

print("\n[SUCESSO] Etapa 04.3 concluída.")
