"""Personal document access boundary shared by every command."""

import re
from urllib.parse import urlsplit
from session import START, save_session

ID = r"[0-9a-f]{24}"
NO_TEAM = re.compile(
    r"(?:\bFRC[\W_]*(?:team[\W_]*)?\d+\b|\b\d+[\W_]*(?:FRC|classroom|team)\b)", re.I
)
LINK = re.compile(
    r"^/documents/(" + ID + r")(?:/w/(" + ID + r"))?(?:/e/(" + ID + r"))?/?$"
)


def guard(value):
    if isinstance(value, dict):
        for v in value.values():
            guard(v)
    elif isinstance(value, list):
        for v in value:
            guard(v)
    elif isinstance(value, str) and NO_TEAM.search(value):
        raise ValueError("Team workspace is prohibited.")


def ids(url):
    loc = urlsplit(url)
    m = LINK.fullmatch(loc.path)
    if not m or (
        loc.netloc and (loc.scheme != "https" or loc.netloc != "cad.onshape.com")
    ):
        raise ValueError("Not a personal workspace link.")
    return dict(zip(("documentId", "workspaceId", "elementId"), m.groups()))


def assert_target(page, a):
    live = ids(page.url)
    for key in live:
        if a.get(key) and live[key] != a[key]:
            raise ValueError(f"Target mismatch for {key}. Stopped.")
    if not live["workspaceId"]:
        raise ValueError("Missing workspace identity.")
    guard(page.title())
    return live


def home(page):
    page.goto(START, wait_until="domcontentloaded")
    try:
        page.get_by_role("textbox", name="Search in Owned by me", exact=True).wait_for(
            timeout=18000
        )
        page.get_by_role("button", name="Create", exact=True).wait_for()
    except Exception:
        raise RuntimeError(
            "Personal Owned by me was not verified. Run Sign in.cmd if the session expired."
        )
    if page.url != START:
        raise ValueError("Owner filter changed. Access stopped.")
    save_session(page.context)


def personal_links(page):
    if (
        page.url != START
        or not page.get_by_role(
            "textbox", name="Search in Owned by me", exact=True
        ).is_visible()
    ):
        raise ValueError("Only personal Owned by me is allowed.")
    rows = page.locator('[role=row] a[href*="/documents/"]:visible').evaluate_all(
        "els=>els.map(e=>[e.innerText.trim(),e.href,e.closest('[role=row]')?.innerText||''])"
    )
    docs = {}
    for name, url, row in rows:
        if not name or NO_TEAM.search(name + " " + row):
            continue
        try:
            item = ids(url)
        except ValueError:
            continue
        if not item["workspaceId"]:
            continue
        docs[item["documentId"]] = dict(item, name=name, url=url)
    return docs
