
import time

import requests
from shapely.geometry import LineString
from sqlalchemy import text

from config import settings
from db import engine

# ============================================================
# CONFIGURAÇÕES
# ============================================================

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

USER_AGENT = "InundacoesLuanda/1.0"

TIPOS_DRENAGEM = {
    "river",
    "stream",
    "canal",
    "drain",
    "ditch",
}

TAMANHO_LOTE = 100
PAUSA_ENTRE_LOTES = 1.5
MAX_TENTATIVAS = 4


# ============================================================
# CONSULTA OPENSTREETMAP
# ============================================================

def construir_consulta():
    """
    Constrói uma consulta Overpass para obter
    cursos de água dentro da província de Luanda.
    """

    return """
    [out:json][timeout:180];

    relation
      ["boundary"="administrative"]
      ["admin_level"="4"]
      ["name"="Luanda"]->.limite;

    .limite map_to_area->.area_luanda;

    way
      ["waterway"~"^(river|stream|canal|drain|ditch)$"]
      (area.area_luanda);

    out tags geom;
    """


def consultar_openstreetmap():
    """
    Consulta a rede de drenagem no OpenStreetMap.

    Tenta diferentes servidores Overpass e utiliza
    espera progressiva em caso de falhas.
    """

    consulta = construir_consulta()

    headers = {
        "User-Agent": USER_AGENT
    }

    for url in OVERPASS_URLS:

        print(f"\n[INFO] Servidor Overpass: {url}")

        for tentativa in range(1, MAX_TENTATIVAS + 1):

            try:
                print(
                    f"[INFO] Tentativa {tentativa}/"
                    f"{MAX_TENTATIVAS}..."
                )

                resposta = requests.post(
                    url,
                    data={"data": consulta},
                    headers=headers,
                    timeout=240,
                )

                if resposta.status_code in (429, 502, 503, 504):
                    espera = min(30 * tentativa, 180)

                    print(
                        f"[AVISO] Servidor temporariamente "
                        f"indisponível ({resposta.status_code})."
                    )

                    if tentativa < MAX_TENTATIVAS:
                        print(
                            f"[INFO] Nova tentativa em {espera}s."
                        )
                        time.sleep(espera)
                        continue

                    break

                resposta.raise_for_status()

                dados = resposta.json()

                elementos = dados.get("elements", [])

                print(
                    f"[OK] Resposta recebida: "
                    f"{len(elementos)} elementos."
                )

                return elementos

            except requests.RequestException as erro:

                print(f"[AVISO] Erro de comunicação: {erro}")

                if tentativa < MAX_TENTATIVAS:
                    espera = min(15 * tentativa, 90)
                    time.sleep(espera)

            except ValueError as erro:

                print(
                    f"[ERRO] Resposta JSON inválida: {erro}"
                )
                break

    raise RuntimeError(
        "Não foi possível obter os dados do OpenStreetMap. "
        "Verifica a ligação à Internet e tenta novamente."
    )


# ============================================================
# TRATAMENTO DOS ELEMENTOS
# ============================================================

def processar_elemento(elemento):
    """
    Converte um elemento OSM numa estrutura preparada
    para ser armazenada no MariaDB.
    """

    tipo_elemento = elemento.get("type")

    # Esta implementação processa vias lineares.
    if tipo_elemento != "way":
        return None

    identificador = elemento.get("id")
    tags = elemento.get("tags", {})
    coordenadas = elemento.get("geometry", [])

    tipo_drenagem = tags.get("waterway")

    if tipo_drenagem not in TIPOS_DRENAGEM:
        return None

    if not identificador or len(coordenadas) < 2:
        return None

    pontos = []

    for ponto in coordenadas:

        latitude = ponto.get("lat")
        longitude = ponto.get("lon")

        if latitude is None or longitude is None:
            continue

        pontos.append(
            (float(longitude), float(latitude))
        )

    if len(pontos) < 2:
        return None

    try:
        linha = LineString(pontos)

        if linha.is_empty or not linha.is_valid:
            return None

        if linha.length == 0:
            return None

        nome = tags.get("name")

        return {
            "osm_id": f"way/{identificador}",
            "tipo": tipo_drenagem,
            "nome": nome,
            "wkt": linha.wkt,
        }

    except Exception:
        return None


# ============================================================
# GRAVAÇÃO NO MARIADB
# ============================================================

