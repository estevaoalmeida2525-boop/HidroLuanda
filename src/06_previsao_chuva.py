import argparse
import math
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import requests
from sqlalchemy import text

from db import engine

# ============================================================
# ETAPA 06 - PREVISAO DE PRECIPITACAO
# ============================================================

API_URL = "https://api.open-meteo.com/v1/forecast"

FUSO_HORARIO = "Africa/Luanda"

NUMERO_DIAS_PREVISAO = 7

DIAS_ANTECEDENTES = 14

TAMANHO_LOTE = 20

MAX_TENTATIVAS = 5

TIMEOUT = 180

PAUSA_ENTRE_LOTES = 2


# ============================================================
# 1. OBTER CELULAS DA BASE DE DADOS
# ============================================================

def obter_celulas():

    query = text("""
        SELECT
            id,
            latitude,
            longitude
        FROM celulas
        ORDER BY id
    """)

    with engine.connect() as conn:
        linhas = conn.execute(query).fetchall()

    celulas = []

    for linha in linhas:

        celulas.append({
            "id": int(linha.id),
            "latitude": float(linha.latitude),
            "longitude": float(linha.longitude),
        })

    if not celulas:
        raise RuntimeError(
            "Nao existem celulas registadas na base de dados."
        )

    return celulas


# ============================================================
# 2. VALIDAR ESTADO DA TABELA
# ============================================================

