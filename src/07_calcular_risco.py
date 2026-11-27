
from __future__ import annotations

import argparse
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from sqlalchemy import text

from db import engine

# ============================================================
# CONFIGURACAO DO MODELO
# ============================================================

PESO_CHUVA_24H = 0.60
PESO_CHUVA_1H = 0.40

NIVEIS_RISCO = {
    1: "Baixo",
    2: "Moderado",
    3: "Alto",
    4: "Muito alto",
}


# ============================================================
# NORMALIZACAO DOS INDICADORES
# ============================================================

def normalizar_precipitacao(
    valor: float,
    p90: float,
    p95: float,
    p99: float,
) -> float:
    """
    Normaliza a precipitacao entre 0 e 1 usando P90, P95 e P99.

    <= P90: 0
    P90-P95: 0 ate 0.5
    P95-P99: 0.5 ate 1
    >= P99: 1
    """

    if p95 <= p90 or p99 <= p95:
        raise ValueError(
            "Os limiares devem cumprir P90 < P95 < P99."
        )

    if valor < 0:
        raise ValueError(
            f"Precipitacao negativa encontrada: {valor}"
        )

    if valor <= p90:
        resultado = 0.0

    elif valor <= p95:
        resultado = (
            0.5 * (valor - p90) / (p95 - p90)
        )

    elif valor < p99:
        resultado = (
            0.5
            + 0.5 * (valor - p95) / (p99 - p95)
        )

    else:
        resultado = 1.0

    return max(0.0, min(1.0, resultado))


# ============================================================
# CLASSIFICACAO DO RISCO
# ============================================================

def classificar_risco(risco: float) -> int:

    if not 0 <= risco <= 1:
        raise ValueError(
            f"Indice de risco fora do intervalo: {risco}"
        )

    if risco < 0.25:
        return 1

    if risco < 0.50:
        return 2

    if risco < 0.75:
        return 3

    return 4


# ============================================================
# ARGUMENTOS
# ============================================================

def obter_argumentos():

    parser = argparse.ArgumentParser(
        description=(
            "Calcula o indice relativo diario de risco "
            "de inundacao para Luanda."
        )
    )

    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Grava os resultados na base de dados.",
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Substitui resultados existentes para as "
            "mesmas celulas e datas da previsao."
        ),
    )

    args = parser.parse_args()

    if args.force and not args.aplicar:
        parser.error(
            "--force exige tambem o argumento --aplicar."
        )

    return args


# ============================================================
# CARREGAR LIMIARES
# ============================================================

def carregar_limiares(conn):

    registos = conn.execute(text("""
        SELECT
            periodo_horas,
            percentil_90,
            percentil_95,
            percentil_99
        FROM limiares_chuva
        WHERE periodo_horas IN (1, 24)
        ORDER BY periodo_horas
    """)).mappings().all()

    limiares = {}

    for r in registos:

        periodo = int(r["periodo_horas"])

        limiares[periodo] = {
            "p90": float(r["percentil_90"]),
            "p95": float(r["percentil_95"]),
            "p99": float(r["percentil_99"]),
        }

    for periodo in (1, 24):

        if periodo not in limiares:
            raise RuntimeError(
                f"Limiares de {periodo} horas nao encontrados."
            )

        valores = limiares[periodo]

        if not (
            valores["p90"]
            < valores["p95"]
            < valores["p99"]
        ):
            raise RuntimeError(
                f"Ordem invalida dos percentis para "
                f"{periodo} horas."
            )

    return limiares


# ============================================================
# CARREGAR DADOS PARA CALCULO
# ============================================================

def carregar_dados(conn):

    registos = conn.execute(text("""
        SELECT
            p.celula_id,
            p.data_previsao,
            p.precipitacao_mm,
            p.precipitacao_max_horaria_mm,
            p.chuva_antecedente_3d_mm,
            p.chuva_antecedente_7d_mm,
            p.chuva_antecedente_14d_mm,
            c.susceptibilidade

        FROM previsao_chuva p

        INNER JOIN celulas c
            ON c.id = p.celula_id

        WHERE c.susceptibilidade IS NOT NULL

        ORDER BY
            p.data_previsao,
            p.celula_id
    """)).mappings().all()

    if not registos:
        raise RuntimeError(
            "Nenhuma previsao encontrada para celulas "
            "com susceptibilidade valida."
        )

    return registos


# ============================================================
# VALIDAR DADOS
# ============================================================

