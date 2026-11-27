
"""
ETAPA 02 — GRELHA GEOGRÁFICA E ALTITUDE

1. Obtém o limite administrativo de Luanda no OpenStreetMap.
2. Constrói uma grelha com resolução configurável.
3. Consulta altitudes reais na API Open-Meteo.
4. Guarda cada lote imediatamente no MariaDB.
5. Permite retomar o processamento após interrupções.

Execução:
    python .\src\02_grelha_altitude.py
"""

import math
import time

import requests
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union
from shapely.prepared import prep
from sqlalchemy import text

from config import settings
from db import engine

# ============================================================
# CONFIGURAÇÕES
# ============================================================

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"

GRID_SIZE_METERS = 2000

# Lotes pequenos para reduzir a probabilidade de HTTP 429.
BATCH_SIZE = 25

# Intervalo entre pedidos.
REQUEST_PAUSE_SECONDS = 5

# Limite aproximado, utilizado apenas se o OSM não devolver
# um limite administrativo utilizável.
FALLBACK_BBOX = {
    "min_lat": -9.2,
    "max_lat": -8.4,
    "min_lon": 12.9,
    "max_lon": 13.9,
}

USER_AGENT = "InundacoesLuanda/1.0 (projeto academico)"


# ============================================================
# 1. OBTER LIMITE ADMINISTRATIVO
# ============================================================

def obter_limite_luanda():
    """
    Obtém a relação administrativa da província de Luanda.

    Reconstrói o polígono através dos segmentos exteriores
    e interiores da relação OSM.
    """

    query = """
    [out:json][timeout:120];
    relation
      ["boundary"="administrative"]
      ["admin_level"="4"]
      ["name"="Luanda"];
    out geom;
    """

    print("[INFO] A consultar o limite administrativo de Luanda...")

    response = requests.post(
        OVERPASS_URL,
        data={"data": query},
        headers={"User-Agent": USER_AGENT},
        timeout=180,
    )

    response.raise_for_status()

    data = response.json()

    relations = [
        element
        for element in data.get("elements", [])
        if element.get("type") == "relation"
    ]

    if not relations:
        print(
            "[AVISO] Limite administrativo não encontrado. "
            "Será utilizada a BBOX aproximada."
        )

        return criar_poligono_fallback(), "BBOX_APROXIMADA"

    candidatos = []

    for relation in relations:

        outer_lines = []
        inner_lines = []

        for member in relation.get("members", []):

            if member.get("type") != "way":
                continue

            geometry = member.get("geometry", [])

            coordinates = [
                (point["lon"], point["lat"])
                for point in geometry
                if "lon" in point and "lat" in point
            ]

            if len(coordinates) < 2:
                continue

            line = LineString(coordinates)

            if member.get("role") == "outer":
                outer_lines.append(line)

            elif member.get("role") == "inner":
                inner_lines.append(line)

        if not outer_lines:
            continue

        outer_polygons = list(
            polygonize(unary_union(outer_lines))
        )

        if not outer_polygons:
            continue

        outer_geometry = unary_union(outer_polygons)

        if inner_lines:

            inner_polygons = list(
                polygonize(unary_union(inner_lines))
            )

            if inner_polygons:
                inner_geometry = unary_union(inner_polygons)

                outer_geometry = outer_geometry.difference(
                    inner_geometry
                )

        if not outer_geometry.is_empty:
            candidatos.append(outer_geometry)

    if not candidatos:
        print(
            "[AVISO] Não foi possível reconstruir o limite OSM. "
            "Será utilizada a BBOX aproximada."
        )

        return criar_poligono_fallback(), "BBOX_APROXIMADA"

    limite = max(
        candidatos,
        key=lambda geometry: geometry.area
    )

    print("[OK] Limite administrativo obtido do OpenStreetMap.")

    return limite, "OPENSTREETMAP"


def criar_poligono_fallback():
    """Cria um polígono aproximado a partir da BBOX."""

    b = FALLBACK_BBOX

    return Polygon([
        (b["min_lon"], b["min_lat"]),
        (b["max_lon"], b["min_lat"]),
        (b["max_lon"], b["max_lat"]),
        (b["min_lon"], b["max_lat"]),
        (b["min_lon"], b["min_lat"]),
    ])


# ============================================================
# 2. CONSTRUIR A GRELHA
# ============================================================

