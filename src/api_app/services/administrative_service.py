import json
from functools import lru_cache
from pathlib import Path

from pyproj import Geod
from shapely.geometry import Point, shape
from sqlalchemy import text

from db import engine


ADMINISTRATIVE_DATA = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "raw"
    / "geografia"
    / "limites_administrativos_osm.geojson"
)

GEOD = Geod(ellps="WGS84")
RISK_LABELS = {
    1: "Baixo",
    2: "Moderado",
    3: "Alto",
    4: "Muito alto",
}


@lru_cache(maxsize=1)
def _load_regions() -> tuple[dict, ...]:
    collection = json.loads(
        ADMINISTRATIVE_DATA.read_text(encoding="utf-8")
    )
    regions = []

    for feature in collection["features"]:
        geometry = shape(feature["geometry"])
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Geometria administrativa inválida: "
                f"{feature['properties']['region_id']}"
            )

        properties = dict(feature["properties"])
        area_m2, _ = GEOD.geometry_area_perimeter(geometry)
        properties["area_km2"] = abs(area_m2) / 1_000_000
        regions.append({
            "feature": {
                **feature,
                "properties": properties,
            },
            "geometry": geometry,
        })

    municipalities = [
        region
        for region in regions
        if region["feature"]["properties"]["division_type"]
        == "municipality"
    ]
    for region in regions:
        properties = region["feature"]["properties"]
        if properties["division_type"] in ("province", "municipality"):
            continue
        point = region["geometry"].representative_point()
        parent = next(
            (
                municipality
                for municipality in municipalities
                if municipality["geometry"].covers(point)
            ),
            None,
        )
        if parent:
            properties["municipality_name"] = (
                parent["feature"]["properties"]["name"]
            )

    return tuple(regions)


def obter_regioes_administrativas() -> dict:
    return {
        "type": "FeatureCollection",
        "metadata": {
            "coordinate_reference_system": "OGC:CRS84",
            "source": "OpenStreetMap",
            "license": "ODbL-1.0",
            "updated_at": max(
                region["feature"]["properties"]["updated_at"]
                for region in _load_regions()
            ),
        },
        "features": [
            region["feature"]
            for region in _load_regions()
        ],
    }


def _find_region_at_point(longitude: float, latitude: float) -> dict:
    point = Point(longitude, latitude)
    matches = [
        region
        for region in _load_regions()
        if region["geometry"].covers(point)
    ]

    municipality = next(
        (
            region
            for region in matches
            if region["feature"]["properties"]["division_type"]
            == "municipality"
        ),
        None,
    )
    district = next(
        (
            region
            for region in matches
            if region["feature"]["properties"]["division_type"]
            == "urban_district"
        ),
        None,
    )

    return {
        "province": (
            "Luanda"
            if any(
                region["feature"]["properties"]["division_type"]
                == "province"
                for region in matches
            )
            else None
        ),
        "municipality": (
            municipality["feature"]["properties"]["name"]
            if municipality
            else None
        ),
        "district": (
            district["feature"]["properties"]["name"]
            if district
            else None
        ),
        "commune": None,
        "neighborhood": None,
    }


def obter_localizacao_administrativa(
    longitude: float,
    latitude: float,
) -> dict:
    return _find_region_at_point(longitude, latitude)


def _region_by_id(region_id: str) -> dict | None:
    return next(
        (
            region
            for region in _load_regions()
            if region["feature"]["properties"]["region_id"] == region_id
        ),
        None,
    )


def _point_in_region(region: dict, longitude: float, latitude: float) -> bool:
    return region["geometry"].covers(Point(longitude, latitude))


def _summarize_region(
    region: dict,
    rows: list,
    analysis_date,
) -> dict:
    geometry = region["geometry"]
    min_longitude, min_latitude, max_longitude, max_latitude = (
        geometry.bounds
    )
    selected = [
        row
        for row in rows
        if _point_in_region(
            region,
            float(row["longitude"]),
            float(row["latitude"]),
        )
    ]

    total_cells = len(selected)
    cells_with_susceptibility = sum(
        row["susceptibility"] is not None
        for row in selected
    )
    assessed = [
        row
        for row in selected
        if row["risk"] is not None
    ]
    risk_distribution: dict[int, dict] = {}

    for row in assessed:
        level = int(row["risk_level"])
        if level not in risk_distribution:
            risk_distribution[level] = {
                "level": level,
                "label": RISK_LABELS.get(level, "Desconhecido"),
                "count": 0,
            }
        risk_distribution[level]["count"] += 1

    risks = [float(row["risk"]) for row in assessed]
    return {
        "region": region["feature"]["properties"],
        "bounds": {
            "min_longitude": min_longitude,
            "min_latitude": min_latitude,
            "max_longitude": max_longitude,
            "max_latitude": max_latitude,
        },
        "analysis_date": (
            analysis_date.isoformat()
            if assessed and analysis_date is not None
            else None
        ),
        "total_cells": total_cells,
        "assessed_cells": len(assessed),
        "risk_coverage_pct": (
            len(assessed) / total_cells * 100
            if total_cells
            else None
        ),
        "susceptibility_cells": cells_with_susceptibility,
        "susceptibility_coverage_pct": (
            cells_with_susceptibility / total_cells * 100
            if total_cells
            else None
        ),
        "risk_class_distribution": sorted(
            risk_distribution.values(),
            key=lambda item: item["level"],
        ),
        "average_risk": sum(risks) / len(risks) if risks else None,
        "maximum_risk": max(risks) if risks else None,
    }


def obter_estatisticas_regiao(
    region_id: str,
    analysis_date=None,
) -> dict | None:
    region = _region_by_id(region_id)
    if region is None:
        return None

    geometry = region["geometry"]
    min_longitude, min_latitude, max_longitude, max_latitude = (
        geometry.bounds
    )

    with engine.connect() as connection:
        if analysis_date is None:
            analysis_date = connection.execute(
                text("SELECT MAX(data_risco) FROM risco_diario")
            ).scalar_one_or_none()

        rows = connection.execute(
            text("""
                SELECT
                    c.latitude,
                    c.longitude,
                    c.susceptibilidade AS susceptibility,
                    r.risco AS risk,
                    r.nivel_risco AS risk_level
                FROM celulas AS c
                LEFT JOIN risco_diario AS r
                    ON r.celula_id = c.id
                    AND r.data_risco = :analysis_date
                WHERE c.latitude BETWEEN :min_latitude AND :max_latitude
                    AND c.longitude BETWEEN :min_longitude AND :max_longitude
            """),
            {
                "analysis_date": analysis_date,
                "min_latitude": min_latitude,
                "max_latitude": max_latitude,
                "min_longitude": min_longitude,
                "max_longitude": max_longitude,
            },
        ).mappings().all()

    return _summarize_region(region, rows, analysis_date)


def obter_rede_drenagem() -> dict:
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT
                    osm_id,
                    tipo,
                    nome,
                    ST_AsGeoJSON(geometria) AS geometry
                FROM rede_drenagem
                ORDER BY id
            """)
        ).mappings().all()

    features = []
    for row in rows:
        geometry = row["geometry"]
        if isinstance(geometry, bytes):
            geometry = geometry.decode("utf-8")
        if isinstance(geometry, str):
            geometry = json.loads(geometry)
        if geometry is None:
            continue

        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": {
                "osm_id": row["osm_id"],
                "type": row["tipo"],
                "name": row["nome"],
            },
        })

    return {
        "type": "FeatureCollection",
        "metadata": {"features": len(features)},
        "features": features,
    }
