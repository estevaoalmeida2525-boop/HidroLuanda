"""
ETAPA 04.6 - CALCULO DO INDICE DE SUSCEPTIBILIDADE A INUNDACOES

Indicadores:
- TWI D8: 45%
- Elevacao relativa invertida: 30%
- Declive invertido: 15%
- Acumulacao de fluxo D8 (logaritmo): 10%

Normalizacao robusta: percentis 2 e 98.
Escala do indice: 0 a 1.

Classes:
0 - NoData
1 - Baixa
2 - Moderada
3 - Alta
4 - Muito alta

NOTA:
Este indice representa susceptibilidade relativa.
Nao representa probabilidade de inundacao.
"""

import argparse
from pathlib import Path

import numpy as np
import rasterio

# ============================================================
# 1. CONFIGURACAO
# ============================================================

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data" / "processed"

FONTES = {
    "twi": BASE / "hidrologia/twi/twi_d8.tif",
    "fluxo": BASE / "hidrologia/acumulacao_fluxo/acumulacao_fluxo_d8.tif",
    "declive": BASE / "hidrologia/declive/declive_dem_condicionado.tif",
    "elevacao_relativa": BASE / "topografia/elevacao_relativa_m.tif",
}

PASTA_SAIDA = BASE / "susceptibilidade"

SAIDA_CONTINUA = PASTA_SAIDA / "susceptibilidade_continua.tif"
SAIDA_CLASSES = PASTA_SAIDA / "susceptibilidade_classes.tif"

PESOS = {
    "twi": 0.45,
    "elevacao_relativa": 0.30,
    "declive": 0.15,
    "fluxo": 0.10,
}


# ============================================================
# 2. NORMALIZACAO
# ============================================================

def normalizar(valores, mascara, inverter=False):
    """Normaliza valores entre 0 e 1 usando P2 e P98."""

    amostra = valores[mascara].astype(np.float64)

    p02, p98 = np.percentile(amostra, [2, 98])

    if p98 <= p02:
        raise RuntimeError("Intervalo de normalizacao invalido.")

    resultado = np.zeros(valores.shape, dtype=np.float32)

    escala = np.clip(
        (valores[mascara] - p02) / (p98 - p02),
        0,
        1,
    )

    if inverter:
        escala = 1.0 - escala

    resultado[mascara] = escala.astype(np.float32)

    return resultado, float(p02), float(p98)


# ============================================================
# 3. CARREGAMENTO E VALIDACAO
# ============================================================

def carregar_rasters():
    dados = {}
    mascaras = {}
    perfil_referencia = None

    for nome, caminho in FONTES.items():

        if not caminho.exists():
            raise FileNotFoundError(
                f"Raster em falta: {caminho}"
            )

        print(f"\nA carregar: {nome}")

        with rasterio.open(caminho) as src:

            perfil_actual = (
                src.width,
                src.height,
                src.transform,
                src.crs,
            )

            if perfil_referencia is None:
                perfil_referencia = perfil_actual
            elif perfil_actual != perfil_referencia:
                raise RuntimeError(
                    f"Raster desalinhado: {nome}"
                )

            valores = src.read(1).astype(np.float32)

            dados[nome] = valores

            mascaras[nome] = (
                (src.read_masks(1) > 0)
                & np.isfinite(valores)
            )

            print("Dimensoes:", src.width, "x", src.height)
            print("CRS:", src.crs)
            print(
                "Pixels validos:",
                f"{np.count_nonzero(mascaras[nome]):,}",
            )

    return dados, mascaras, perfil_referencia


# ============================================================
# 4. MASCARA COMUM
# ============================================================

def construir_mascara(dados, mascaras):

    mascara = np.ones(
        dados["twi"].shape,
        dtype=bool,
    )

    for nome in FONTES:
        mascara &= mascaras[nome]

    mascara &= dados["twi"] > 0
    mascara &= dados["fluxo"] > 0
    mascara &= dados["declive"] >= 0

    total = int(np.count_nonzero(mascara))

    if total < 100_000:
        raise RuntimeError(
            "Numero inesperado de pixels validos."
        )

    return mascara


# ============================================================
# 5. CALCULO DO INDICE
# ============================================================

def calcular_indice(dados, mascara):

    resultados = {}

    print("\nLimiares de normalizacao:")

    # TWI elevado = maior susceptibilidade
    resultados["twi"], p02, p98 = normalizar(
        dados["twi"], mascara
    )
    print(f"TWI: {p02:.6f} - {p98:.6f}")

    # Elevacao relativa baixa = maior susceptibilidade
    resultados["elevacao_relativa"], p02, p98 = normalizar(
        dados["elevacao_relativa"],
        mascara,
        inverter=True,
    )
    print(f"Elevacao relativa: {p02:.6f} - {p98:.6f}")

    # Declive baixo = maior susceptibilidade
    resultados["declive"], p02, p98 = normalizar(
        dados["declive"],
        mascara,
        inverter=True,
    )
    print(f"Declive: {p02:.6f} - {p98:.6f}")

    # Transformacao logaritmica da acumulacao de fluxo
    fluxo_log = np.log1p(
        np.maximum(dados["fluxo"], 0)
    )

    resultados["fluxo"], p02, p98 = normalizar(
        fluxo_log,
        mascara,
    )
    print(f"Log acumulacao: {p02:.6f} - {p98:.6f}")

    susceptibilidade = (
        PESOS["twi"] * resultados["twi"]
        + PESOS["elevacao_relativa"] * resultados["elevacao_relativa"]
        + PESOS["declive"] * resultados["declive"]
        + PESOS["fluxo"] * resultados["fluxo"]
    )

    susceptibilidade = np.clip(
        susceptibilidade,
        0,
        1,
    ).astype(np.float32)

    return susceptibilidade


