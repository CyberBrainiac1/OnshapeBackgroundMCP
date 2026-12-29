"""Inspect geometry from a normal UI STEP download. All identifiers are local."""

from itertools import combinations
from hashlib import sha256


def xyz(vec):
    return [round(x, 9) for x in vec.toTuple()]


def bounds(s):
    b = s.BoundingBox()
    return {
        "minMm": [round(x, 7) for x in (b.xmin, b.ymin, b.zmin)],
        "maxMm": [round(x, 7) for x in (b.xmax, b.ymax, b.zmax)],
    }


def inspect_step(path, tool, args):
    import cadquery as cq

    parts = cq.importers.importStep(str(path)).solids().vals()
    if not parts:
        raise ValueError("STEP contains no solids.")
    result = {
        "file": str(path),
        "source": "STEP, solid coordinates in millimeters. IDs are local to this geometry.",
    }
    if tool == "get_bounding_box":
        return dict(result, **bounds(cq.Compound.makeCompound(parts)))
    if tool == "check_assembly_interference":
        clashes = []
        if len(parts) > 150:
            raise ValueError(
                "More than 150 solids. Narrow the assembly before checking."
            )
        for (i, s), (j, t) in combinations(enumerate(parts), 2):
            a, b = bounds(s), bounds(t)
            if any(
                a["minMm"][k] >= b["maxMm"][k] or b["minMm"][k] >= a["maxMm"][k]
                for k in range(3)
            ):
                continue
            v = s.intersect(t).Volume()
            if v > 1e-6:
                clashes.append({"solidIndices": [i, j], "volumeMm3": v})
        return dict(result, solidCount=len(parts), overlaps=clashes, toleranceMm3=1e-6)
    bodies = []
    for i, s in enumerate(parts):
        b = bounds(s)
        key = sha256(
            str((i, b, round(s.Volume(), 6), xyz(s.Center()))).encode()
        ).hexdigest()[:12]
        sid = f"solid-{i}-{key}"
        row = {"id": sid, "volumeMm3": s.Volume(), "centroidMm": xyz(s.Center()), **b}
        bodies.append(row)
        if tool == "get_assembly_positions":
            continue
        row["edges"] = [
            {
                "id": f"{sid}:e{j}",
                "type": e.geomType(),
                "centerMm": xyz(e.Center()),
                "lengthMm": e.Length(),
            }
            for j, e in enumerate(s.Edges())
        ]
        row["faces"] = []
        for j, f in enumerate(s.Faces()):
            fid = f"{sid}:f{j}"
            info = {
                "id": fid,
                "type": f.geomType(),
                "areaMm2": f.Area(),
                "centerMm": xyz(f.Center()),
            }
            if f.geomType() == "PLANE":
                z = f.normalAt().normalized()
                ref = cq.Vector(1, 0, 0) if abs(z.x) < 0.9 else cq.Vector(0, 1, 0)
                y = z.cross(ref).normalized()
                info.update(x=xyz(y.cross(z)), y=xyz(y), z=xyz(z))
            row["faces"].append(info)
            if (
                tool == "get_face_coordinate_system"
                and fid == args["faceId"]
                and sid == args["instanceId"]
            ):
                if "z" not in info:
                    raise ValueError("Only planar faces have a unique planar normal.")
                return dict(
                    result,
                    frame=info,
                    convention="Area centroid and constructed tangent basis, not a native connector.",
                )
    if tool == "get_face_coordinate_system":
        raise ValueError("Stale or unknown solid or face. Refresh get_body_details.")
    return dict(result, bodies=bodies)
