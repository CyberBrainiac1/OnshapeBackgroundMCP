"""Free assembly translations from a positively identified, unrotated precision triad."""

import io
import math
import numpy as np
from PIL import Image
from scope import assert_target


def find_triad(image):
    # Use the three white arrow shafts and center ring, not a hardcoded screen position.
    rgb = np.asarray(Image.open(io.BytesIO(image)).convert("RGB"), dtype=np.int16)
    white = (rgb.min(2) > 173) & (rgb.max(2) - rgb.min(2) < 60)
    ys, xs = np.where(white)
    mask = (xs > 295) & (xs < 1430) & (ys > 138) & (ys < 840)
    xs, ys = xs[mask], ys[mask] + 30
    if not len(xs):
        raise ValueError("No translation handles.")
    points = [(0, -v) for v in range(12, 58, 4)]
    points += [(v, round(v * 0.29)) for v in range(12, 56, 4)]
    points += [(v, round(-v * 0.88)) for v in range(10, 33, 3)]
    points += [
        (round(8 * math.cos(t)), round(8 * math.sin(t)))
        for t in np.arange(0, 6.28, 0.4)
    ]
    scores = np.zeros(len(xs))
    for x, y in points:
        scores += white[ys + y, xs + x]
    best = scores.max()
    winners = np.where(scores >= max(0.78 * len(points), best - 1))[0]
    if not len(winners) or np.ptp(xs[winners]) > 4 or np.ptp(ys[winners]) > 5:
        raise ValueError(
            "No unique, normally oriented precision triad. No drag attempted."
        )
    return int(np.median(xs[winners])), int(np.median(ys[winners]))


def translate(p, a):
    from worker import exact, export, ready, visible_names
    from geometry import inspect_step

    if any(a.get("rotate" + k, 0) for k in "XYZ"):
        raise ValueError("Rotation is not supported by this precision drag.")
    mm = [25.4 * a.get("translate" + k, 0) for k in "XYZ"]
    if sum(x != 0 for x in mm) != 1 or not all(abs(v) < 10000 for v in mm):
        raise ValueError("Set one translation axis per command, in inches.")
    index = next(i for i, x in enumerate(mm) if x)
    sel = ".ns-assembly-instance-row.is-on-root:not(.ns-assembly-expanded) .assemblyTreeName:visible"

    def check():
        p.locator(sel).first.wait_for(timeout=10000)
        p.get_by_text("Mate features (0)", exact=True).first.wait_for(timeout=8000)
        if (
            len(visible_names(p, sel)) != 1
            or "Instances (1)" not in p.locator("body").inner_text()
        ):
            raise ValueError(
                "This pilot requires a single free root instance and no mates."
            )
        return exact(p, sel, a["instanceId"])

    def read():
        data = inspect_step(export(p, a), "get_assembly_positions", {})
        if len(data["bodies"]) != 1:
            raise ValueError("Exactly one exported solid required.")
        return data["bodies"][0]

    check()
    before = read()
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    check().click()
    p.mouse.move(500, 280)
    p.wait_for_timeout(500)
    x, y = find_triad(p.screenshot())
    vx, vy = [(66, 19), (39, -35), (0, -69)][index]
    assert_target(p, a)
    p.mouse.move(x + vx, y + vy)
    p.wait_for_timeout(320)
    p.mouse.down()
    try:
        p.mouse.move(x + 1.6 * vx, y + 1.6 * vy, steps=16)
    finally:
        p.mouse.up()
    field = p.locator("input.os-canvas-text-edit:visible")
    field.wait_for(timeout=3300)
    # Wait for the preview distance to populate before entering the exact value.
    p.wait_for_timeout(950)
    field.click()
    field.press("Control+a")
    value = f"{mm[index]:.10g} mm"
    field.press_sequentially(value, delay=100)
    if field.input_value().strip() != value:
        raise RuntimeError(
            "Drag preview may be saved. Recheck the pose before continuing."
        )
    field.press("Enter")
    # The precision editor can stay open after Enter. Verify the saved solid instead.
    p.wait_for_timeout(1800)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    check()
    after = read()
    for key in ["minMm", "maxMm", "centroidMm"]:
        expected = [c + d for c, d in zip(before[key], mm)]
        if math.dist(after[key], expected) > 1e-4:
            raise RuntimeError(
                f"Unverified drag. Measured centroid {after['centroidMm']} mm. Check the saved pose before retrying."
            )
    return {
        "url": p.url,
        "verified": True,
        "before": before,
        "after": after,
        "deltaMm": mm,
    }