def construir_grelha(limite):
    """
    Cria células aproximadamente quadradas.

    O centro de cada célula tem de estar dentro do limite
    administrativo da província.
    """

    print(
        f"[INFO] A construir grelha de "
        f"{GRID_SIZE_METERS} metros..."
    )

    min_lon, min_lat, max_lon, max_lat = limite.bounds

    latitude_media = (min_lat + max_lat) / 2

    metros_por_grau_lat = 111320

    metros_por_grau_lon = (
        111320 * math.cos(math.radians(latitude_media))
    )

    passo_lat = GRID_SIZE_METERS / metros_por_grau_lat
    passo_lon = GRID_SIZE_METERS / metros_por_grau_lon

    metade_lat = passo_lat / 2
    metade_lon = passo_lon / 2

    limite_preparado = prep(limite)

    celulas = []

    latitude = min_lat + metade_lat

    while latitude <= max_lat:

        longitude = min_lon + metade_lon

        while longitude <= max_lon:

            centro = Point(longitude, latitude)

            if limite_preparado.contains(centro):

                geometria = Polygon([
                    (
                        longitude - metade_lon,
                        latitude - metade_lat,
                    ),
                    (
                        longitude + metade_lon,
                        latitude - metade_lat,
                    ),
                    (
                        longitude + metade_lon,
                        latitude + metade_lat,
                    ),
                    (
                        longitude - metade_lon,
                        latitude + metade_lat,
                    ),
                    (
                        longitude - metade_lon,
                        latitude - metade_lat,
                    ),
                ])

                codigo = (
                    f"LUANDA_{latitude:.5f}_{longitude:.5f}"
                )

                celulas.append({
                    "codigo": codigo,
                    "latitude": round(latitude, 7),
                    "longitude": round(longitude, 7),
                    "wkt": geometria.wkt,
                })

            longitude += passo_lon

        latitude += passo_lat

    print(
        f"[OK] Células geográficas geradas: {len(celulas)}"
    )

    return celulas


# ============================================================
# 3. GUARDAR CÉLULAS NO MARIADB
# ============================================================

def guardar_celulas(celulas):
    """
    Insere ou actualiza células no MariaDB.

    ST_GeomFromText associa SRID 4326 à geometria.

    O código único permite executar novamente o script
    sem duplicar as células.
    """

    if not celulas:
        return

    comando = text("""
        INSERT INTO celulas (
            codigo,
            latitude,
            longitude,
            altitude_m,
            geometria
        )
        VALUES (
            :codigo,
            :latitude,
            :longitude,
            :altitude,
            ST_GeomFromText(:wkt, 4326)
        )
        ON DUPLICATE KEY UPDATE
            latitude = VALUES(latitude),
            longitude = VALUES(longitude),
            altitude_m = VALUES(altitude_m),
            geometria = VALUES(geometria)
    """)

    total = len(celulas)

    for inicio in range(0, total, BATCH_SIZE):

        lote = celulas[inicio:inicio + BATCH_SIZE]

        parametros = [
            {
                "codigo": celula["codigo"],
                "latitude": celula["latitude"],
                "longitude": celula["longitude"],
                "altitude": celula["altitude"],
                "wkt": celula["wkt"],
            }
            for celula in lote
        ]

        with engine.begin() as connection:
            connection.execute(comando, parametros)

        processadas = min(inicio + len(lote), total)

        print(
            f"[INFO] Células guardadas: "
            f"{processadas}/{total}"
        )

    print("[OK] Lote guardado no MariaDB.")


# ============================================================
# 4. CONSULTAR ALTITUDES
# ============================================================