def validar_dados(registos):

    chaves = set()
    datas = set()
    celulas = set()

    for r in registos:

        chave = (
            int(r["celula_id"]),
            r["data_previsao"],
        )

        if chave in chaves:
            raise RuntimeError(
                f"Previsao duplicada: {chave}"
            )

        chaves.add(chave)

        celulas.add(int(r["celula_id"]))
        datas.add(r["data_previsao"])

        campos_obrigatorios = [
            "precipitacao_mm",
            "precipitacao_max_horaria_mm",
            "susceptibilidade",
        ]

        for campo in campos_obrigatorios:

            if r[campo] is None:
                raise RuntimeError(
                    f"Campo {campo} nulo na previsao {chave}."
                )

        susceptibilidade = float(
            r["susceptibilidade"]
        )

        if not 0 <= susceptibilidade <= 1:
            raise RuntimeError(
                f"Susceptibilidade invalida na celula "
                f"{r['celula_id']}: {susceptibilidade}"
            )

        for campo in (
            "precipitacao_mm",
            "precipitacao_max_horaria_mm",
            "chuva_antecedente_3d_mm",
            "chuva_antecedente_7d_mm",
            "chuva_antecedente_14d_mm",
        ):

            valor = r[campo]

            if valor is not None and float(valor) < 0:
                raise RuntimeError(
                    f"Valor negativo em {campo}, "
                    f"celula {r['celula_id']}."
                )

    total_esperado = len(celulas) * len(datas)

    if len(registos) != total_esperado:
        raise RuntimeError(
            "Cobertura incompleta: "
            f"{len(registos)} registos encontrados, "
            f"{total_esperado} esperados."
        )

    return {
        "celulas": celulas,
        "datas": sorted(datas),
    }


# ============================================================
# CALCULAR INDICES
# ============================================================

def calcular_resultados(registos, limiares):

    resultados = []

    for r in registos:

        chuva_24h = float(
            r["precipitacao_mm"]
        )

        chuva_1h = float(
            r["precipitacao_max_horaria_mm"]
        )

        susceptibilidade = float(
            r["susceptibilidade"]
        )

        perigo_24h = normalizar_precipitacao(
            chuva_24h,
            **limiares[24],
        )

        perigo_1h = normalizar_precipitacao(
            chuva_1h,
            **limiares[1],
        )

        perigo = (
            PESO_CHUVA_24H * perigo_24h
            + PESO_CHUVA_1H * perigo_1h
        )

        perigo = max(0.0, min(1.0, perigo))

        risco = susceptibilidade * perigo

        nivel = classificar_risco(risco)

        resultados.append({
            "celula_id": int(r["celula_id"]),
            "data_risco": r["data_previsao"],
            "perigo": round(perigo, 6),
            "susceptibilidade": round(
                susceptibilidade, 6
            ),
            "risco": round(risco, 6),
            "nivel_risco": nivel,
            "precipitacao_prevista_mm": round(
                chuva_24h, 3
            ),
        })

    return resultados


# ============================================================
# DIAGNOSTICO DOS RESULTADOS
# ============================================================

def apresentar_resultados(resultados, metadados):

    print("\n" + "=" * 90)
    print("RESULTADOS DO MODELO DE RISCO")
    print("=" * 90)

    print(
        f"\nCelulas: {len(metadados['celulas'])}"
    )

    print(
        f"Dias: {len(metadados['datas'])}"
    )

    print(
        f"Primeiro dia: {metadados['datas'][0]}"
    )

    print(
        f"Ultimo dia: {metadados['datas'][-1]}"
    )

    print(
        f"Total de resultados: {len(resultados)}"
    )

    perigos = [r["perigo"] for r in resultados]
    riscos = [r["risco"] for r in resultados]

    print("\nESTATISTICAS GERAIS")

    print(
        f"Perigo medio: "
        f"{statistics.mean(perigos):.6f}"
    )

    print(
        f"Perigo maximo: "
        f"{max(perigos):.6f}"
    )

    print(
        f"Risco medio: "
        f"{statistics.mean(riscos):.6f}"
    )

    print(
        f"Risco maximo: "
        f"{max(riscos):.6f}"
    )

    distribuicao = Counter(
        r["nivel_risco"]
        for r in resultados
    )

    print("\nDISTRIBUICAO DOS NIVEIS DE RISCO")

    for nivel in sorted(NIVEIS_RISCO):

        quantidade = distribuicao.get(nivel, 0)

        percentagem = (
            quantidade / len(resultados) * 100
        )

        print(
            f"Nivel {nivel} - "
            f"{NIVEIS_RISCO[nivel]:<12} "
            f"{quantidade:>6} "
            f"({percentagem:.2f}%)"
        )

    print("\nRESUMO POR DIA")

    por_dia = defaultdict(list)

    for r in resultados:
        por_dia[r["data_risco"]].append(r)

    for dia in sorted(por_dia):

        grupo = por_dia[dia]

        risco_medio = statistics.mean(
            r["risco"] for r in grupo
        )

        risco_maximo = max(
            r["risco"] for r in grupo
        )

        perigo_medio = statistics.mean(
            r["perigo"] for r in grupo
        )

        print(
            f"{dia} | "
            f"Perigo medio: {perigo_medio:.4f} | "
            f"Risco medio: {risco_medio:.4f} | "
            f"Risco maximo: {risco_maximo:.4f}"
        )

    print("\n10 MAIORES INDICES DE RISCO")

    maiores = sorted(
        resultados,
        key=lambda r: r["risco"],
        reverse=True,
    )[:10]

    for r in maiores:

        print(
            f"Celula {r['celula_id']:>5} | "
            f"{r['data_risco']} | "
            f"Risco: {r['risco']:.6f} | "
            f"Perigo: {r['perigo']:.6f} | "
            f"Susceptibilidade: "
            f"{r['susceptibilidade']:.6f} | "
            f"Nivel: "
            f"{NIVEIS_RISCO[r['nivel_risco']]}"
        )


