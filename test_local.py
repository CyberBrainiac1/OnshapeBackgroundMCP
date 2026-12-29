"""No network, login or Onshape document required. Run python -m unittest."""

import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("ONSHAPE_PERSONAL_OWNER", "a" * 24)
from configure import extract
from scope import ids, assert_target, personal_links
from session import BASE, START
from geometry import inspect_step
from worker import SUPPORTED
from server import SCHEMAS, run


class LocalTest(unittest.TestCase):
    def test_ownership(self):
        self.assertEqual(extract(START), "a" * 24)
        for link in [
            START.replace("resourceuserowner", "company"),
            START.replace("cad.onshape.com", "example.com"),
        ]:
            with self.assertRaises(ValueError):
                extract(link)
        with self.assertRaises(ValueError):
            ids("https://wrong.invalid/documents/" + "f" * 24)
        p = Mock(url=BASE + "/documents/" + "a" * 24 + "/w/" + "b" * 24)
        with self.assertRaises(ValueError):
            assert_target(p, {"workspaceId": "c" * 24})
        with self.assertRaises(ValueError):
            personal_links(p)

    def test_no_fallback(self):
        with patch("worker.session") as s:
            for args in ["frc-Team-1234", "1234 classroom", "FRC1234", "FRC Team 1234"]:
                with self.assertRaises(ValueError):
                    run("search_documents", {"query": args})
            with self.assertRaises(ValueError):
                run("unimplemented", {})
            s.assert_not_called()

    def test_registry(self):
        self.assertEqual(52, len(SCHEMAS))
        self.assertTrue(set(SUPPORTED).issubset(SCHEMAS))
        from jsonschema.validators import validator_for

        for name in SUPPORTED:
            validator_for(SCHEMAS[name]).check_schema(SCHEMAS[name])

    def test_recipes(self):
        from worker import dispatch
        import math

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("local_cad.MODELS", Path(tmp)),
            patch("worker.session") as s,
        ):
            first = dispatch(
                "local_model",
                {
                    "operations": [
                        {"op": "box", "name": "Plate", "size": [40, 20, 4]},
                        {
                            "op": "fillet",
                            "name": "Plate",
                            "edges": "vertical",
                            "radius": 2,
                        },
                        {"op": "cylinder", "name": "Bore", "radius": 3, "height": 10},
                        {"op": "cut", "name": "Plate", "tool": "Bore"},
                    ]
                },
            )
            self.assertAlmostEqual(
                first["bodies"]["Plate"]["volumeMm3"], 4 * (800 - 16 - 5 * math.pi)
            )
            new = dispatch(
                "local_model",
                {
                    "baseModelId": first["modelId"],
                    "operations": [
                        {"op": "position", "name": "Plate", "center": [3, 0, 0]},
                        {
                            "op": "linear_pattern",
                            "name": "Plate",
                            "vector": [0, 0, 5],
                            "count": 3,
                        },
                    ],
                },
            )
            self.assertEqual(new["verifiedSolids"], 3)
            self.assertEqual(
                dispatch(
                    "local_inspect", {"modelId": new["modelId"], "report": "bounds"}
                )["maxMm"],
                [23, 10, 12],
            )
            self.assertFalse(
                dispatch(
                    "local_inspect",
                    {"modelId": new["modelId"], "report": "interference"},
                )["overlaps"]
            )
            self.assertEqual(
                len(
                    dispatch("local_inspect", {"modelId": first["modelId"]})[
                        "operations"
                    ]
                ),
                4,
            )
            Path(first["step"]).write_bytes(b"changed")
            for mid in (first["modelId"], "../bad"):
                with self.assertRaises(ValueError):
                    dispatch("local_inspect", {"modelId": mid})
            s.assert_not_called()

    def test_profiles(self):
        from local_cad import local

        with tempfile.TemporaryDirectory() as tmp, patch("local_cad.MODELS", Path(tmp)):
            model = local(
                "local_model",
                {
                    "operations": [
                        {
                            "op": "revolve",
                            "name": "Hub",
                            "profile": [[2, 0], [5, 0], [5, 4], [2, 4]],
                        },
                        {"op": "chamfer", "name": "Hub", "distance": 0.25},
                        {
                            "op": "extrude",
                            "name": "Tab",
                            "profile": [[0, 0], [4, 0], [4, 4], [2, 6, 0, 4]],
                            "height": 1,
                        },
                        {
                            "op": "align",
                            "name": "Tab",
                            "target": "Hub",
                            "face": "top",
                            "gap": 1,
                        },
                        {
                            "op": "circular_pattern",
                            "name": "Tab",
                            "axis": [0, 1, 0],
                            "count": 4,
                            "angle": 90,
                        },
                    ]
                },
            )
            self.assertEqual(model["verifiedSolids"], 5)
            self.assertAlmostEqual(model["bodies"]["Tab"]["minMm"][2], 6)

    def test_export_replay(self):
        import cadquery as cq
        from local_cad import local

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("local_cad.ROOT", Path(tmp)),
            patch("local_cad.MODELS", Path(tmp) / "models"),
        ):
            src = Path(tmp) / "exports" / ("b" * 32 + ".step")
            src.parent.mkdir()
            cq.exporters.export(cq.Workplane("XY").box(10, 10, 10), str(src))
            model = local(
                "local_model",
                {
                    "operations": [
                        {"op": "from_export", "name": "Original", "exportId": "b" * 32}
                    ]
                },
            )
            self.assertAlmostEqual(model["bodies"]["Original"]["volumeMm3"], 1000)
            src.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "Source STEP changed"):
                local(
                    "local_model",
                    {
                        "baseModelId": model["modelId"],
                        "operations": [
                            {"op": "translate", "name": "Original", "vector": [1, 2, 3]}
                        ],
                    },
                )

    def test_geometry(self):
        import cadquery as cq

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "pair.step"
            first = cq.Workplane("XY").box(10, 10, 10).val()
            second = first.translate((15, 0, 0))
            cq.exporters.export(cq.Compound.makeCompound([first, second]), str(p))
            self.assertEqual(
                inspect_step(p, "get_bounding_box", {})["maxMm"], [20, 5, 5]
            )
            self.assertEqual(
                inspect_step(p, "check_assembly_interference", {})["overlaps"], []
            )
            data = inspect_step(p, "get_body_details", {})["bodies"][0]
            self.assertEqual(len(data["faces"]), 6)
            self.assertEqual(len(data["edges"]), 12)
            f = inspect_step(
                p,
                "get_face_coordinate_system",
                {"instanceId": data["id"], "faceId": data["faces"][0]["id"]},
            )
            self.assertIn("z", f["frame"])
            cq.exporters.export(
                cq.Compound.makeCompound([first, second.translate((-10, 0, 0))]), str(p)
            )
            self.assertAlmostEqual(
                inspect_step(p, "check_assembly_interference", {})["overlaps"][0][
                    "volumeMm3"
                ],
                500,
            )


if __name__ == "__main__":
    unittest.main()
