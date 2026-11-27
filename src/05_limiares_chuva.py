import argparse
import time
from datetime import date
from pathlib import Path

import numpy as np
import requests
from sqlalchemy import text

from db import engine

# ============================================================
# ETAPA 05 - LIMIARES ESTATISTICOS DE PRECIPITACAO
# ============================================================

DATA_INICIO = date(2016, 1, 1)
DATA_FIM = date(2025, 12, 31)

API_URL = "https://archive-api.open-meteo.com/v1/archive"

PERIODOS_HORAS = [1, 3, 6, 24]

NUMERO_PONTOS = 5

TIMEOUT = 180

MAX_TENTATIVAS = 5


# ============================================================
# 1. SELECCAO DE PONTOS REPRESENTATIVOS
# ============================================================

def selecionar_pontos():

    query = text("""
        SELECT latitude, longitude
        FROM celulas
        ORDER BY id
    """)

    with engine.connect() as conn:
        linhas = conn.execute(query).fetchall()

    coordenadas = np.array(
        [
            [float(linha[0]), float(linha[1])]
            for linha in linhas
        ],
        dtype=np.float64
    )

    if len(coordenadas) < NUMERO_PONTOS:
        raise RuntimeError(
            "Numero insuficiente de celulas."
        )

    # Corrigir aproximadamente a escala longitudinal.
    latitude_media = np.mean(coordenadas[:, 0])

    coordenadas_escaladas = coordenadas.copy()

    coordenadas_escaladas[:, 1] *= np.cos(
        np.radians(latitude_media)
    )

    centro = np.mean(
        coordenadas_escaladas,
        axis=0
    )

    primeiro = np.argmin(
        np.sum(
            (coordenadas_escaladas - centro) ** 2,
            axis=1
        )
    )

    selecionados = [int(primeiro)]

    distancia_minima = np.sum(
        (
            coordenadas_escaladas
            - coordenadas_escaladas[primeiro]
        ) ** 2,
        axis=1
    )

    while len(selecionados) < NUMERO_PONTOS:

        proximo = int(
            np.argmax(distancia_minima)
        )

        selecionados.append(proximo)

        novas_distancias = np.sum(
            (
                coordenadas_escaladas
                - coordenadas_escaladas[proximo]
            ) ** 2,
            axis=1
        )

        distancia_minima = np.minimum(
            distancia_minima,
            novas_distancias
        )

    return coordenadas[selecionados]


# ============================================================
# 2. CONSULTAR UM ANO DE PRECIPITACAO HISTORICA
# ============================================================

def consultar_ano(latitude, longitude, ano):

    inicio = max(
        DATA_INICIO,
        date(ano, 1, 1)
    )

    fim = min(
        DATA_FIM,
        date(ano, 12, 31)
    )

    parametros = {
        "latitude": float(latitude),
        "longitude": float(longitude),
        "start_date": inicio.isoformat(),
        "end_date": fim.isoformat(),
        "hourly": "precipitation",
        "timezone": "UTC",
    }

    ultima_excepcao = None

    for tentativa in range(1, MAX_TENTATIVAS + 1):

        try:

            resposta = requests.get(
                API_URL,
                params=parametros,
                timeout=TIMEOUT
            )

            resposta.raise_for_status()

            dados = resposta.json()

            hourly = dados.get("hourly", {})

            tempos = hourly.get("time")
            precipitacao = hourly.get("precipitation")

            if tempos is None or precipitacao is None:
                raise RuntimeError(
                    f"Resposta sem dados horarios para {ano}."
                )

            if len(tempos) != len(precipitacao):
                raise RuntimeError(
                    f"Dimensoes inconsistentes para {ano}."
                )

            if len(tempos) == 0:
                raise RuntimeError(
                    f"Serie horaria vazia para {ano}."
                )

            valores = np.array(
                [
                    np.nan if valor is None else float(valor)
                    for valor in precipitacao
                ],
                dtype=np.float64
            )

            if not np.any(np.isfinite(valores)):
                raise RuntimeError(
                    f"Nao existem precipitacoes validas em {ano}."
                )

            # Validar cobertura temporal.
            if tempos[0][:10] != inicio.isoformat():
                raise RuntimeError(
                    f"Inicio inesperado da serie de {ano}: "
                    f"{tempos[0]}"
                )

            if tempos[-1][:10] != fim.isoformat():
                raise RuntimeError(
                    f"Fim inesperado da serie de {ano}: "
                    f"{tempos[-1]}"
                )

            return tempos, valores

        except (
            requests.exceptions.RequestException,
            ValueError,
            RuntimeError,
            KeyError
        ) as erro:

            ultima_excepcao = erro

            print(
                f"    [AVISO] Ano {ano}: "
                f"tentativa {tentativa}/{MAX_TENTATIVAS} "
                f"falhou: {erro}"
            )

            if tentativa < MAX_TENTATIVAS:

                espera = tentativa * 5

                print(
                    f"    Nova tentativa em {espera} segundos..."
                )

                time.sleep(espera)

    raise RuntimeError(
        f"Falha definitiva ao consultar o ano {ano}. "
        f"Ultimo erro: {ultima_excepcao}"
    )


