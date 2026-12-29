"""Declarative local CAD recipes. No execution of agent-provided source code or file paths."""

import hashlib
import json
import math
import re
from pathlib import Path
from uuid import uuid4
from session import ROOT
from scope import guard

MODELS = ROOT / "models"
TOOLS = {
    "local_model": "Build mm/degree CadQuery solids from an editable operations array. Returns a new local ID, recipe and STEP. Does not change Onshape.",
    "local_inspect": "Return recipe, geometry, bounds or interference for a saved local model. No browser.",
    "import_step": "Upload a local_model result into a NEW personal document via the browser. The solids are imported, not editable native feature history. Use a unique document name.",
}
OPS = [
    "from_export",
    "box",
    "cylinder",
    "sphere",
    "extrude",
    "revolve",
    "fillet",
    "chamfer",
    "union",
    "cut",
    "intersect",
    "translate",
    "position",
    "rotate",
    "align",
    "linear_pattern",
    "circular_pattern",
    "remove",
]
ID = {"type": "string", "pattern": "^[a-f0-9]{32}$"}
VEC = {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}}
SCHEMAS = {
    "local_model": {
        "type": "object",
        "properties": {
            "baseModelId": dict(
                ID,
                description="Optional previous recipe to replay before appending operations.",
            ),
            "operations": {
                "type": "array",
                "minItems": 1,
                "maxItems": 100,
                "items": {
                    "type": "object",
                    "properties": {
                        "op": {"type": "string", "enum": OPS},
                        "name": {
                            "type": "string",
                            "description": "New or existing body label.",
                        },
                        "exportId": dict(
                            ID,
                            description="For from_export, use a STEP exportId from export_part_studio or export_assembly.",
                        ),
                        "sourceSha256": {
                            "type": "string",
                            "pattern": "^[a-f0-9]{64}$",
                            "description": "Optional saved source checksum when replaying from_export.",
                        },
                        "solidIndex": {
                            "type": "integer",
                            "minimum": 0,
                            "description": "Zero-based solid index in a multi-solid export.",
                        },
                        "size": dict(VEC, description="XYZ box size in mm"),
                        "center": VEC,
                        "radius": {"type": "number"},
                        "height": {"type": "number"},
                        "plane": {"enum": ["XY", "XZ", "YZ"]},
                        "profile": {
                            "type": "array",
                            "description": "2D [x,y] vertices. Use [midX,midY,endX,endY] for a three-point arc after the first point.",
                        },
                        "angle": {
                            "type": "number",
                            "description": "Degrees. For circular patterns this is the step, not total sweep.",
                        },
                        "axis": VEC,
                        "pivot": VEC,
                        "vector": dict(
                            VEC,
                            description="Translation or linear pattern increment in mm.",
                        ),
                        "edges": {
                            "type": "string",
                            "description": "all, top, bottom, vertical, or e0,e1,... in recipe order. STEP edge order may differ.",
                        },
                        "distance": {"type": "number"},
                        "tool": {"type": "string"},
                        "target": {"type": "string"},
                        "face": {
                            "enum": ["top", "bottom", "left", "right", "front", "back"]
                        },
                        "gap": {"type": "number"},
                        "count": {"type": "integer", "minimum": 2, "maximum": 100},
                    },
                    "required": ["op", "name"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["operations"],
    },
    "local_inspect": {
        "type": "object",
        "properties": {
            "modelId": ID,
            "report": {
                "enum": ["recipe", "geometry", "bounds", "interference", "positions"]
            },
        },
        "required": ["modelId"],
    },
    "import_step": {
        "type": "object",
        "properties": {
            "modelId": ID,
            "name": {"type": "string", "pattern": "^[a-zA-Z0-9][a-zA-Z0-9 _-]{0,65}$"},
        },
        "required": ["modelId", "name"],
    },
}


def files(mid):
    if not re.fullmatch("[a-f0-9]{32}", mid):
        raise ValueError("Invalid model identifier.")
    root = MODELS / mid
    if not root.is_dir():
        raise ValueError("Unknown model ID.")
    metadata = json.loads((root / "recipe.json").read_text(encoding="utf8"))
    path = root / "model.step"
    if metadata["stepSha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError("Local STEP changed. Rebuild before using it.")
    return path, metadata


def local(name, a):
    guard(a)
    if name == "local_inspect":
        from geometry import inspect_step

        path, recipe = files(a["modelId"])
        r = a.get("report", "recipe")
        if r == "recipe":
            return recipe
        return inspect_step(
            path,
            {
                "geometry": "get_body_details",
                "bounds": "get_bounding_box",
                "interference": "check_assembly_interference",
                "positions": "get_assembly_positions",
            }[r],
            {},
        )
    import cadquery as cq
    from geometry import bounds, xyz

    recipe = []
    if a.get("baseModelId"):
        recipe = files(a["baseModelId"])[1]["operations"]
    recipe += a["operations"]
    if len(recipe) > 100:
        raise ValueError("Maximum 100 operations per model.")
    bodies = {}
    zero = (0, 0, 0)
    for index, d in enumerate(recipe):
        k = d["name"]
        if not re.fullmatch(r"[A-Za-z0-9 _.-]{1,80}", k):
            raise ValueError("Use a simple body label.")
        op = d["op"]
        try:
            if op == "from_export":
                if k in bodies:
                    raise ValueError("Body already exists.")
                if not re.fullmatch("[0-9a-f]{32}", d["exportId"]):
                    raise ValueError("Invalid export ID.")
                src = next(
                    (
                        ROOT / "exports" / (d["exportId"] + ext)
                        for ext in (".step", ".stp")
                        if (ROOT / "exports" / (d["exportId"] + ext)).is_file()
                    ),
                    None,
                )
                if src is None:
                    raise ValueError("Missing STEP export.")
                digest = hashlib.sha256(src.read_bytes()).hexdigest()
                if d.setdefault("sourceSha256", digest) != digest:
                    raise ValueError("Source STEP changed.")
                candidates = cq.importers.importStep(str(src)).solids().vals()
                if len(candidates) != 1 and "solidIndex" not in d:
                    raise ValueError(
                        f"Select solidIndex among {len(candidates)} solids."
                    )
                shape = candidates[d.get("solidIndex", 0)]
            elif op in ("box", "sphere", "cylinder", "extrude", "revolve"):
                if k in bodies:
                    raise ValueError("Body already exists.")
                wp = cq.Workplane(d.get("plane", "XY"))
                if op == "box":
                    if min(d["size"]) <= 0:
                        raise ValueError("Positive box dimensions required.")
                    obj = cq.Workplane("XY").box(*d["size"])
                elif op == "sphere":
                    obj = wp.sphere(d["radius"])
                elif op == "cylinder":
                    obj = wp.cylinder(d["height"], d["radius"])
                else:
                    vertices = d["profile"]
                    if not 2 <= len(vertices) <= 500 or len(vertices[0]) != 2:
                        raise ValueError("Invalid profile.")
                    wp = wp.moveTo(*vertices[0])
                    for point in vertices[1:]:
                        if len(point) == 2:
                            wp = wp.lineTo(*point)
                        elif len(point) == 4:
                            wp = wp.threePointArc(point[:2], point[2:])
                        else:
                            raise ValueError(
                                "Expected 2D point or arc midpoint and end."
                            )
                    wp = wp.close()
                    obj = (
                        wp.extrude(d["height"])
                        if op == "extrude"
                        else wp.revolve(d.get("angle", 360), (0, 0), (0, 1))
                    )
                shape = obj.val().translate(d.get("center", zero))
            else:
                if k not in bodies:
                    raise ValueError("Unknown source body.")
                shape = bodies[k]
                if op == "remove":
                    del bodies[k]
                    continue
                if op in ("union", "cut", "intersect"):
                    if d["tool"] == k:
                        raise ValueError("Use a different tool body.")
                    tool = bodies.pop(d["tool"])
                    shape = getattr(
                        shape,
                        {"union": "fuse", "cut": "cut", "intersect": "intersect"}[op],
                    )(tool).clean()
                elif op in ("fillet", "chamfer"):
                    edges = d.get("edges", "all")
                    query = cq.Workplane("XY").newObject([shape])
                    if edges in ("top", "bottom", "vertical", "all"):
                        chosen = query.edges(
                            {
                                "top": ">Z",
                                "bottom": "<Z",
                                "vertical": "|Z",
                                "all": None,
                            }[edges]
                        )
                    else:
                        keys = edges.split(",")
                        if not all(re.fullmatch(r"e\d+", s) for s in keys):
                            raise ValueError("Bad edge selection.")
                        chosen = query.newObject(
                            [shape.Edges()[int(s[1:])] for s in keys]
                        )
                    shape = getattr(chosen, op)(
                        d["radius"] if op == "fillet" else d["distance"]
                    ).val()
                elif op == "translate":
                    shape = shape.translate(d["vector"])
                elif op == "position":
                    shape = shape.translate(cq.Vector(*d["center"]) - shape.Center())
                elif op == "align":
                    target = bodies[d["target"]]
                    axis, sign = {
                        "top": (2, 1),
                        "bottom": (2, -1),
                        "left": (0, -1),
                        "right": (0, 1),
                        "front": (1, -1),
                        "back": (1, 1),
                    }[d["face"]]
                    source_box, target_box = bounds(shape), bounds(target)
                    off = [
                        (
                            target_box["minMm"][i]
                            + target_box["maxMm"][i]
                            - source_box["minMm"][i]
                            - source_box["maxMm"][i]
                        )
                        / 2
                        for i in range(3)
                    ]
                    lo, hi = ("minMm", "maxMm") if sign > 0 else ("maxMm", "minMm")
                    off[axis] = (
                        target_box[hi][axis]
                        - source_box[lo][axis]
                        + sign * d.get("gap", 0)
                    )
                    shape = shape.translate(off)
                elif op in ("rotate", "linear_pattern", "circular_pattern"):
                    start = cq.Vector(*d.get("pivot", zero))
                    end = start + cq.Vector(*d.get("axis", [0, 0, 1]))
                    if op == "rotate":
                        shape = shape.rotate(start, end, d["angle"])
                    else:
                        for j in range(1, d["count"]):
                            label = f"{k}.{j + 1}"
                            if label in bodies:
                                raise ValueError("Pattern name conflict.")
                            bodies[label] = (
                                shape.translate([j * v for v in d["vector"]])
                                if op == "linear_pattern"
                                else shape.rotate(start, end, j * d["angle"])
                            )
                else:
                    raise ValueError("Unsupported operation.")
            if not shape.isValid() or not shape.Solids() or shape.Volume() <= 1e-9:
                raise ValueError("Empty or invalid result.")
            bodies[k] = shape
            if len(bodies) > 150:
                raise ValueError("Maximum 150 bodies.")
        except Exception as e:
            raise ValueError(
                f"Operation {index + 1} ({op} on {k}) failed: {str(e)[:180]}"
            ) from e
    if not bodies:
        raise ValueError("No solids left.")
    mid = uuid4().hex
    root = MODELS / mid
    root.mkdir(parents=True)
    path = root / "model.step"
    merged = cq.Compound.makeCompound(list(bodies.values()))
    cq.exporters.export(merged, str(path))
    solids = cq.importers.importStep(str(path)).solids().vals()
    if len(solids) != len(merged.Solids()) or not math.isclose(
        sum(s.Volume() for s in solids), merged.Volume(), rel_tol=1e-6
    ):
        raise RuntimeError("STEP readback failed.")
    metadata = {
        "modelId": mid,
        "operations": recipe,
        "stepSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "bodies": {
            label: {"centerMm": xyz(s.Center()), "volumeMm3": s.Volume(), **bounds(s)}
            for label, s in bodies.items()
        },
    }
    (root / "recipe.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    return {
        "modelId": mid,
        "step": str(path),
        "recipe": str(root / "recipe.json"),
        "bodies": metadata["bodies"],
        "verifiedSolids": len(solids),
    }


def upload(p, a):
    from worker import home, button, personal_links, until, text, documents, START
    import shutil
    import tempfile

    path, meta = files(a["modelId"])
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9 _-]{0,65}", a["name"]):
        raise ValueError("Invalid document name.")
    expected = a["name"] + ".step"
    before = documents(p)
    names = {expected.casefold(), a["name"].casefold()}
    if any(d["name"].casefold() in names for d in before.values()):
        raise ValueError("Use a unique new document name.")
    home(p)
    with tempfile.TemporaryDirectory() as d:
        copy = Path(d) / expected
        shutil.copyfile(path, copy)
        button(p, "Create").click()
        with p.expect_file_chooser() as chooser:
            p.get_by_role("button", name=re.compile("^Import files")).click()
        chooser.value.set_files(str(copy))
        text(p, "Combine to a single Part Studio").click()
        if p.url != START:
            raise ValueError("Personal view changed.")
        for label in [
            "Orient imported models with Y Axis Up",
            "Create a composite part",
        ]:
            opt = p.get_by_role("checkbox", name=re.compile("^" + label))
            if opt.is_visible() and opt.is_checked():
                opt.uncheck()
        button(p, "Import").click()
        p.wait_for_timeout(5000)
        # Import may redirect its own page. Verify membership independently.
        listing = p.context.new_page()
        listing.set_default_timeout(8000)
        home(listing)

        def identify():
            matches = [
                v
                for k, v in personal_links(listing).items()
                if v["name"].casefold() in names and k not in before
            ]
            if len(matches) > 1:
                raise RuntimeError("More than one new document. Inspect manually.")
            return matches[0] if matches else None

        result = until(listing, identify, 35)
        return dict(
            result,
            modelId=a["modelId"],
            status="New personal document listed. Check get_parts after translation.",
        )
