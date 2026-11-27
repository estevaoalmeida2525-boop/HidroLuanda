
from pathlib import Path

import numpy as np
import rasterio
from scipy.ndimage import uniform_filter

# ============================================================
# ETAPA 04.4 — ELEVAÇÃO RELATIVA DO TERRENO
# ============================================================

ficheiro_dem = Path(
    "data/processed/dem/dem_luanda_utm33s.tif"
)

pasta_saida = Path("data/processed/topografia")
pasta_saida.mkdir(parents=True, exist_ok=True)

ficheiro_saida = pasta_saida / "elevacao_relativa_m.tif"

NODATA = -9999.0

# Janela de análise: 31 x 31 pixels
JANELA = 31

# Percentagem mínima de pixels válidos na vizinhança
COBERTURA_MINIMA = 0.80


# ============================================================
# 1. VALIDAR FICHEIROS
# ============================================================

if not ficheiro_dem.exists():
    raise FileNotFoundError(
        f"DEM não encontrado: {ficheiro_dem}"
    )

if ficheiro_saida.exists():
    raise FileExistsError(
        f"O ficheiro já existe: {ficheiro_saida}\n"
        "Não vou sobrescrever resultados anteriores."
    )

if JANELA < 3 or JANELA % 2 == 0:
    raise ValueError("A janela deve ser ímpar e maior ou igual a 3.")


print("=" * 65)
print("ETAPA 04.4 — ELEVAÇÃO RELATIVA")
print("=" * 65)


# ============================================================
# 2. CARREGAR DEM
# ============================================================

with rasterio.open(ficheiro_dem) as src:

    if src.crs.to_epsg() != 32733:
        raise ValueError(
            f"CRS inesperado: {src.crs}. Esperado EPSG:32733."
        )

    dem = src.read(1).astype(np.float64)

    nodata_original = src.nodata
    perfil = src.profile.copy()

    resolucao = abs(src.transform.a)

    if not np.isclose(resolucao, abs(src.transform.e)):
        raise ValueError("O DEM não possui pixels quadrados.")

print("[OK] DEM carregado.")
print("Dimensões:", dem.shape)
print("Resolução:", round(resolucao, 3), "metros")


# ============================================================
# 3. IDENTIFICAR PIXELS VÁLIDOS
# ============================================================

validos = np.isfinite(dem)

if nodata_original is not None:
    validos &= dem != nodata_original

validos &= dem != NODATA

if not validos.any():
    raise RuntimeError("Não existem pixels válidos no DEM.")

print("[INFO] Pixels válidos:", int(validos.sum()))


# ============================================================
# 4. PREPARAR CÁLCULO DA MÉDIA LOCAL
# ============================================================

print("\n[INFO] A calcular altitude média local...")

# Substituir temporariamente pixels inválidos por zero.
# A máscara impede que estes zeros contaminem a média.

dem_preenchido = np.where(validos, dem, 0.0)

mascara = validos.astype(np.float64)

area_janela = JANELA * JANELA

soma_local = uniform_filter(
    dem_preenchido,
    size=JANELA,
    mode="constant",
    cval=0.0
) * area_janela

contagem_local = uniform_filter(
    mascara,
    size=JANELA,
    mode="constant",
    cval=0.0
) * area_janela

# Calcular a média apenas com os pixels válidos.
media_local = np.full(dem.shape, np.nan, dtype=np.float64)

tem_vizinhos = contagem_local > 0

media_local[tem_vizinhos] = (
    soma_local[tem_vizinhos] /
    contagem_local[tem_vizinhos]
)


# ============================================================
# 5. VALIDAR COBERTURA DA VIZINHANÇA
# ============================================================

minimo_pixels = int(
    np.ceil(area_janela * COBERTURA_MINIMA)
)

validos_calculo = (
    validos &
    (contagem_local >= minimo_pixels)
)

print("[INFO] Janela:", JANELA, "x", JANELA)
print("[INFO] Largura aproximada:",
      round(JANELA * resolucao, 2), "metros")

print("[INFO] Cobertura mínima:",
      COBERTURA_MINIMA * 100, "%")

print("[INFO] Pixels com vizinhança suficiente:",
      int(validos_calculo.sum()))


# ============================================================
# 6. CALCULAR ELEVAÇÃO RELATIVA
# ============================================================

print("\n[INFO] A calcular elevação relativa...")

elevacao_relativa = np.full(
    dem.shape,
    NODATA,
    dtype=np.float32
)

resultado = dem - media_local

elevacao_relativa[validos_calculo] = (
    resultado[validos_calculo].astype(np.float32)
)


# ============================================================
# 7. GUARDAR RESULTADO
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

with rasterio.open(
    ficheiro_saida,
    "w",
    **perfil
) as dst:

    dst.write(elevacao_relativa, 1)

    dst.update_tags(
        metodo="Elevação relativa por média local",
        janela=f"{JANELA}x{JANELA}",
        largura_janela_m=str(round(JANELA * resolucao, 2)),
        cobertura_minima=str(COBERTURA_MINIMA),
        unidade="metros",
        interpretacao=(
            "Valores negativos indicam terreno abaixo "
            "da média da vizinhança."
        )
    )

print("[OK] Raster de elevação relativa guardado.")


# ============================================================
# 8. ESTATÍSTICAS
# ============================================================

valores = elevacao_relativa[
    elevacao_relativa != NODATA
]

if valores.size == 0:
    raise RuntimeError(
        "Nenhum pixel possui vizinhança suficiente."
    )

print("\n========== ESTATÍSTICAS ==========")

print("Pixels válidos:", valores.size)

print("Mínimo:",
      round(float(valores.min()), 3), "m")

print("Máximo:",
      round(float(valores.max()), 3), "m")

print("Média:",
      round(float(valores.mean()), 3), "m")

print("Mediana:",
      round(float(np.median(valores)), 3), "m")

print("Desvio padrão:",
      round(float(valores.std()), 3), "m")

print("\nDistribuição:")

print("Abaixo da média local:",
      round(float(np.mean(valores < 0) * 100), 2), "%")

print("Acima da média local:",
      round(float(np.mean(valores > 0) * 100), 2), "%")

print("Próximo da média local (-1 a 1 m):",
      round(float(np.mean(np.abs(valores) <= 1) * 100), 2), "%")


# ============================================================
# 9. RESULTADO
# ============================================================

print("\n========== FICHEIRO ==========")

print("Caminho:", ficheiro_saida)
print("Tamanho:", ficheiro_saida.stat().st_size, "bytes")

print("\n[SUCESSO] Etapa 04.4 concluída.")
