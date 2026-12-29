"""Small, explicitly bounded native sketch commands."""

import io
import math
from scope import assert_target


def origin(p):
    # Find Onshape's small ring-and-dot origin in an unobstructed normal view.
    import numpy as np
    from PIL import Image

    gray = np.array(Image.open(io.BytesIO(p.screenshot())).convert("L"), dtype=float)
    center = gray[6:-6, 6:-6]

    def sample(dx, dy):
        return gray[6 + dy : gray.shape[0] - 6 + dy, 6 + dx : gray.shape[1] - 6 + dx]

    ring = (
        sum(
            sample(x, y)
            for x, y in [
                (0, 4),
                (0, -4),
                (4, 0),
                (-4, 0),
                (3, 3),
                (-3, 3),
                (3, -3),
                (-3, -3),
            ]
        )
        / 8
    )
    gap = sum(sample(x, y) for x, y in [(2, 2), (-2, 2), (2, -2), (-2, -2)]) / 4
    coords = np.argwhere((ring > 195) & (center > 205) & (gap < 145))
    pts = [
        (int(x + 6), int(y + 6)) for y, x in coords if 495 < x < 1420 and 150 < y < 780
    ]
    if not pts or any(math.dist(pt, pts[0]) > 4 for pt in pts):
        raise ValueError("Cannot positively locate a single sketch origin. Stopped.")
    return tuple(round(sum(v) / len(v)) for v in zip(*pts))


def dimension(p, expr):
    p.keyboard.press("1")
    field = p.locator("input.os-canvas-text-edit:visible")
    field.wait_for(timeout=2500)
    field.fill(expr)
    field.press("Enter")
    p.wait_for_timeout(350)


def sketch(p, a, name):
    from worker import FEATURE, visible_names, text

    kind = name.removeprefix("create_sketch_")
    if kind == "rectangle":
        x, y = a["corner1"]
        dx, dy = a["corner2"]
        if not dx or not dy:
            raise ValueError("Rectangle must have nonzero sides.")
        dims = [abs(dx), abs(dy)]
        shortcut = "g"
    elif kind == "circle":
        x, y = a.get("centerX", 0), a.get("centerY", 0)
        dx, dy = 1, 0
        dims = [a["radius"] * 2]
        shortcut = "c"
    elif kind == "line":
        x, y = a["startPoint"]
        dx, dy = a["endPoint"]
        if bool(dx) == bool(dy):
            raise ValueError("Axis-aligned line required.")
        shortcut = "l"
        dims = [abs(dx + dy)]
    else:
        raise ValueError("Unsupported sketch type.")
    if x != 0 or y != 0 or any(v <= 0 or not math.isfinite(v) for v in dims):
        raise ValueError("Use an origin-based sketch with positive dimensions.")
    if a.get("variableWidth") or a.get("variableHeight"):
        raise ValueError("Literal sizes only.")
    plane = a.get("plane", "Front")
    before = visible_names(p, FEATURE)
    if a.get("name") in before:
        raise ValueError("Duplicate feature name.")
    assert_target(p, a)
    text(p, plane).first.click()
    text(p, "Sketch").first.click()
    text(p, plane + " plane").first.wait_for()
    try:
        p.keyboard.press("n")
        p.wait_for_timeout(1250)
        x0, y0 = origin(p)
        x1 = x0 + (155 if dx > 0 else -155 if dx < 0 else 0)
        y1 = y0 - (95 if dy > 0 else -95 if dy < 0 else 0)
        p.keyboard.press(shortcut)
        p.mouse.move(x0, y0)
        p.wait_for_timeout(260)
        p.mouse.click(x0, y0)
        p.mouse.move(x1, y1, steps=10)
        p.mouse.click(x1, y1)
        p.wait_for_timeout(250)
        for v in dims:
            dimension(p, f"{v * 25.4:.9g} mm")
        p.keyboard.press("Escape")
        return finish(p, a, before)
    except Exception:
        cancel = p.locator("[role=dialog] .ns-dialog-button-cancel")
        if cancel.is_visible():
            cancel.click()
        raise