# ============================================================
# VERIFICAR RESULTADOS EXISTENTES
# ============================================================

def contar_resultados_existentes(conn):

    return int(conn.execute(text("""
        SELECT COUNT(*)
        FROM risco_diario r

        INNER JOIN previsao_chuva p
            ON p.celula_id = r.celula_id
            AND p.data_previsao = r.data_risco

        INNER JOIN celulas c
            ON c.id = r.celula_id

        WHERE c.susceptibilidade IS NOT NULL
    """)).scalar() or 0)


# ============================================================
# GRAVAR RESULTADOS
# ============================================================

def gravar_resultados(resultados, datas, force):

    data_inicio = min(datas)
    data_fim = max(datas)

    with engine.begin() as conn:

        existentes = contar_resultados_existentes(conn)

        if existentes > 0 and not force:

            raise RuntimeError(
                f"Foram encontrados {existentes} resultados "
                "anteriores para as combinacoes calculadas. "
                "Utilize --force para os substituir."
            )

        if existentes > 0 and force:

            conn.execute(text("""
                DELETE r
                FROM risco_diario r

                INNER JOIN previsao_chuva p
                    ON p.celula_id = r.celula_id
                    AND p.data_previsao = r.data_risco

                INNER JOIN celulas c
                    ON c.id = r.celula_id

                WHERE c.susceptibilidade IS NOT NULL
                    AND p.data_previsao
                        BETWEEN :data_inicio AND :data_fim
            """), {
                "data_inicio": data_inicio,
                "data_fim": data_fim,
            })

        conn.execute(text("""
            INSERT INTO risco_diario (
                celula_id,
                data_risco,
                perigo,
                susceptibilidade,
                risco,
                nivel_risco,
                precipitacao_prevista_mm,
                calculado_em
            )
            VALUES (
                :celula_id,
                :data_risco,
                :perigo,
                :susceptibilidade,
                :risco,
                :nivel_risco,
                :precipitacao_prevista_mm,
                CURRENT_TIMESTAMP
            )
        """), resultados)

        gravados = conn.execute(text("""
            SELECT COUNT(*)
            FROM risco_diario
            WHERE data_risco
                BETWEEN :data_inicio AND :data_fim
        """), {
            "data_inicio": data_inicio,
            "data_fim": data_fim,
        }).scalar()

        return int(gravados or 0)


# ============================================================
# EXECUCAO PRINCIPAL
# ============================================================

def main():

    args = obter_argumentos()

    print("=" * 90)
    print("ETAPA 07 - MOTOR DE CALCULO DO RISCO DE INUNDACAO")
    print("=" * 90)

    print("\nModelo:")
    print("Perigo = 0.60 x perigo_24h + 0.40 x perigo_1h")
    print("Risco = susceptibilidade x perigo")

    print("\nModo:", "APLICACAO" if args.aplicar else "SIMULACAO")

    try:

        with engine.connect() as conn:

            limiares = carregar_limiares(conn)

            registos = carregar_dados(conn)

        metadados = validar_dados(registos)

        resultados = calcular_resultados(
            registos,
            limiares,
        )

        apresentar_resultados(
            resultados,
            metadados,
        )

        if not args.aplicar:

            print("\n" + "=" * 90)
            print("SIMULACAO CONCLUIDA")
            print("=" * 90)

            print(
                "\nNenhum dado foi gravado na base de dados."
            )

            print(
                "Para aplicar: "
                "python src/07_calcular_risco.py --aplicar"
            )

            return

        gravados = gravar_resultados(
            resultados,
            metadados["datas"],
            args.force,
        )

        print("\n" + "=" * 90)
        print("APLICACAO CONCLUIDA")
        print("=" * 90)

        print(
            f"Resultados gravados na BD: {len(resultados)}"
        )

        print(
            f"Registos de risco no periodo: {gravados}"
        )

    except Exception as erro:

        print("\nERRO NA ETAPA 07:")
        print(f"{type(erro).__name__}: {erro}")

        sys.exit(1)


if __name__ == "__main__":
    main()
