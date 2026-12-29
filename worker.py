"""Browser-only CAD operations. Every job verifies personal ownership before opening CAD."""

import re
import time
from uuid import uuid4
from pathlib import Path
from session import session, ROOT, START
from scope import home, personal_links, guard, assert_target, ids
from geometry import inspect_step
from local_cad import TOOLS as LOCAL_TOOLS

SUPPORTED = {
    **LOCAL_TOOLS,
    "create_thicken": "Thicken one named closed sketch into a new native part. Literal thickness in inches.",
    "create_boolean": "Native Boolean operation on exact unique visible Part Studio names. Tool bodies are consumed.",
    "transform_instance": "Single free root instance, one translation axis in inches, no rotation. Verifies centroid and bounds by STEP after reload. An interrupted drag may already be saved.",
    "add_assembly_instance": "Insert one exact named part from a verified same-document Part Studio at the default location.",
    "delete_feature": "Delete only the final Part Studio feature by exact visible name. Use only with explicit permission.",
    "create_extrude": "Forward blind extrusion of a named sketch. Supply a literal depth in inches.",
    "create_sketch_rectangle": "Sketch an axis-aligned rectangle from [0,0] on a clear standard plane, inches. Literal dimensions only.",
    "create_sketch_circle": "Sketch an origin-centered circle on a clear standard plane, radius in inches.",
    "create_sketch_line": "Sketch a horizontal or vertical line starting at [0,0], in inches.",
    "get_variables": "Inspect the editable numeric rows of a personal Variable Studio.",
    "set_variable": "Set a literal length with units in a Variable Studio. Reads back the saved value.",
    "list_documents": "List personal Owned by me documents from the browser.",
    "search_documents": "Find personal documents by name.",
    "get_document": "Get personal document name and verified workspace link.",
    "get_document_summary": "Read main workspace name and visible tabs.",
    "find_part_studios": "Locate personal workspace Part Studios, returning their browser IDs.",
    "get_elements": "Read tabs and resolve element IDs through tab navigation.",
    "get_features": "List visible user features by displayed name.",
    "get_parts": "List visible parts by displayed name.",
    "get_assembly": "Read the assembly tree with displayed instance names.",
    "get_assembly_features": "Read visible assembly features and mates.",
    "create_document": "Create a personal document in Owned by me. No sharing or public creation.",
    "create_part_studio": "Add and name an empty Part Studio.",
    "create_assembly": "Add and name an empty Assembly.",
    "create_variable_studio": "Add and name an empty Variable Studio.",
    "capture_part_studio_screenshot": "Save a PNG of the current Part Studio viewport.",
    "capture_assembly_screenshot": "Save a PNG of the current assembly viewport.",
    "export_part_studio": "Download a Part Studio via its visible Export dialog.",
    "export_assembly": "Download an assembly through the Export dialog.",
    "get_body_details": "Inspect STEP geometry locally. Returns snapshot solid, face and edge labels.",
    "get_bounding_box": "Compute overall XYZ bounds in mm from a current STEP export.",
    "get_face_coordinate_system": "Compute a local planar frame from a STEP solid ID and face ID returned by get_body_details.",
    "check_assembly_interference": "Check common volume between exported assembly solids.",
    "get_assembly_positions": "Get solid centroids and bounds from an assembly export, not mate origins.",
    "move_part_xyz": "Translate one named Part Studio solid by explicit millimeters using Transform. Verify by STEP comparison.",
}
PART = ".os-list-item .os-part-list-name:visible"
FEATURE = ".ns-user-feature .os-list-item-name:visible"
ACTIVE = "tab-list-item.active"
TAB = "tab-list-item:not(.os-tab-bar-tab-group)"
ADD = '.os-tab-bar-controls svg:visible:has(use[href="#svg-icon-plus-button"])'
OK = "[role=dialog] .ns-dialog-button-ok"
TYPES = {
    "partstudio": "PARTSTUDIO",
    "assembly": "ASSEMBLY",
    "variablestudio": "VARIABLESTUDIO",
    "variable-studio": "VARIABLESTUDIO",
    "variable-studio-element": "VARIABLESTUDIO",
    "folder": "FOLDER",
    "featurestudio": "FEATURESTUDIO",
}


