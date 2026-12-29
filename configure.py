"""Record only an Owned by me link's node ID."""

from urllib.parse import urlsplit, parse_qs
from pathlib import Path
import os, re


def extract(url):
    u = urlsplit(url.strip())
    q = parse_qs(u.query)
    if (u.scheme, u.netloc, u.path) != (
        "https",
        "cad.onshape.com",
        "/documents",
    ) or q.get("resourceType") != ["resourceuserowner"]:
        raise ValueError("Select Owned by me and paste its address.")
    node = q.get("nodeId", [""])[0]
    if not re.fullmatch("[a-f0-9]{24}", node):
        raise ValueError("Invalid owner node.")
    return node


if __name__ == "__main__":
    owner = extract(input("Paste the personal Owned by me URL > "))
    root = Path(os.environ["LOCALAPPDATA"]) / "OnshapeBackground"
    root.mkdir(parents=True, exist_ok=True)
    (root / "owner.txt").write_text(owner, encoding="ascii")
    print("Run Sign in.cmd to connect.")