def validar_tabela(force=False):

    with engine.connect() as conn:

        total = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM previsao_chuva
            """)
        ).scalar()

    print(
        "\nRegistos actualmente em previsao_chuva:",
        total
    )

    if total > 0 and not force:

        raise RuntimeError(
            "A tabela previsao_chuva ja possui registos. "
            "Para substituir os dados, utiliza --force."
        )


# ============================================================
# 3. CONSULTAR UM LOTE DE CELULAS
# ============================================================

def consultar_lote(celulas, sessao):

    latitudes = ",".join(
        f"{celula['latitude']:.7f}"
        for celula in celulas
    )

    longitudes = ",".join(
        f"{celula['longitude']:.7f}"
        for celula in celulas
    )

    parametros = {
        "latitude": latitudes,
        "longitude": longitudes,
        "hourly": "precipitation",
        "past_days": DIAS_ANTECEDENTES,
        "forecast_days": NUMERO_DIAS_PREVISAO,
        "timezone": FUSO_HORARIO,
        "cell_selection": "land",
    }

    ultima_excepcao = None

    for tentativa in range(1, MAX_TENTATIVAS + 1):

        try:

            resposta = sessao.get(
                API_URL,
                params=parametros,
                timeout=TIMEOUT
            )

            resposta.raise_for_status()

            dados = resposta.json()

            # Uma localizacao devolve um objecto.
            # Multiplas localizacoes devolvem uma lista.
            if isinstance(dados, dict):

                if dados.get("error"):
                    raise RuntimeError(
                        dados.get(
                            "reason",
                            "Erro devolvido pela API."
                        )
                    )

                resultados = [dados]

            elif isinstance(dados, list):

                resultados = dados

            else:

                raise RuntimeError(
                    "Formato inesperado da resposta da API."
                )

            if len(resultados) != len(celulas):

                raise RuntimeError(
                    "A API devolveu "
                    f"{len(resultados)} localizacoes, "
                    f"mas foram solicitadas {len(celulas)}."
                )

            return resultados

        except (
            requests.exceptions.RequestException,
            ValueError,
            RuntimeError,
            KeyError
        ) as erro:

            ultima_excepcao = erro

            print(
                f"    [AVISO] Tentativa "
                f"{tentativa}/{MAX_TENTATIVAS}: {erro}"
            )

            if tentativa < MAX_TENTATIVAS:

                espera = tentativa * 5

                print(
                    f"    Nova tentativa em {espera} segundos..."
                )

                time.sleep(espera)

    raise RuntimeError(
        "Falha definitiva na consulta do lote. "
        f"Ultimo erro: {ultima_excepcao}"
    )


# ============================================================
# 4. VALIDAR E ORGANIZAR A SERIE HORARIA
# ============================================================

def preparar_serie(resultado):

    hourly = resultado.get("hourly", {})

    tempos = hourly.get("time")
    precipitacao = hourly.get("precipitation")

    if tempos is None or precipitacao is None:

        raise RuntimeError(
            "Resposta sem serie horaria de precipitacao."
        )

    if len(tempos) != len(precipitacao):

        raise RuntimeError(
            "Dimensoes inconsistentes na serie horaria."
        )

    if not tempos:

        raise RuntimeError(
            "A API devolveu uma serie horaria vazia."
        )

    valores = np.array(
        [
            np.nan if valor is None else float(valor)
            for valor in precipitacao
        ],
        dtype=np.float64
    )

    # Validar ausencia de valores negativos.
    validos = valores[np.isfinite(valores)]

    if np.any(validos < 0):

        raise RuntimeError(
            "Foram encontrados valores negativos de precipitacao."
        )

    # Verificar se os horarios sao consecutivos.
    tempos_dt = [
        datetime.fromisoformat(valor)
        for valor in tempos
    ]

    for anterior, actual in zip(
        tempos_dt[:-1],
        tempos_dt[1:]
    ):

        diferenca = (
            actual - anterior
        ).total_seconds()

        if diferenca != 3600:

            raise RuntimeError(
                "A serie horaria possui intervalos "
                "diferentes de uma hora."
            )

    return tempos, valores


# ============================================================
# 5. CALCULAR PREVISAO DIARIA E CHUVA ANTECEDENTE
# ============================================================

def processar_local(celula, resultado, hoje):

    tempos, valores = preparar_serie(resultado)

    # Agrupar os indices por dia.
    indices_por_dia = {}

    for indice, horario in enumerate(tempos):

        dia = horario[:10]

        indices_por_dia.setdefault(
            dia,
            []
        ).append(indice)

    # Seleccionar os sete dias a partir da data actual.
    dias_previsao = sorted(
        dia
        for dia in indices_por_dia
        if dia >= hoje.isoformat()
    )[:NUMERO_DIAS_PREVISAO]

    if len(dias_previsao) != NUMERO_DIAS_PREVISAO:

        raise RuntimeError(
            f"Celula {celula['id']}: "
            f"esperavam-se {NUMERO_DIAS_PREVISAO} dias, "
            f"mas foram encontrados {len(dias_previsao)}."
        )

    latitude_modelo = resultado.get("latitude")
    longitude_modelo = resultado.get("longitude")

    if latitude_modelo is None or longitude_modelo is None:

        raise RuntimeError(
            f"Celula {celula['id']}: "
            "a API nao devolveu as coordenadas do modelo."
        )

    registos = []

    for dia in dias_previsao:

        indices_dia = indices_por_dia[dia]

        if len(indices_dia) != 24:

            raise RuntimeError(
                f"Celula {celula['id']}, dia {dia}: "
                f"esperavam-se 24 horas, "
                f"foram encontradas {len(indices_dia)}."
            )

        # Garantir que o dia tem 24 horas consecutivas.
        inicio_dia = indices_dia[0]

        if indices_dia != list(
            range(inicio_dia, inicio_dia + 24)
        ):

            raise RuntimeError(
                f"Celula {celula['id']}, dia {dia}: "
                "horas diarias nao consecutivas."
            )

        valores_dia = valores[
            inicio_dia:inicio_dia + 24
        ]

        if not np.all(np.isfinite(valores_dia)):

            raise RuntimeError(
                f"Celula {celula['id']}, dia {dia}: "
                "existem horas sem precipitacao valida."
            )

        precipitacao_diaria = float(
            np.sum(valores_dia)
        )

        precipitacao_maxima = float(
            np.max(valores_dia)
        )

        # ----------------------------------------------------
        # CHUVA ANTECEDENTE
        # ----------------------------------------------------
        # A janela termina imediatamente antes das 00h
        # do dia previsto. Nao inclui a chuva desse dia.
        # ----------------------------------------------------

        acumulados_antecedentes = {}

        for periodo_dias in [3, 7, 14]:

            periodo_horas = periodo_dias * 24

            inicio_janela = (
                inicio_dia - periodo_horas
            )

            fim_janela = inicio_dia

            if inicio_janela < 0:

                raise RuntimeError(
                    f"Celula {celula['id']}, dia {dia}: "
                    f"historico insuficiente para "
                    f"{periodo_dias} dias antecedentes."
                )

            janela = valores[
                inicio_janela:fim_janela
            ]

            if len(janela) != periodo_horas:

                raise RuntimeError(
                    "Dimensao incorrecta da janela antecedente."
                )

            if not np.all(np.isfinite(janela)):

                raise RuntimeError(
                    f"Celula {celula['id']}, dia {dia}: "
                    f"existem dados incompletos na janela "
                    f"antecedente de {periodo_dias} dias."
                )

            acumulados_antecedentes[
                periodo_dias
            ] = float(np.sum(janela))

        registos.append({

            "celula_id": celula["id"],

            "data_previsao": date.fromisoformat(dia),

            "precipitacao_mm": precipitacao_diaria,

            "precipitacao_max_horaria_mm": precipitacao_maxima,

            "chuva_antecedente_3d_mm":
                acumulados_antecedentes[3],

            "chuva_antecedente_7d_mm":
                acumulados_antecedentes[7],

            "chuva_antecedente_14d_mm":
                acumulados_antecedentes[14],

            "latitude_modelo": float(latitude_modelo),

            "longitude_modelo": float(longitude_modelo),

        })

    return registos


# ============================================================
# 6. RECOLHER TODAS AS PREVISOES
# ============================================================

def recolher_previsoes():

    celulas = obter_celulas()

    total_celulas = len(celulas)

    total_lotes = math.ceil(
        total_celulas / TAMANHO_LOTE
    )

    hoje = datetime.now(
        ZoneInfo(FUSO_HORARIO)
    ).date()

    print("\nCONFIGURACAO DA RECOLHA")
    print("-" * 65)

    print("Data local:", hoje)
    print("Total de celulas:", total_celulas)
    print("Tamanho do lote:", TAMANHO_LOTE)
    print("Total de lotes:", total_lotes)
    print("Dias antecedentes:", DIAS_ANTECEDENTES)
    print("Dias de previsao:", NUMERO_DIAS_PREVISAO)
    print("Fuso horario:", FUSO_HORARIO)

    todos_registos = []

    with requests.Session() as sessao:

        for numero_lote, inicio in enumerate(
            range(0, total_celulas, TAMANHO_LOTE),
            start=1
        ):

            lote = celulas[
                inicio:inicio + TAMANHO_LOTE
            ]

            print(
                f"\nA consultar lote "
                f"{numero_lote}/{total_lotes} "
                f"({len(lote)} celulas)..."
            )

            resultados_api = consultar_lote(
                lote,
                sessao
            )

            for celula, resultado in zip(
                lote,
                resultados_api
            ):

                registos = processar_local(
                    celula,
                    resultado,
                    hoje
                )

                todos_registos.extend(registos)

            print(
                "[OK] Lote processado. Registos acumulados:",
                f"{len(todos_registos):,}"
            )

            if numero_lote < total_lotes:
                time.sleep(PAUSA_ENTRE_LOTES)

    total_esperado = (
        total_celulas * NUMERO_DIAS_PREVISAO
    )

    if len(todos_registos) != total_esperado:

        raise RuntimeError(
            f"Esperavam-se {total_esperado} registos, "
            f"mas foram produzidos {len(todos_registos)}."
        )

    print("\n[OK] TODAS AS CELULAS FORAM PROCESSADAS.")
    print("Total de previsoes:", len(todos_registos))

    return todos_registos


# ============================================================
# 7. GUARDAR PREVISOES NA MARIA DB
# ============================================================

def guardar_previsoes(registos, force=False):

    if not registos:

        raise RuntimeError(
            "Nao existem previsoes para guardar."
        )

    comando = text("""
        INSERT INTO previsao_chuva (
            celula_id,
            data_previsao,
            precipitacao_mm,
            precipitacao_max_horaria_mm,
            chuva_antecedente_3d_mm,
            chuva_antecedente_7d_mm,
            chuva_antecedente_14d_mm,
            latitude_modelo,
            longitude_modelo
        )
        VALUES (
            :celula_id,
            :data_previsao,
            :precipitacao_mm,
            :precipitacao_max_horaria_mm,
            :chuva_antecedente_3d_mm,
            :chuva_antecedente_7d_mm,
            :chuva_antecedente_14d_mm,
            :latitude_modelo,
            :longitude_modelo
        )
    """)

    with engine.begin() as conn:

        if force:

            print(
                "\n[AVISO] A substituir registos anteriores..."
            )

            conn.execute(
                text("""
                    DELETE FROM previsao_chuva
                """)
            )

        conn.execute(
            comando,
            registos
        )

        total = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM previsao_chuva
            """)
        ).scalar()

    print(
        "\nTotal de registos na tabela:",
        total
    )