def text(p, label):
    return p.get_by_text(label, exact=True)


def button(p, label):
    return p.get_by_role("button", name=label, exact=True)


def visible_names(p, sel):
    return [
        v.strip()
        for v in p.locator(sel).all_inner_texts()
        if v.strip() and not (sel == PART and re.fullmatch(r"Parts \(\d+\)", v.strip()))
    ]


def exact(p, sel, label):
    loc = p.locator(sel).filter(
        has_text=re.compile(r"^\s*" + re.escape(label) + r"\s*$")
    )
    if loc.count() != 1:
        raise ValueError("A unique visible name is required. Refresh the tree.")
    return loc


def until(p, fn, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        ret = fn()
        if ret:
            return ret
        p.wait_for_timeout(180)
    raise RuntimeError(
        "Timed out waiting for UI verification. Check the result before retrying."
    )


def documents(p, desired=None):
    home(p)
    p.locator('[role=row] a[href*="/documents/"]:visible').first.wait_for(timeout=12000)
    p.wait_for_timeout(300)
    results = {}
    for _ in range(200):
        results.update(personal_links(p))
        if desired in results:
            break
        moved = p.locator('[role=row] a[href*="/documents/"]:visible').first.evaluate("""e=>{
          for(let n=e.parentElement;n&&n!==document.body;n=n.parentElement){
            if(n.scrollHeight>n.clientHeight+2&&/auto|scroll/.test(getComputedStyle(n).overflowY)){
              let old=n.scrollTop;n.scrollTop+=Math.floor(n.clientHeight*.8);return n.scrollTop>old
            }
          }return false
        }""")
        if not moved:
            break
        p.wait_for_timeout(150)
    results.update(personal_links(p))
    return results


def ready(p, a):
    p.locator(ACTIVE + " .os-tab-name").wait_for(timeout=22000)
    p.wait_for_url(re.compile(r"/e/[a-f0-9]{24}"), timeout=18000)
    p.wait_for_timeout(500)
    p.get_by_text(re.compile("^Loading (studio|assembly) data")).first.wait_for(
        state="hidden", timeout=20000
    )
    assert_target(p, a)
    kind = tab_info(p.locator(ACTIVE))["type"]
    if kind == "PARTSTUDIO":
        p.get_by_text(re.compile(r"^Parts \(\d+\)$")).first.wait_for(timeout=18000)
    elif kind == "ASSEMBLY":
        p.get_by_text(re.compile(r"^Instances \(\d+\)$")).first.wait_for(timeout=18000)


def tab_info(loc):
    name = loc.locator(".os-tab-name").inner_text().strip()
    icon = loc.locator("svg.element-icon use").first.get_attribute("href") or ""
    k = icon.removeprefix("#svg-icon-").lower()
    return {"name": name, "type": TYPES.get(k, k.upper())}


def elements(p, a, resolve):
    result = []
    for loc in p.locator(TAB + ":visible").all():
        row = tab_info(loc)
        guard(row)
        if a.get("elementType") and row["type"] != a["elementType"].upper():
            continue
        if a.get("namePattern", "").lower() not in row["name"].lower():
            continue
        if resolve and row["type"] in (
            "PARTSTUDIO",
            "ASSEMBLY",
            "VARIABLESTUDIO",
            "FEATURESTUDIO",
        ):
            loc.click()
            until(p, lambda: tab_info(p.locator(ACTIVE)) == row)
            ready(p, a)
            row.update(ids(p.url), url=p.url)
        result.append(row)
    return result


def new_document(p, a):
    guard(a)
    if a.get("isPublic") or a.get("description"):
        raise ValueError(
            "Only private personal creation without a description is supported."
        )
    home(p)
    button(p, "Create").click()
    p.get_by_role("button", name=re.compile("^Document")).click()
    box = (
        p.locator(".modal:visible,[role=dialog]:visible")
        .filter(has_text="New document")
        .first
    )
    box.wait_for()
    box.locator(".node-name.container-selected").get_by_text(
        "Owned by me", exact=True
    ).wait_for()
    if (
        not re.search(r"Document location\s+Owned by me(?:\s|$)", box.inner_text())
        or p.url != START
    ):
        raise ValueError("Personal document location could not be confirmed.")
    if re.search(
        "public|classroom|FRC", box.inner_text().split("Document location")[0], re.I
    ):
        raise ValueError("Unexpected sharing controls. No document created.")
    box.locator("input[type=text]:visible").fill(a["name"])
    button(box, "Create").click()
    tab = until(
        p,
        lambda: next(
            (q for q in p.context.pages if "/documents/" in q.url and "/w/" in q.url),
            None,
        ),
        35,
    )
    ready(tab, {})
    if not text(tab, a["name"]).first.is_visible():
        raise RuntimeError("Check the newly created document name.")
    return dict(ids(tab.url), name=a["name"], url=tab.url)


def create_tab(p, a, kind):
    if a["name"] in visible_names(p, "tab-list-item .os-tab-name"):
        raise ValueError("Tab already exists.")
    before = p.url
    p.locator(ADD).click()
    assert_target(p, a)
    text(p, "Create " + kind).click()
    until(p, lambda: p.url != before and "/e/" in p.url, 25)
    ready(p, a)
    active = p.locator(ACTIVE)
    if tab_info(active)["type"] != kind.replace(" ", "").upper():
        raise RuntimeError("Unexpected new tab type. Check tabs.")
    active.click(button="right")
    exact(p, ".context-menu-item-span:visible", "Rename").click()
    editor = p.locator("input:focus")
    editor.fill(a["name"])
    editor.press("Enter")
    until(p, lambda: tab_info(active)["name"] == a["name"])
    return dict(assert_target(p, a), url=p.url, **tab_info(active))


def output(suffix):
    root = ROOT / "exports"
    root.mkdir(parents=True, exist_ok=True)
    return root / (uuid4().hex + suffix)


def export(p, a, fmt="STEP"):
    target = p.locator(ACTIVE)
    if a.get("partId"):
        target = exact(p, PART, a["partId"])
    assert_target(p, a)
    target.click(button="right")
    text(p, "Export…").click()
    p.get_by_role("heading", name="Export", exact=True).wait_for()
    selects = p.get_by_role("combobox")

    def select(value):
        loc = selects.filter(has=p.get_by_role("option", name=value, exact=True))
        loc.select_option(label=value)

    select(fmt)
    select("Download")
    for label in [
        "Export models oriented Y axis up",
        "Export unique parts as individual files",
        "Compress",
    ]:
        el = p.get_by_role("checkbox", name=label, exact=True)
        if el.is_visible() and el.is_checked():
            el.uncheck()
    if fmt == "STEP":
        mm = selects.filter(has=p.get_by_role("option", name="Millimeter", exact=True))
        if mm.count():
            mm.select_option(label="Millimeter")
    assert_target(p, a)
    with p.expect_download(timeout=80000) as event:
        button(p, "Export").click()
    dl = event.value
    ext = Path(dl.suggested_filename).suffix.lower()
    if ext not in (
        ".stp",
        ".step",
        ".x_t",
        ".x_b",
        ".stl",
        ".gltf",
        ".glb",
        ".obj",
        ".zip",
    ):
        raise ValueError("Unexpected export extension.")
    file = output(ext)
    dl.save_as(file)
    if file.stat().st_size < 16:
        raise ValueError("Empty download.")
    if fmt == "STEP" and file.read_bytes()[:13] != b"ISO-10303-21;":
        raise ValueError("Not a STEP file.")
    return file


def capture(p, a):
    if a.get("outputPath"):
        raise ValueError(
            "Screenshots are saved to a unique file in the app export directory."
        )
    from PIL import Image

    key = {
        "iso": "Shift+7",
        "top": "Shift+5",
        "front": "Shift+1",
        "right": "Shift+4",
        "left": "Shift+3",
        "bottom": "Shift+6",
        "back": "Shift+2",
        "current": None,
    }
    view = a.get("view", "current").lower()
    if view not in key:
        raise ValueError("Unknown view.")
    w, h = a.get("outputWidth", 1280), a.get("outputHeight", 800)
    if not 100 <= w <= 4096 or not 100 <= h <= 4096:
        raise ValueError("Size must be 100–4096.")
    canvas = p.locator("canvas:visible")
    canvas.first.wait_for(timeout=17000)
    canvas = max(
        canvas.all(), key=lambda el: el.evaluate("e=>e.clientHeight*e.clientWidth")
    )
    p.wait_for_timeout(900)
    if key[view]:
        p.keyboard.press(key[view])
    p.keyboard.press("f")
    p.wait_for_timeout(800)
    png = output(".png")
    canvas.screenshot(path=png)
    with Image.open(png) as original:
        from PIL import ImageOps

        if max(hi - lo for lo, hi in original.convert("RGB").getextrema()) < 5:
            raise RuntimeError("Empty viewport.")
        ImageOps.pad(
            original.convert("RGB"),
            (w, h),
            color=original.convert("RGB").getpixel((0, 0)),
        ).save(png)
    return {"pngPath": str(png), "view": view, "scope": "currently visible geometry"}


def move(p, a):
    import cadquery as cq
    import math

    delta = tuple(a["deltaMm"])
    if not all(math.isfinite(x) and abs(x) <= 100000 for x in delta) or not any(delta):
        raise ValueError("A nonzero, finite vector in millimeters is required.")
    if a.get("expectedFeatureCount") != len(visible_names(p, FEATURE)):
        raise ValueError(
            "Feature count changed. Read get_features before a relative move."
        )

    def solids(path):
        return cq.importers.importStep(str(path)).solids().vals()

    exact(p, PART, a["partId"])
    whole = {k: v for k, v in a.items() if k != "partId"}
    original = export(p, whole)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    old = solids(original)
    exact(p, PART, a["partId"]).click()
    button(p, re.compile("^Search tools")).click()
    search = p.get_by_role("textbox", name="Search tools", exact=True)
    search.fill("Transform")
    text(p, "Transform").filter(visible=True).first.wait_for()
    search.press("Enter")
    try:
        text(p, "Translate by line").click()
        p.get_by_role("option", name="Translate by XYZ", exact=True).click()
        p.locator("input.os-param-number:visible").nth(2).wait_for()
        if text(p, a["partId"]).count() < 2:
            raise RuntimeError("Selected part not confirmed.")
        if p.get_by_role("checkbox", name="Copy part", exact=True).is_checked():
            raise ValueError("Copy enabled.")
        inputs = p.locator("input.os-param-number:visible")
        if inputs.count() != 3:
            raise ValueError("Expected three XYZ values.")
        for i, v in enumerate(delta):
            field = inputs.nth(i)
            field.click()
            field.fill(f"{v:.12g} mm")
            field.press("Tab")
        p.wait_for_timeout(500)
        for i, v in enumerate(delta):
            if (
                not re.fullmatch(r"-?[0-9.]+\s*mm", inputs.nth(i).input_value())
                or abs(float(inputs.nth(i).input_value().replace("mm", "")) - v) > 1e-6
            ):
                raise ValueError("UI units or value mismatch. Transform not accepted.")
        assert_target(p, a)
        p.locator(OK).click()
        p.locator(OK).wait_for(state="hidden")
    except Exception:
        cancel = p.locator("[role=dialog] .ns-dialog-button-cancel")
        if cancel.is_visible():
            cancel.click()
        raise
    p.wait_for_timeout(850)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    until(p, lambda: len(visible_names(p, FEATURE)) == a["expectedFeatureCount"] + 1)
    final = export(p, whole)
    new = solids(final)
    if len(old) != len(new):
        raise RuntimeError("Solid count changed. Inspect before retrying.")

    def same(x, y):
        return (
            math.dist(x.Center().toTuple(), y.Center().toTuple()) < 1e-5
            and abs(x.Volume() - y.Volume()) < 1e-5
            and x.cut(y).Volume() + y.cut(x).Volume() < 1e-5
        )

    moved = []
    for s in old:
        match = next((k for k, t in enumerate(new) if same(s, t)), None)
        if match is None:
            moved.append(s)
        else:
            new.pop(match)
    if len(moved) != 1 or len(new) != 1 or not same(moved[0].translate(delta), new[0]):
        raise RuntimeError(
            "Write attempted, exact single-body displacement not verified. Do not retry."
        )
    return dict(
        verified=True, deltaMm=delta, before=str(original), after=str(final), url=p.url
    )


def dispatch(name, a):
    guard(a)
    if name not in SUPPORTED:
        raise ValueError("Unavailable tool.")
    if name in ("local_model", "local_inspect"):
        from local_cad import local

        return local(name, a)
    with session() as p:
        if name == "import_step":
            from local_cad import upload

            return upload(p, a)
        if name == "create_document":
            return new_document(p, a)
        docs = documents(p, a.get("documentId"))
        if name in ("list_documents", "search_documents"):
            if a.get("filterType") not in (None, "owned", "all"):
                raise ValueError("Only personal owned documents allowed.")
            query = a.get("query", "").casefold()
            matches = [v for v in docs.values() if query in v["name"].casefold()]
            if a.get("sortBy") == "name":
                matches.sort(
                    key=lambda d: d["name"].casefold(),
                    reverse=a.get("sortOrder") == "desc",
                )
            return {
                "scope": "Owned by me, rendered rows only",
                "documents": matches[: max(0, min(500, a.get("limit", 20)))],
            }
        doc = docs.get(a.get("documentId"))
        if not doc or a.get("workspaceId", doc["workspaceId"]) != doc["workspaceId"]:
            raise ValueError(
                "Not found in personal Owned by me or not the listed main workspace. Request blocked."
            )
        if name == "get_document":
            return doc
        url = doc["url"].split("/e/")[0]
        if a.get("elementId"):
            if not re.fullmatch(r"[a-f0-9]{24}", a["elementId"]):
                raise ValueError("Bad element ID.")
            url += "/e/" + a["elementId"]
        p.goto(url, wait_until="domcontentloaded")
        ready(p, a)
        if name == "get_document_summary":
            return dict(doc, elements=elements(p, a, False))
        if name in ("get_elements", "find_part_studios"):
            if name == "find_part_studios":
                a = dict(a, elementType="PARTSTUDIO")
            return {"elements": elements(p, a, True), "scope": "Visible top-level tabs"}
        if name in ("create_part_studio", "create_assembly", "create_variable_studio"):
            return create_tab(p, a, name[7:].replace("_", " ").title())
        active = tab_info(p.locator(ACTIVE))
        kind = active["type"]
        guard(active)

        def require(*allowed):
            if kind not in allowed:
                raise ValueError(f"Wrong element type {kind}. Expected {allowed}.")

        if name == "transform_instance":
            from motion import translate

            require("ASSEMBLY")
            return translate(p, a)
        if name == "add_assembly_instance":
            require("ASSEMBLY")
            return insert(p, a)
        if name == "delete_feature":
            require("PARTSTUDIO")
            return remove_last_feature(p, a)
        if name == "create_extrude":
            from model import extrude

            require("PARTSTUDIO")
            return extrude(p, a)
        if name in ("create_thicken", "create_boolean"):
            from model import solid_feature

            require("PARTSTUDIO")
            return solid_feature(p, a, name)
        if name.startswith("create_sketch_"):
            from model import sketch

            require("PARTSTUDIO")
            return sketch(p, a, name)
        if name in ("get_variables", "set_variable"):
            require("VARIABLESTUDIO")
            return variables(p, a, name == "set_variable")
        if name in ("get_parts", "get_features", "move_part_xyz"):
            require("PARTSTUDIO")
            if name == "move_part_xyz":
                return move(p, a)
            names = visible_names(p, PART if name == "get_parts" else FEATURE)
            return {
                "url": p.url,
                "names": names,
                "count": len(names),
                "scope": "visible rows only",
            }
        if name in ("get_assembly", "get_assembly_features"):
            require("ASSEMBLY")
            rows = visible_names(p, ".os-list-item-name:visible")
            if name == "get_assembly_features":
                start = next(
                    (
                        i
                        for i, row in enumerate(rows)
                        if re.fullmatch(r"(Simulation|Mate) features \(\d+\)", row)
                    ),
                    None,
                )
                if start is None:
                    raise ValueError("Assembly feature section is not visible.")
                return {
                    "url": p.url,
                    "visibleRows": rows[start:],
                    "scope": "Rendered feature sections, including group headings.",
                }
            names = visible_names(
                p, ".ns-assembly-instance-row .assemblyTreeName:visible"
            )
            return {
                "url": p.url,
                "visibleRows": rows,
                "visibleInstances": names[1:],
                "scope": "Visible assembly tree only.",
            }
        if name.startswith(("export_", "capture_")):
            require("ASSEMBLY" if "assembly" in name else "PARTSTUDIO")
            if name.startswith("capture_"):
                return capture(p, a)
            file = export(p, a, a.get("format", "STEP"))
            return {
                "file": str(file),
                "exportId": file.stem if file.suffix in (".step", ".stp") else None,
            }
        if name in (
            "get_body_details",
            "get_bounding_box",
            "get_face_coordinate_system",
            "check_assembly_interference",
            "get_assembly_positions",
        ):
            if name in ("check_assembly_interference", "get_assembly_positions"):
                require("ASSEMBLY")
            else:
                require("ASSEMBLY", "PARTSTUDIO")
            return inspect_step(export(p, a), name, a)
        raise ValueError("No UI operation matched.")


def variables(p, a, write):
    marker = p.get_by_placeholder("Name", exact=True)
    marker.wait_for()
    rows = p.locator(".os-tr:visible").filter(has=p.locator("input.os-param-number"))

    def read():
        data = []
        for row in rows.all():
            fields = row.locator("input.os-param-text:visible")
            if fields.count() != 2:
                raise ValueError("Unexpected variable row.")
            data.append(
                {
                    "name": fields.first.input_value(),
                    "type": row.inner_text().strip(),
                    "value": row.locator("input.os-param-number").input_value(),
                    "description": fields.last.input_value(),
                }
            )
        return data

    before = read()
    if not write:
        return {"variables": before, "scope": "Numeric rows"}
    name = a["name"]
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_]*", name):
        raise ValueError("Invalid name.")

    def mm(s):
        match = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(mm|cm|m|in)", s.strip())
        if not match:
            raise ValueError("Supply a literal length with mm, cm, m or in units.")
        return float(match[1]) * {"mm": 1, "cm": 10, "m": 1000, "in": 25.4}[match[2]]

    value = mm(a["expression"])
    matches = [i for i, v in enumerate(before) if v["name"] == name]
    assert_target(p, a)
    if not matches:
        marker.fill(name)
        marker.press("Tab")
        until(p, lambda: len(read()) == len(before) + 1)
    data = read()
    matches = [
        i for i, v in enumerate(data) if v["name"] == name and "Length" in v["type"]
    ]
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one length row. Inspect table.")
    row = rows.nth(matches[0])
    field = row.locator("input.os-param-number")
    row.locator(".os-td").filter(has=p.locator("input.os-param-number")).dblclick()
    field.fill(a["expression"])
    field.press("Tab")
    if "description" in a:
        desc = row.locator("input.os-param-text").last
        row.locator(".os-td").filter(
            has=p.locator("input.os-param-text")
        ).last.dblclick()
        desc.fill(a["description"])
        desc.press("Tab")
    p.wait_for_timeout(1000)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    marker.wait_for()
    after = read()
    found = [x for x in after if x["name"] == name]
    if (
        len(found) != 1
        or abs(mm(found[0]["value"]) - value) > 1e-6
        or any(v not in after for v in before if v["name"] != name)
    ):
        raise RuntimeError("Check Variable Studio. Readback does not match.")
    return dict(verified=True, variable=found[0])