def consultar_altitudes(celulas):
    """
    Consulta altitudes reais em lotes de até 25 coordenadas.

    Características:
    - Recupera células já processadas.
    - Respeita Retry-After em HTTP 429.
    - Utiliza espera exponencial.
    - Guarda imediatamente cada lote.
    - Não inventa valores para respostas inválidas.
    """

    # Recuperar células que já possuem altitude.
    with engine.connect() as connection:

        existentes = set(
            connection.execute(
                text("""
                    SELECT codigo
                    FROM celulas
                    WHERE altitude_m IS NOT NULL
                """)
            ).scalars().all()
        )

    pendentes = [
        celula
        for celula in celulas
        if celula["codigo"] not in existentes
    ]

    total = len(pendentes)

    if total == 0:
        print(
            "[OK] Todas as células já possuem altitude."
        )
        return 0

    numero_lotes = math.ceil(total / BATCH_SIZE)

    total_guardado = 0

    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT
    })

    try:

        for inicio in range(0, total, BATCH_SIZE):

            lote = pendentes[inicio:inicio + BATCH_SIZE]

            latitudes = ",".join(
                str(c["latitude"])
                for c in lote
            )

            longitudes = ",".join(
                str(c["longitude"])
                for c in lote
            )

            parametros = {
                "latitude": latitudes,
                "longitude": longitudes,
            }

            numero_lote = inicio // BATCH_SIZE + 1

            print(
                f"\n[INFO] Lote {numero_lote}/{numero_lotes} "
                f"({len(lote)} coordenadas)"
            )

            dados = None

            for tentativa in range(1, 5):

                try:

                    response = session.get(
                        ELEVATION_URL,
                        params=parametros,
                        timeout=90,
                    )

                    # Limite de pedidos da API.
                    if response.status_code == 429:

                        retry_after = response.headers.get(
                            "Retry-After"
                        )

                        try:
                            espera = float(retry_after)
                        except (TypeError, ValueError):
                            espera = min(
                                60 * (2 ** (tentativa - 1)),
                                300,
                            )

                        if tentativa == 4:
                            response.raise_for_status()

                        print(
                            "[AVISO] Limite da API atingido. "
                            f"A aguardar {espera:.0f} segundos."
                        )

                        time.sleep(espera)
                        continue

                    response.raise_for_status()

                    dados = response.json()

                    break

                except requests.RequestException as erro:

                    if tentativa == 4:
                        raise RuntimeError(
                            f"Falha definitiva no lote "
                            f"{numero_lote}: {erro}"
                        ) from erro

                    espera = 10 * (2 ** (tentativa - 1))

                    print(
                        f"[AVISO] Erro na API: {erro}. "
                        f"Nova tentativa em {espera} segundos."
                    )

                    time.sleep(espera)

            if dados is None:
                raise RuntimeError(
                    f"Não foi possível obter o lote {numero_lote}."
                )

            altitudes = dados.get("elevation")

            if not isinstance(altitudes, list):
                raise RuntimeError(
                    "Resposta inválida da API de elevação: "
                    f"{dados}"
                )

            if len(altitudes) != len(lote):
                raise RuntimeError(
                    "A quantidade de altitudes recebidas "
                    "é diferente da quantidade de coordenadas."
                )

            resultados_lote = []

            for celula, altitude in zip(lote, altitudes):

                if altitude is None:
                    continue

                resultados_lote.append({
                    **celula,
                    "altitude": float(altitude),
                })

            # Guardar imediatamente o lote recebido.
            if resultados_lote:

                guardar_celulas(resultados_lote)

                total_guardado += len(resultados_lote)

            print(
                f"[OK] Lote {numero_lote} concluído. "
                f"Altitudes válidas: {len(resultados_lote)}."
            )

            time.sleep(REQUEST_PAUSE_SECONDS)

    finally:
        session.close()

    print(
        f"\n[OK] Novas células guardadas: {total_guardado}"
    )

    return total_guardado


# ============================================================
# 5. VERIFICAR RESULTADOS
# ============================================================

def verificar_resultados():

    with engine.connect() as connection:

        total = connection.execute(
            text("SELECT COUNT(*) FROM celulas")
        ).scalar()

        total_com_altitude = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM celulas
                WHERE altitude_m IS NOT NULL
            """)
        ).scalar()

        total_sem_altitude = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM celulas
                WHERE altitude_m IS NULL
            """)
        ).scalar()

        (
            altitude_minima,
            altitude_maxima,
            altitude_media,
        ) = connection.execute(
            text("""
                SELECT
                    MIN(altitude_m),
                    MAX(altitude_m),
                    AVG(altitude_m)
                FROM celulas
                WHERE altitude_m IS NOT NULL
            """)
        ).one()

    print("\n========== RESULTADO DA GRELHA ==========")

    print(f"Total de células na base: {total}")
    print(f"Células com altitude: {total_com_altitude}")
    print(f"Células sem altitude: {total_sem_altitude}")

    print(f"Altitude mínima: {altitude_minima} m")
    print(f"Altitude máxima: {altitude_maxima} m")
    print(f"Altitude média: {altitude_media} m")

    print("=========================================")


# ============================================================
# 6. EXECUÇÃO PRINCIPAL
# ============================================================

def main():

    print("=" * 55)
    print(" SISTEMA DE INUNDAÇÕES - LUANDA")
    print(" ETAPA 02: GRELHA GEOGRÁFICA E ALTITUDE")
    print("=" * 55)

    print(f"\nBase de dados: {settings.database}")

    print(
        f"Resolução: {GRID_SIZE_METERS} metros"
    )

    limite, fonte = obter_limite_luanda()

    print(f"Fonte do limite: {fonte}")

    if fonte == "BBOX_APROXIMADA":
        print(
            "[AVISO] Os resultados espaciais utilizarão "
            "um limite aproximado, não um limite oficial."
        )

    celulas = construir_grelha(limite)

    if not celulas:
        raise RuntimeError(
            "Nenhuma célula foi gerada. "
            "Verificar o limite geográfico e a resolução."
        )

    consultar_altitudes(celulas)

    verificar_resultados()

    print("\n[SUCESSO] Etapa 02 concluída.")


# ============================================================
# PONTO DE ENTRADA
# ============================================================

if __name__ == "__main__":

    try:
        main()

    except Exception as erro:

        print(f"\n[ERRO] {erro}")

        raise
