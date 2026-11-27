from pathlib import Path
from collections import Counter

import numpy as np
import rasterio
from pyproj import Transformer
from sqlalchemy import text

from db import engine


# ============================================================
# 1. RASTERS DA CADEIA DE PROCESSAMENTO
# ============================================================

FONTES = {
    "DEM_ORIGINAL": (
        "data/processed/dem/dem_luanda_utm33s.tif"
    ),

    "MASCARA_TERRESTRE": (
        "data/processed/hidrologia/preparacao/"
        "mascara_terrestre.tif"
    ),

    "DEM_TERRESTRE_PRELIMINAR": (
        "data/processed/hidrologia/preparacao/"
        "dem_luanda_terrestre_preliminar.tif"
    ),

    "DEM_WHITEBOX_INPUT": (
        "data/processed/hidrologia/condicionado/"
        "dem_luanda_terrestre_whitebox_input.tif"
    ),

    "DEM_PREENCHIDO": (
        "data/processed/hidrologia/condicionado/"
        "dem_luanda_preenchido.tif"
    ),

    "DIRECAO_D8": (
        "data/processed/hidrologia/direcao_fluxo/"
        "direcao_fluxo_d8.tif"
    ),

    "ACUMULACAO_D8": (
        "data/processed/hidrologia/acumulacao_fluxo/"
        "acumulacao_fluxo_d8.tif"
    ),

    "DECLIVE_CONDICIONADO": (
        "data/processed/hidrologia/declive/"
        "declive_dem_condicionado.tif"
    ),

    "TWI_D8": (
        "data/processed/hidrologia/twi/twi_d8.tif"
    ),

    "ELEVACAO_RELATIVA": (
        "data/processed/topografia/"
        "elevacao_relativa_m.tif"
    ),
}


# ============================================================
# 2. VALIDAR FICHEIROS
# ============================================================

print("=" * 90)
print("DIAGNOSTICO DA CADEIA DEM E HIDROLOGIA")
print("=" * 90)

for nome, caminho in FONTES.items():

    path = Path(caminho)

    print(f"\n{nome}: {path.exists()}")

    if not path.exists():
        raise FileNotFoundError(
            f"Ficheiro em falta: {path}"
        )


# ============================================================
# 3. LER CELULAS
# ============================================================

with engine.connect() as conn:

    celulas = conn.execute(text("""
        SELECT id, latitude, longitude
        FROM celulas
        ORDER BY id
    """)).mappings().all()


print("\nTotal de celulas:", len(celulas))


# ============================================================
# 4. PREPARAR RESULTADOS
# ============================================================

resultados = {
    c["id"]: {
        "latitude": float(c["latitude"]),
        "longitude": float(c["longitude"]),
        "fontes": {}
    }
    for c in celulas
}


# ============================================================
# 5. AMOSTRAR TODAS AS FONTES
# ============================================================

for nome, caminho in FONTES.items():

    print("\n" + "-" * 90)
    print("FONTE:", nome)

    with rasterio.open(caminho) as src:

        print("CRS:", src.crs)
        print("NoData:", src.nodata)
        print("Dimensoes:", src.width, "x", src.height)

        transformer = Transformer.from_crs(
            "EPSG:4326",
            src.crs,
            always_xy=True
        )

        coordenadas = [
            transformer.transform(
                float(c["longitude"]),
                float(c["latitude"])
            )
            for c in celulas
        ]

        amostras = list(
            src.sample(
                coordenadas,
                indexes=1,
                masked=True
            )
        )

        estados = Counter()
        valores_validos = []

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

            if not dentro:
                estado = "FORA"
                valor_final = None

            elif np.ma.is_masked(valor):
                estado = "NODATA"
                valor_final = None

            elif not np.isfinite(float(valor)):
                estado = "INVALIDO"
                valor_final = None

            else:
                estado = "VALIDO"
                valor_final = float(valor)
                valores_validos.append(valor_final)

            estados[estado] += 1

            resultados[celula["id"]]["fontes"][nome] = {
                "estado": estado,
                "valor": valor_final
            }

        print("Validos:", estados["VALIDO"])
        print("NoData:", estados["NODATA"])
        print("Fora:", estados["FORA"])
        print("Invalidos:", estados["INVALIDO"])

        if valores_validos:

            print(
                "Minimo amostrado:",
                min(valores_validos)
            )

            print(
                "Maximo amostrado:",
                max(valores_validos)
            )