def insert(p, a):
    if a.get("isAssembly") or not a.get("partId"):
        raise ValueError("Choose one named Part Studio solid.")
    source = a["partStudioElementId"]
    if not re.fullmatch(r"[a-f0-9]{24}", source):
        raise ValueError("Expected a Part Studio tab ID.")
    dest = p.url
    p.goto(dest.split("/e/")[0] + "/e/" + source, wait_until="domcontentloaded")
    ready(p, dict(a, elementId=source))
    studio = tab_info(p.locator(ACTIVE))
    if studio["type"] != "PARTSTUDIO":
        raise ValueError("Part Studio required.")
    guard(studio)
    exact(p, PART, a["partId"])
    p.goto(dest, wait_until="domcontentloaded")
    ready(p, a)

    def count():
        label = p.get_by_text(re.compile(r"^Instances \(\d+\)$")).first.inner_text()
        return int(re.search(r"\d+", label)[0])

    before = count()
    text(p, "Insert").first.click()
    text(p, "Insert parts and assemblies").first.wait_for()
    group = p.locator(".select-item-parent-group:visible").filter(
        has=p.locator(".os-select-item-insertable-name").filter(
            has_text=re.compile("^" + re.escape(studio["name"]) + "$")
        )
    )
    group.wait_for()
    item = group.locator(".child-item .select-item-dialog-item-name").filter(
        has_text=re.compile(r"^\s*" + re.escape(a["partId"]) + r"\s*$")
    )
    item.wait_for()
    assert_target(p, a)
    item.click()
    p.wait_for_timeout(650)
    p.locator(OK).click()
    p.locator(OK).wait_for(state="hidden")
    until(p, lambda: count() == before + 1)
    p.wait_for_timeout(650)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    until(p, lambda: count() == before + 1)
    return {
        "verifiedCount": before + 1,
        "source": source,
        "part": a["partId"],
        "rows": visible_names(p, ".os-list-item-name:visible"),
    }


def remove_last_feature(p, a):
    before = visible_names(p, FEATURE)
    if not before or before[-1] != a["featureId"]:
        raise ValueError("Only a unique final Part Studio feature can be deleted.")
    target = exact(p, FEATURE, a["featureId"])
    target.click(button="right")
    assert_target(p, a)
    exact(p, ".context-menu-item-span:visible", "Delete").click()
    until(p, lambda: visible_names(p, FEATURE) == before[:-1])
    p.wait_for_timeout(900)
    p.reload(wait_until="domcontentloaded")
    ready(p, a)
    if visible_names(p, FEATURE) != before[:-1]:
        raise RuntimeError("Deletion readback failed. Inspect feature tree.")
    return {"deleted": a["featureId"], "features": before[:-1]}
