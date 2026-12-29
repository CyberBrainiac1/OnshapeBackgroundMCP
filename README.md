# Onshape Background MCP

An experimental Windows stdio server for personal Onshape CAD. It launches an independent headless Edge process per operation and uses visible browser controls. No developer key, direct Onshape REST requests, desktop mouse control or access to a normal Edge profile. The Onshape web app itself still needs the network.

**Partial compatibility.** The 48 reference schemas are a comparison set. Only implemented handlers appear in MCP tools/list. This project is not a drop-in implementation of the complete reference server. See [coverage](TOOLS.md).

## Setup

1. Install Python 3.12, Microsoft Edge and a recent MCP client on Windows. Use only where authorized. Review [Onshape terms](https://www.onshape.com/en/legal/terms-of-use) and [API accounting](https://onshape-public.github.io/docs/auth/limits/). UI automation may be restricted. No quota exemption is guaranteed.
2. In Onshape, click **Owned by me**. Copy its personal link containing resourceType=resourceuserowner. The setup command checks the URL and saves only the node identifier outside the repository.
3. Run the following from PowerShell inside this folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe configure.py
& '.\Sign in.cmd'
.\.venv\Scripts\python.exe client.py
```

Sign in manually to the new window. It closes automatically after the personal document list loads. Repeat sign-in on expiry. The smoke test checks tool discovery and local rejection of forbidden requests. It does not edit a document.

## Connect a client

```powershell
$exe = (Resolve-Path .\.venv\Scripts\python.exe).Path
$server = (Resolve-Path .\server.py).Path
codex mcp add onshape_background -- $exe $server
claude mcp add --scope user --transport stdio onshape_background -- $exe $server
```

For Claude Desktop add the same executable as command and the single absolute server path in args in the mcpServers section. Restart clients after configuring. Clients share one lock. If busy, wait until the first operation finishes.

## How to use it

Start with search_documents. Choose one of the returned personal document and workspace pairs, then call get_elements and get_parts. Names must be exact and unique. move_part_xyz changes one solid in a Part Studio. Supply its visible name, a three-number deltaMm and the expectedFeatureCount from get_features. It checks a fresh STEP export after reloading. If verification fails, investigate the saved document before retrying. Onshape edits are live and the browser cannot enforce atomic revision locking.

The personal list is restricted to the browser's rendered document grid. Folder contents and non-main workspaces can be missing. STEP analysis reports geometry IDs local to the export. An exported centroid is not a mate origin. Screenshots capture visible geometry. Browser UI changes, settings, localization, and service availability affect reliability. English UI required.

## Local data

Session data is encrypted with Windows DPAPI for the current account in %LOCALAPPDATA%\OnshapeBackground. Protect this folder. CAD exports and screenshots in its exports subfolder are ordinary local files. Never commit login state, profile data or customer CAD. Delete account.dpapi to disconnect locally. Removing that file does not revoke a server-side login.

## Credits

Independent browser implementation. MCP interface schemas adapted from [hedless/onshape-mcp](https://github.com/hedless/onshape-mcp/tree/a9c2a5efbcebdf79d6d010184bff22658e7abfa6), whose README identifies the MIT license. See [notice](NOTICE.md). No affiliation with Onshape or PTC.