# ============================================================
# 3. CONSULTAR TODO O HISTORICO DE UM PONTO
# ============================================================

def consultar_historico(latitude, longitude):

    todos_tempos = []
    todos_valores = []

    for ano in range(
        DATA_INICIO.year,
        DATA_FIM.year + 1
    ):

        print(
            f"    A consultar ano {ano}..."
        )

        tempos, valores = consultar_ano(
            latitude,
            longitude,
            ano
        )

        print(
            f"    [OK] {ano}: "
            f"{len(tempos):,} horas recebidas"
        )

        todos_tempos.extend(tempos)
        todos_valores.extend(valores)

        # Pequena pausa para reduzir a carga sobre a API.
        time.sleep(1)

    return (
        todos_tempos,
        np.array(
            todos_valores,
            dtype=np.float64
        )
    )


# ============================================================
# 4. CALCULAR ACUMULADOS MOVEIS
# ============================================================

def acumulados_moveis(valores, periodo):

    if len(valores) < periodo:
        return np.array([], dtype=np.float64)

    validos = np.isfinite(valores)

    valores_limpos = np.where(
        validos,
        valores,
        0.0
    )

    soma = np.concatenate([
        [0.0],
        np.cumsum(valores_limpos)
    ])

    contagem = np.concatenate([
        [0],
        np.cumsum(validos.astype(np.int64))
    ])

    somas_moveis = (
        soma[periodo:] - soma[:-periodo]
    )

    contagens_moveis = (
        contagem[periodo:] - contagem[:-periodo]
    )

    # Apenas janelas com todas as horas validas.
    resultado = somas_moveis[
        contagens_moveis == periodo
    ]

    return resultado


# ============================================================
# 5. RECOLHER E AGREGAR AS AMOSTRAS
# ============================================================

def recolher_amostras():

    pontos = selecionar_pontos()

    print("\nPONTOS REPRESENTATIVOS SELECCIONADOS")

    for indice, ponto in enumerate(
        pontos,
        start=1
    ):

        print(
            f"{indice}. Latitude={ponto[0]:.5f} "
            f"Longitude={ponto[1]:.5f}"
        )

    amostras = {
        periodo: []
        for periodo in PERIODOS_HORAS
    }

    dias_validos = {
        periodo: set()
        for periodo in PERIODOS_HORAS
    }

    for indice, (latitude, longitude) in enumerate(
        pontos,
        start=1
    ):

        print(
            f"\nA consultar ponto {indice}/{len(pontos)}..."
        )

        tempos, valores = consultar_historico(
            latitude,
            longitude
        )

        print(
            "Total de horas recebidas:",
            f"{len(valores):,}"
        )

        if len(tempos) != len(valores):
            raise RuntimeError(
                "Inconsistencia entre datas e precipitacao."
            )

        for periodo in PERIODOS_HORAS:

            acumulados = acumulados_moveis(
                valores,
                periodo
            )

            if len(acumulados) == 0:
                raise RuntimeError(
                    f"Sem janelas validas para "
                    f"{periodo} horas no ponto {indice}."
                )

            amostras[periodo].append(
                acumulados
            )

            inicio = periodo - 1

            for posicao in range(
                inicio,
                len(tempos)
            ):

                janela = valores[
                    posicao - periodo + 1:
                    posicao + 1
                ]

                if np.all(np.isfinite(janela)):

                    dias_validos[periodo].add(
                        tempos[posicao][:10]
                    )

        print(
            "[OK] Ponto processado."
        )

    resultados = {}

    for periodo in PERIODOS_HORAS:

        if not amostras[periodo]:
            raise RuntimeError(
                f"Sem amostras para {periodo} horas."
            )

        valores = np.concatenate(
            amostras[periodo]
        )

        if len(valores) == 0:
            raise RuntimeError(
                f"Nao existem valores para {periodo} horas."
            )

        p90, p95, p99 = np.percentile(
            valores,
            [90, 95, 99]
        )

        resultados[periodo] = {
            "percentil_90": float(p90),
            "percentil_95": float(p95),
            "percentil_99": float(p99),
            "dias_amostrados": len(
                dias_validos[periodo]
            ),
            "amostras": len(valores),
        }

    return resultados