def solid_feature(p, a, name):
    from worker import PART, FEATURE, visible_names, button, text, exact
    import re

    is_thicken = name == "create_thicken"
    tool = "Thicken" if is_thicken else "Boolean"
    before = visible_names(p, FEATURE)
    parts = visible_names(p, PART)
    if a.get("name") in before:
        raise ValueError("Duplicate feature name.")
    if is_thicken:
        if a.get("variableThickness") or a.get("operationType", "NEW") != "NEW":
            raise ValueError("Use a literal thickness and New.")
        mm = a["thickness"] * 25.4
        if not 0 < mm < 100000:
            raise ValueError("Positive thickness required.")
        exact(p, FEATURE, a["sketchFeatureId"]).click()
    else:
        tools = a["toolBodyIds"]
        targets = a.get("targetBodyIds", [])
        labels = tools + targets
        if not tools or len(set(labels)) != len(labels) or len(labels) < 2:
            raise ValueError("Choose at least two distinct parts.")
        if a["booleanType"] == "SUBTRACT" and not targets:
            raise ValueError("Choose the targets to cut.")
        for label in labels:
            exact(p, PART, label)
    assert_target(p, a)
    button(p, re.compile("^Search tools")).click()
    search = p.get_by_role("textbox", name="Search tools", exact=True)
    search.fill(tool)
    text(p, tool).filter(visible=True).first.wait_for()
    search.press("Enter")
    try:
        if is_thicken:
            text(p, "Faces and surfaces to thicken").first.wait_for()
            text(p, "Faces of " + a["sketchFeatureId"]).first.wait_for()
            text(p, "New").filter(visible=True).first.click()
            mid = p.get_by_role("checkbox", name="Mid plane", exact=True)
            if mid.is_checked() != a.get("midplane", False):
                mid.click()
            fields = p.locator("input.os-param-number:visible")
            values = (
                [mm]
                if a.get("midplane")
                else ([0, mm] if a.get("oppositeDirection") else [mm, 0])
            )
            if fields.count() != len(values):
                raise ValueError("Unexpected thickness fields.")
            for i, value in enumerate(values):
                field = fields.nth(i)
                field.click()
                field.fill(f"{value:.10g} mm")
                field.press("Tab")
        else:
            op = a["booleanType"]
            if p.locator(".ns-dialog [role=tab]:visible").count():
                exact(p, ".ns-dialog [role=tab]:visible", op.title()).click()
            else:
                text(p, op.title()).filter(visible=True).first.click()
            text(p, "Tools").filter(visible=True).first.wait_for()

            def select(names):
                for label in names:
                    exact(p, PART, label).click()
                    if text(p, label).count() < 2:
                        raise ValueError("Part selection not confirmed.")

            select(tools if op == "SUBTRACT" else labels)
            if op == "SUBTRACT":
                text(p, "Targets").filter(visible=True).first.click()
                select(targets)
            keep = p.locator('label[data-display-tooltip="Keep tools"] input')
            keep.wait_for(state="attached")
            if keep.is_checked():
                text(p, "Keep tools").filter(visible=True).first.click()
            if keep.is_checked():
                raise ValueError("Keep tools is still active.")
        p.wait_for_timeout(850)
        if is_thicken and len(visible_names(p, PART)) <= len(parts):
            raise ValueError("No new part in preview.")
        if not is_thicken and len(visible_names(p, PART)) >= len(parts):
            raise ValueError("No reduction in part count in Boolean preview.")
        result = finish(p, a, before)
        return dict(result, parts=visible_names(p, PART))
    except Exception:
        cancel = p.locator("[role=dialog] .ns-dialog-button-cancel")
        if cancel.is_visible():
            cancel.click()
        raise


def finish(p, a, before):
    from worker import FEATURE, visible_names, exact, OK, ready, until

    assert_target(p, a)
    p.locator(OK).click()
    p.locator(OK).wait_for(state="hidden")
    p.wait_for_timeout(700)
    after = visible_names(p, FEATURE)
    if len(after) != len(before) + 1 or after[:-1] != before:
        raise RuntimeError("Unexpected feature tree. Inspect it before retrying.")
    actual = after[-1]
    if a.get("name") and a["name"] != actual:
        exact(p, FEATURE, actual).click(button="right")
        exact(p, ".context-menu-item-span:visible", "Rename").click()
        field = p.locator("input:focus")
        field.fill(a["name"])
        field.press("Enter")
        until(p, lambda: a["name"] in visible_names(p, FEATURE))
        actual = a["name"]
    p.wait_for_timeout(550)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    exact(p, FEATURE, actual).wait_for()
    return {
        "featureId": actual,
        "url": p.url,
        "evidence": "Feature name persisted on reload. Check geometry separately.",
    }


def extrude(p, a):
    from worker import FEATURE, visible_names, exact, text

    if a.get("oppositeDirection") or a.get("variableDepth"):
        raise ValueError("Only forward literal extrusion is supported.")
    before = visible_names(p, FEATURE)
    if a.get("name") in before:
        raise ValueError("Feature name already in use.")
    depth = a["depth"] * 25.4
    if not (0 < depth < 100000):
        raise ValueError("Expected a positive depth in inches.")
    exact(p, FEATURE, a["sketchFeatureId"]).click()
    p.keyboard.press("Shift+e")
    try:
        text(p, "Faces and sketch regions to extrude").wait_for()
        text(p, "Faces of " + a["sketchFeatureId"]).wait_for()
        text(p, a.get("operationType", "NEW").title()).click()
        field = p.locator("input.os-param-number:visible")
        field.click()
        field.fill(f"{depth:.10g} mm")
        field.press("Tab")
        p.wait_for_timeout(600)
        return finish(p, a, before)
    except Exception:
        cancel = p.locator("[role=dialog] .ns-dialog-button-cancel")
        if cancel.is_visible():
            cancel.click()
        raise