# ============================================================
# 8. VALIDACAO FINAL
# ============================================================

def validar_resultados(registos):

    valores_chuva = np.array(
        [
            registo["precipitacao_mm"]
            for registo in registos
        ],
        dtype=np.float64
    )

    valores_maximos = np.array(
        [
            registo["precipitacao_max_horaria_mm"]
            for registo in registos
        ],
        dtype=np.float64
    )

    datas = sorted({
        registo["data_previsao"]
        for registo in registos
    })

    celulas = len({
        registo["celula_id"]
        for registo in registos
    })

    print("\n" + "=" * 75)
    print("RESUMO DA PREVISAO")
    print("=" * 75)

    print("Celulas processadas:", celulas)
    print("Dias previstos:", len(datas))
    print("Primeiro dia:", datas[0])
    print("Ultimo dia:", datas[-1])
    print("Total de registos:", len(registos))

    print(
        "Precipitacao diaria minima:",
        f"{np.min(valores_chuva):.3f} mm"
    )

    print(
        "Precipitacao diaria maxima:",
        f"{np.max(valores_chuva):.3f} mm"
    )

    print(
        "Precipitacao diaria media:",
        f"{np.mean(valores_chuva):.3f} mm"
    )

    print(
        "Maximo horario global:",
        f"{np.max(valores_maximos):.3f} mm"
    )


# ============================================================
# 9. EXECUCAO PRINCIPAL
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Recolher previsoes de precipitacao "
            "para as celulas de Luanda."
        )
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Substituir os registos existentes "
            "na tabela previsao_chuva."
        )
    )

    args = parser.parse_args()

    print("=" * 75)
    print(
        "ETAPA 06 - PREVISAO DE PRECIPITACAO"
    )
    print("=" * 75)

    # Verificar BD antes de iniciar as consultas.
    validar_tabela(
        force=args.force
    )

    # Recolher todos os dados antes de escrever na BD.
    registos = recolher_previsoes()

    validar_resultados(registos)

    # Guardar tudo numa unica transaccao.
    guardar_previsoes(
        registos,
        force=args.force
    )

    print("\n" + "=" * 75)
    print(
        "[SUCESSO] PREVISOES GUARDADAS NA MARIA DB"
    )
    print("=" * 75)


if __name__ == "__main__":
    main()
