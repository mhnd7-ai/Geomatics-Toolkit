"""Editable version 1 starter documents. Save alongside the example data."""

TEMPLATES = [
    {
        "version": 1,
        "steps": [
            {
                "id": "read",
                "operation": "import_survey",
                "params": {"source": "survey_points.csv", "epsg": 32635},
            },
            {
                "id": "check",
                "operation": "validate",
                "params": {"layer": {"step": "read", "output": "layer"}},
            },
            {
                "id": "save",
                "operation": "export_gpkg",
                "params": {
                    "layer": {"step": "check", "output": "layer"},
                    "destination": "validated.gpkg",
                },
            },
        ],
    },
    {
        "version": 1,
        "steps": [
            {
                "id": "read",
                "operation": "import_survey",
                "params": {"source": "survey_points.csv", "epsg": 32635},
            },
            {
                "id": "check",
                "operation": "validate",
                "params": {"layer": {"step": "read", "output": "layer"}},
            },
            {
                "id": "project",
                "operation": "transform",
                "params": {"layer": {"step": "check", "output": "layer"}, "epsg": 4326},
            },
            {
                "id": "save",
                "operation": "export_gpkg",
                "params": {
                    "layer": {"step": "project", "output": "layer"},
                    "destination": "points.gpkg",
                },
            },
        ],
    },
    {
        "version": 1,
        "steps": [
            {
                "id": "revisit",
                "operation": "compare",
                "params": {
                    "reference": "survey_points.csv",
                    "observed": "revisit_points.csv",
                    "epsg": 32635,
                    "vertical_datum": "Shared synthetic benchmark",
                    "horizontal_m": 0.03,
                    "vertical_m": 0.02,
                },
            },
            {
                "id": "report",
                "operation": "write_csv",
                "params": {
                    "rows": {"step": "revisit", "output": "rows"},
                    "destination": "repeat_report.csv",
                },
            },
        ],
    },
    {
        "version": 1,
        "steps": [
            {
                "id": "areas",
                "operation": "load_layer",
                "params": {
                    "source": "neighborhood_services.gpkg",
                    "name": "neighborhoods",
                },
            },
            {
                "id": "points",
                "operation": "load_layer",
                "params": {"source": "neighborhood_services.gpkg", "name": "schools"},
            },
            {
                "id": "counts",
                "operation": "count_services",
                "params": {
                    "areas": {"step": "areas", "output": "layer"},
                    "services": {"step": "points", "output": "layer"},
                },
            },
            {
                "id": "stats",
                "operation": "indicators",
                "params": {
                    "layer": {"step": "counts", "output": "layer"},
                    "population": "population",
                    "count": "service_count",
                },
            },
            {
                "id": "measure",
                "operation": "measure",
                "params": {"layer": {"step": "stats", "output": "layer"}},
            },
            {
                "id": "save",
                "operation": "export_gpkg",
                "params": {
                    "layer": {"step": "measure", "output": "layer"},
                    "destination": "districts.gpkg",
                },
            },
            {
                "id": "table",
                "operation": "export_csv",
                "params": {
                    "layer": {"step": "stats", "output": "layer"},
                    "destination": "districts.csv",
                },
            },
        ],
    },
    {
        "version": 1,
        "steps": [
            {
                "id": "read",
                "operation": "load_layer",
                "params": {"source": "qgis_field_practice.gpkg", "name": "alignment"},
            },
            {
                "id": "measure",
                "operation": "measure",
                "params": {"layer": {"step": "read", "output": "layer"}},
            },
            {
                "id": "save",
                "operation": "export_csv",
                "params": {
                    "layer": {"step": "measure", "output": "layer"},
                    "destination": "lengths.csv",
                },
            },
            {
                "id": "readArea",
                "operation": "load_layer",
                "params": {"source": "qgis_field_practice.gpkg", "name": "parcel"},
            },
            {
                "id": "measureArea",
                "operation": "measure",
                "params": {"layer": {"step": "readArea", "output": "layer"}},
            },
            {
                "id": "saveArea",
                "operation": "export_csv",
                "params": {
                    "layer": {"step": "measureArea", "output": "layer"},
                    "destination": "areas.csv",
                },
            },
        ],
    },
]