def guardar_lote(registos):
    """
    Guarda um lote de elementos na tabela rede_drenagem.

    Se um elemento já existir, atualiza os seus dados.
    """

    if not registos:
        return 0

    comando = text("""
        INSERT INTO rede_drenagem (
            osm_id,
            tipo,
            nome,
            geometria
        )
        VALUES (
            :osm_id,
            :tipo,
            :nome,
            ST_GeomFromText(:wkt, 4326)
        )
        ON DUPLICATE KEY UPDATE
            tipo = VALUES(tipo),
            nome = VALUES(nome),
            geometria = VALUES(geometria)
    """)

    with engine.begin() as conexao:

        conexao.execute(comando, registos)

    return len(registos)


# ============================================================
# PROCESSAMENTO PRINCIPAL
# ============================================================

def executar_recolha():

    print("=" * 60)
    print(" SISTEMA DE INUNDAÇÕES - LUANDA")
    print(" ETAPA 03: REDE DE DRENAGEM OPENSTREETMAP")
    print("=" * 60)

    print(f"\nBase de dados: {settings.database}")

    # 1. Obter dados reais do OSM.

    print("\n[INFO] A consultar rede de drenagem...")

    elementos = consultar_openstreetmap()

    total_elementos = len(elementos)

    print(
        f"\n[INFO] Elementos recebidos: {total_elementos}"
    )

    # 2. Processar os elementos.

    registos = []
    ids_processados = set()

    descartados = 0

    for elemento in elementos:

        registo = processar_elemento(elemento)

        if registo is None:
            descartados += 1
            continue

        osm_id = registo["osm_id"]

        if osm_id in ids_processados:
            continue

        ids_processados.add(osm_id)

        registos.append(registo)

    if not registos:
        raise RuntimeError(
            "Nenhuma via de drenagem válida foi encontrada. "
            "Nada foi inserido na base de dados."
        )

    print(
        f"[OK] Elementos lineares válidos: {len(registos)}"
    )

    print(
        f"[INFO] Elementos descartados: {descartados}"
    )

    # 3. Guardar progressivamente.

    total_guardados = 0

    total_lotes = (
        len(registos) + TAMANHO_LOTE - 1
    ) // TAMANHO_LOTE

    for inicio in range(0, len(registos), TAMANHO_LOTE):

        lote = registos[
            inicio:inicio + TAMANHO_LOTE
        ]

        numero_lote = (
            inicio // TAMANHO_LOTE
        ) + 1

        print(
            f"\n[INFO] Lote {numero_lote}/{total_lotes} "
            f"({len(lote)} elementos)"
        )

        quantidade = guardar_lote(lote)

        total_guardados += quantidade

        print(
            f"[OK] Lote guardado: {quantidade} elementos."
        )

        if numero_lote < total_lotes:
            time.sleep(PAUSA_ENTRE_LOTES)

    return total_guardados


# ============================================================
# VERIFICAÇÃO DOS RESULTADOS
# ============================================================

def verificar_resultados():

    consulta = text("""
        SELECT
            COUNT(*) AS total,
            COUNT(DISTINCT tipo) AS tipos,
            SUM(tipo = 'river') AS rios,
            SUM(tipo = 'stream') AS riachos,
            SUM(tipo = 'canal') AS canais,
            SUM(tipo = 'drain') AS drenagens,
            SUM(tipo = 'ditch') AS valas,
            SUM(nome IS NOT NULL AND nome <> '') AS com_nome
        FROM rede_drenagem
    """)

    with engine.connect() as conexao:

        resultado = conexao.execute(
            consulta
        ).mappings().first()

    print("\n========== RESULTADO DA DRENAGEM ==========")

    print(f"Total de elementos: {resultado['total']}")
    print(f"Tipos encontrados: {resultado['tipos']}")
    print(f"Rios: {resultado['rios']}")
    print(f"Riachos: {resultado['riachos']}")
    print(f"Canais: {resultado['canais']}")
    print(f"Drenagens: {resultado['drenagens']}")
    print(f"Valas: {resultado['valas']}")
    print(f"Elementos com nome: {resultado['com_nome']}")

    print("===========================================")


# ============================================================
# EXECUÇÃO
# ============================================================

def main():

    try:

        total = executar_recolha()

        print(
            f"\n[SUCESSO] Elementos processados e "
            f"guardados/atualizados: {total}"
        )

        verificar_resultados()

        print("\n[SUCESSO] Etapa 03 concluída.")

    except Exception as erro:

        print(f"\n[ERRO] {erro}")

        raise


if __name__ == "__main__":
    main()