# ============================================================
# 6. CLASSIFICACAO
# ============================================================

def classificar(susceptibilidade, mascara):

    classes = np.zeros(
        susceptibilidade.shape,
        dtype=np.uint8,
    )

    classes[mascara & (susceptibilidade < 0.25)] = 1

    classes[
        mascara
        & (susceptibilidade >= 0.25)
        & (susceptibilidade < 0.50)
    ] = 2

    classes[
        mascara
        & (susceptibilidade >= 0.50)
        & (susceptibilidade < 0.75)
    ] = 3

    classes[
        mascara
        & (susceptibilidade >= 0.75)
    ] = 4

    return classes


# ============================================================
# 7. EXPORTACAO
# ============================================================

def exportar(susceptibilidade, classes, perfil, mascara):

    perfil_saida = {
        "driver": "GTiff",
        "width": perfil[0],
        "height": perfil[1],
        "transform": perfil[2],
        "crs": perfil[3],
        "count": 1,
        "dtype": "float32",
        "nodata": -9999.0,
        "compress": "deflate",
        "predictor": 3,
        "tiled": True,
        "blockxsize": 512,
        "blockysize": 512,
    }

    raster_saida = np.full(
        susceptibilidade.shape,
        -9999.0,
        dtype=np.float32,
    )

    raster_saida[mascara] = susceptibilidade[mascara]

    with rasterio.open(
        SAIDA_CONTINUA,
        "w",
        **perfil_saida,
    ) as dst:

        dst.write(raster_saida, 1)

        dst.update_tags(
            produto="Indice de susceptibilidade a inundacoes",
            metodo="Combinacao ponderada de indicadores",
            twi_d8=str(PESOS["twi"]),
            elevacao_relativa=str(PESOS["elevacao_relativa"]),
            declive_invertido=str(PESOS["declive"]),
            acumulacao_fluxo_log=str(PESOS["fluxo"]),
            normalizacao="Percentis 2 e 98",
            escala="0 a 1",
            versao="1.0",
        )

    perfil_classes = perfil_saida.copy()
    perfil_classes.update(
        dtype="uint8",
        nodata=0,
        predictor=2,
    )

    with rasterio.open(
        SAIDA_CLASSES,
        "w",
        **perfil_classes,
    ) as dst:

        dst.write(classes, 1)

        dst.update_tags(
            produto="Classes de susceptibilidade",
            classe_1="Baixa",
            classe_2="Moderada",
            classe_3="Alta",
            classe_4="Muito alta",
            nodata="0",
        )


# ============================================================
# 8. EXECUCAO PRINCIPAL
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Calculo da susceptibilidade a inundacoes."
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Autoriza substituir os GeoTIFF existentes.",
    )

    args = parser.parse_args()

    PASTA_SAIDA.mkdir(
        parents=True,
        exist_ok=True,
    )

    existentes = [
        caminho
        for caminho in [SAIDA_CONTINUA, SAIDA_CLASSES]
        if caminho.exists()
    ]

    if existentes and not args.force:
        raise FileExistsError(
            "Os produtos ja existem. "
            "Para recalcular e substituir, utiliza --force.\n"
            + "\n".join(str(p) for p in existentes)
        )

    print("=" * 70)
    print("ETAPA 04.6 - SUSCEPTIBILIDADE A INUNDACOES")
    print("=" * 70)

    dados, mascaras, perfil = carregar_rasters()

    mascara = construir_mascara(
        dados,
        mascaras,
    )

    total_validos = int(np.count_nonzero(mascara))

    print(
        "\nPixels na mascara comum:",
        f"{total_validos:,}",
    )

    susceptibilidade = calcular_indice(
        dados,
        mascara,
    )

    classes = classificar(
        susceptibilidade,
        mascara,
    )

    exportar(
        susceptibilidade,
        classes,
        perfil,
        mascara,
    )

    valores = susceptibilidade[mascara]

    print("\n" + "=" * 70)
    print("RESULTADOS DA SUSCEPTIBILIDADE")
    print("=" * 70)

    print("Pixels validos:", f"{total_validos:,}")
    print("Minimo:", float(np.min(valores)))
    print("Maximo:", float(np.max(valores)))
    print("Media:", float(np.mean(valores)))
    print("Mediana:", float(np.median(valores)))

    nomes = {
        1: "Baixa",
        2: "Moderada",
        3: "Alta",
        4: "Muito alta",
    }

    for classe, nome in nomes.items():

        quantidade = int(
            np.count_nonzero(classes == classe)
        )

        percentagem = (
            quantidade / total_validos
        ) * 100

        print(
            f"{nome}: {quantidade:,} pixels "
            f"({percentagem:.2f}%)"
        )

    print("\nProdutos criados:")
    print(SAIDA_CONTINUA)
    print(SAIDA_CLASSES)

    print("\n[SUCESSO] Susceptibilidade calculada.")
    print("=" * 70)


if __name__ == "__main__":
    main()
