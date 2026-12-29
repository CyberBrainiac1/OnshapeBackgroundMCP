"""One isolated browser context per task. Only --login may create a visible window."""

import json
import os
from contextlib import contextmanager
from pathlib import Path
import portalocker
import win32crypt
from playwright.sync_api import sync_playwright

BASE = "https://cad.onshape.com"
ROOT = Path(os.environ["LOCALAPPDATA"]) / "OnshapeBackground"
AUTH = ROOT / "account.dpapi"
# Avoid the default documents page because it can open a team scope.
OWNER = ROOT / "owner.txt"


def owner_link():
    import re

    owner = os.environ.get("ONSHAPE_PERSONAL_OWNER", "") or (
        OWNER.read_text().strip() if OWNER.exists() else ""
    )
    if not re.fullmatch("[0-9a-f]{24}", owner):
        raise RuntimeError(
            "Configure the personal Owned by me node ID in owner.txt first."
        )
    return BASE + "/documents?nodeId=" + owner + "&resourceType=resourceuserowner"


START = owner_link()


def save_session(ctx):
    """Save only this app's Onshape session. Never persist third-party SSO data."""
    state = ctx.storage_state()
    saved = {
        "cookies": [
            c
            for c in state["cookies"]
            if c["domain"].lstrip(".") in ("cad.onshape.com", "onshape.com")
        ],
        "origins": [v for v in state["origins"] if v["origin"] == BASE],
    }
    if not saved["cookies"]:
        raise RuntimeError("No session available. Sign in again.")
    ciphertext = win32crypt.CryptProtectData(
        json.dumps(saved).encode(), "OnshapeBackground", None, None, None, 1
    )
    tmp = AUTH.with_suffix(".tmp")
    tmp.write_bytes(ciphertext)
    tmp.replace(AUTH)


@contextmanager
def session(login=False):
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = portalocker.Lock(str(ROOT / "session.lock"), timeout=50)
    try:
        lock.acquire()
    except portalocker.exceptions.LockException:
        raise RuntimeError(
            "The isolated browser is busy. Finish sign-in or wait for the other command."
        )
    try:
        if not login and not AUTH.exists():
            raise RuntimeError(
                "Sign-in required. Run Sign in.cmd to connect your personal Onshape account."
            )
        state = (
            None
            if login
            else json.loads(
                win32crypt.CryptUnprotectData(AUTH.read_bytes(), None, None, None, 1)[1]
            )
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="msedge",
                headless=not login,
                timeout=30000,
                args=[
                    "--no-first-run",
                    "--disable-sync",
                    "--disable-background-networking",
                ],
            )
            try:
                ctx = browser.new_context(
                    storage_state=state,
                    viewport={"width": 1600, "height": 940},
                    accept_downloads=True,
                )
                page = ctx.new_page()
                page.set_default_timeout(6000)
                page.set_default_navigation_timeout(30000)
                yield page
            finally:
                browser.close()
    finally:
        lock.release()


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["--login"]:
        raise SystemExit("Run Sign in.cmd to sign in.")
    with session(login=True) as page:
        page.goto(START, wait_until="domcontentloaded")
        print(
            "Waiting for your sign-in. The separate browser will close automatically.",
            flush=True,
        )
        page.get_by_role("button", name="Create", exact=True).wait_for(timeout=900000)
        if not page.url.startswith(BASE + "/documents"):
            raise RuntimeError("Not signed into Onshape.")
        if not page.get_by_role(
            "textbox", name="Search in Owned by me", exact=True
        ).count():
            page.goto(START, wait_until="domcontentloaded")
        page.get_by_role("textbox", name="Search in Owned by me", exact=True).wait_for(
            timeout=25000
        )
        save_session(page.context)
        print("Personal account ready.", flush=True)