# ============================================================
# 6. COMPARAR AS ETAPAS DA CADEIA
# ============================================================

print("\n" + "=" * 90)
print("COMPARACAO DA CADEIA")
print("=" * 90)

ordem = list(FONTES.keys())

for nome in ordem:

    validos = sum(
        item["fontes"][nome]["estado"] == "VALIDO"
        for item in resultados.values()
    )

    print(
        f"{nome:<30} "
        f"{validos:>5}/{len(celulas)} "
        f"({validos / len(celulas) * 100:.2f}%)"
    )


# ============================================================
# 7. DISTRIBUICAO DA MASCARA TERRESTRE
# ============================================================

print("\n" + "=" * 90)
print("VALORES AMOSTRADOS NA MASCARA TERRESTRE")
print("=" * 90)

valores_mascara = Counter()

for item in resultados.values():

    dado = item["fontes"]["MASCARA_TERRESTRE"]

    if dado["estado"] == "VALIDO":

        valor = round(dado["valor"], 6)
        valores_mascara[valor] += 1

for valor, quantidade in valores_mascara.most_common():

    print(
        f"Valor={valor:<15} "
        f"Celulas={quantidade}"
    )


# ============================================================
# 8. IDENTIFICAR ONDE OS DADOS DESAPARECEM
# ============================================================

print("\n" + "=" * 90)
print("CELULAS COM DEM ORIGINAL VALIDO MAS DEM PRELIMINAR INVALIDO")
print("=" * 90)

contador = 0

for identificador, item in resultados.items():

    fontes = item["fontes"]

    original = fontes["DEM_ORIGINAL"]["estado"]
    preliminar = fontes["DEM_TERRESTRE_PRELIMINAR"]["estado"]

    if original == "VALIDO" and preliminar != "VALIDO":

        mascara = fontes["MASCARA_TERRESTRE"]

        print(
            f"ID={identificador} | "
            f"DEM original={original} | "
            f"DEM preliminar={preliminar} | "
            f"Máscara={mascara}"
        )

        contador += 1

        if contador >= 30:
            break


# ============================================================
# 9. ANALISAR PIXELS VALIDOS EM CADA FASE
# ============================================================

print("\n" + "=" * 90)
print("CELULAS COM DEM PRELIMINAR VALIDO MAS DEM PREENCHIDO INVALIDO")
print("=" * 90)

contador = 0

for identificador, item in resultados.items():

    fontes = item["fontes"]

    preliminar = fontes["DEM_TERRESTRE_PRELIMINAR"]["estado"]
    preenchido = fontes["DEM_PREENCHIDO"]["estado"]

    if preliminar == "VALIDO" and preenchido != "VALIDO":

        print(
            f"ID={identificador} | "
            f"Preliminar={preliminar} | "
            f"Preenchido={preenchido}"
        )

        contador += 1

        if contador >= 30:
            break


# ============================================================
# 10. COMBINACAO DOS ESTADOS PRINCIPAIS
# ============================================================

print("\n" + "=" * 90)
print("COMBINACOES DEM ORIGINAL / MASCARA / DEM PRELIMINAR")
print("=" * 90)

combinacoes = Counter()

for item in resultados.values():

    fontes = item["fontes"]

    assinatura = (
        fontes["DEM_ORIGINAL"]["estado"],
        fontes["MASCARA_TERRESTRE"]["estado"],
        fontes["DEM_TERRESTRE_PRELIMINAR"]["estado"]
    )

    combinacoes[assinatura] += 1


for assinatura, quantidade in combinacoes.most_common():

    print(
        f"DEM={assinatura[0]} | "
        f"Máscara={assinatura[1]} | "
        f"Preliminar={assinatura[2]} "
        f"=> {quantidade}"
    )


# ============================================================
# 11. RESUMO
# ============================================================

print("\n" + "=" * 90)
print("DIAGNOSTICO CONCLUIDO")
print("Nenhum raster ou registo da BD foi alterado.")
print("=" * 90)

