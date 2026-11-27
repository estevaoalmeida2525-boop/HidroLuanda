import json
import unittest
from pathlib import Path

from shapely.geometry import shape

from api_app.services import administrative_service
from api_app.main import app


class AdministrativeServiceTests(unittest.TestCase):
    def test_geojson_contains_valid_source_boundaries(self):
        collection = administrative_service.obter_regioes_administrativas()
        self.assertEqual(collection["type"], "FeatureCollection")
        self.assertEqual(collection["metadata"]["license"], "ODbL-1.0")

        divisions = {
            feature["properties"]["division_type"]
            for feature in collection["features"]
        }
        self.assertIn("province", divisions)
        self.assertIn("municipality", divisions)
        self.assertIn("urban_district", divisions)

        for feature in collection["features"]:
            geometry = shape(feature["geometry"])
            self.assertTrue(geometry.is_valid)
            self.assertGreater(feature["properties"]["area_km2"], 0)

    def test_cell_point_is_identified_by_real_municipality_polygon(self):
        municipality = next(
            region
            for region in administrative_service._load_regions()
            if region["feature"]["properties"]["division_type"]
            == "municipality"
        )
        point = municipality["geometry"].representative_point()

        location = administrative_service.obter_localizacao_administrativa(
            point.x,
            point.y,
        )

        self.assertEqual(location["province"], "Luanda")
        self.assertEqual(
            location["municipality"],
            municipality["feature"]["properties"]["name"],
        )
        self.assertIsNone(location["commune"])
        self.assertIsNone(location["neighborhood"])

    def test_missing_risk_stays_null_and_zero_risk_stays_zero(self):
        region = administrative_service._region_by_id(
            "osm:relation:8665098"
        )
        point = region["geometry"].representative_point()
        rows = [
            {
                "longitude": point.x,
                "latitude": point.y,
                "susceptibility": 0.4,
                "risk": 0.0,
                "risk_level": 1,
            },
            {
                "longitude": point.x,
                "latitude": point.y,
                "susceptibility": None,
                "risk": None,
                "risk_level": None,
            },
        ]

        result = administrative_service._summarize_region(
            region,
            rows,
            None,
        )

        self.assertEqual(result["total_cells"], 2)
        self.assertEqual(result["assessed_cells"], 1)
        self.assertEqual(result["risk_coverage_pct"], 50)
        self.assertEqual(result["susceptibility_coverage_pct"], 50)
        self.assertEqual(result["average_risk"], 0)
        self.assertEqual(result["maximum_risk"], 0)
        self.assertEqual(result["risk_class_distribution"][0]["count"], 1)

        no_risk = administrative_service._summarize_region(region, [], None)
        self.assertIsNone(no_risk["risk_coverage_pct"])
        self.assertIsNone(no_risk["average_risk"])
        self.assertIsNone(no_risk["maximum_risk"])

    def test_source_metadata_documents_license_and_missing_levels(self):
        source_file = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "raw"
            / "geografia"
            / "fontes_limites_administrativos.json"
        )
        source = json.loads(source_file.read_text(encoding="utf-8"))
        self.assertEqual(source["license"], "Open Data Commons Open Database License (ODbL) 1.0")
        self.assertEqual(source["coverage"]["communes"], 0)
        self.assertEqual(source["coverage"]["neighborhoods"], 0)

    def test_api_exposes_the_administrative_endpoints(self):
        paths = app.openapi()["paths"]
        self.assertIn("/api/v1/administrative/regions", paths)
        self.assertIn(
            "/api/v1/administrative/regions/{region_id}/statistics",
            paths,
        )
        self.assertIn("/api/v1/administrative/drainage", paths)


if __name__ == "__main__":
    unittest.main()