# ============================================================
# 6. GUARDAR LIMIARES NA MARIA DB
# ============================================================

def guardar_limiares(resultados, force=False):

    with engine.begin() as conn:

        total = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM limiares_chuva
            """)
        ).scalar()

        if total > 0 and not force:

            raise RuntimeError(
                "A tabela limiares_chuva ja possui registos. "
                "Utiliza --force para substituir."
            )

        if force:

            conn.execute(
                text("""
                    DELETE FROM limiares_chuva
                """)
            )

        for periodo, dados in resultados.items():

            conn.execute(
                text("""
                    INSERT INTO limiares_chuva (
                        periodo_horas,
                        percentil_90,
                        percentil_95,
                        percentil_99,
                        dias_amostrados,
                        data_inicio,
                        data_fim
                    )
                    VALUES (
                        :periodo,
                        :p90,
                        :p95,
                        :p99,
                        :dias,
                        :inicio,
                        :fim
                    )
                """),
                {
                    "periodo": periodo,
                    "p90": dados["percentil_90"],
                    "p95": dados["percentil_95"],
                    "p99": dados["percentil_99"],
                    "dias": dados["dias_amostrados"],
                    "inicio": DATA_INICIO,
                    "fim": DATA_FIM,
                }
            )


# ============================================================
# 7. EXECUCAO PRINCIPAL
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Calcular limiares historicos de precipitacao."
        )
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Substituir limiares existentes."
    )

    args = parser.parse_args()

    print("=" * 75)
    print(
        "ETAPA 05 - LIMIARES HISTORICOS DE PRECIPITACAO"
    )
    print("=" * 75)

    print(
        "Periodo:",
        DATA_INICIO,
        "a",
        DATA_FIM
    )

    print("Pontos:", NUMERO_PONTOS)
    print("Periodos horarios:", PERIODOS_HORAS)
    print("Consultas: uma por ano e por ponto")
    print("Tentativas maximas por ano:", MAX_TENTATIVAS)

    resultados = recolher_amostras()

    print("\n" + "=" * 75)
    print("RESULTADOS ESTATISTICOS")
    print("=" * 75)

    for periodo, dados in resultados.items():

        print(
            f"\nPeriodo: {periodo} horas"
        )

        print(
            f"P90: {dados['percentil_90']:.3f} mm"
        )

        print(
            f"P95: {dados['percentil_95']:.3f} mm"
        )

        print(
            f"P99: {dados['percentil_99']:.3f} mm"
        )

        print(
            "Dias amostrados:",
            dados["dias_amostrados"]
        )

        print(
            "Janelas validas:",
            f"{dados['amostras']:,}"
        )

    # A escrita só acontece depois de toda a recolha.
    guardar_limiares(
        resultados,
        force=args.force
    )

    print("\n" + "=" * 75)
    print(
        "[SUCESSO] LIMIARES GUARDADOS NA MARIA DB"
    )
    print("=" * 75)


if __name__ == "__main__":
    main()
