# Onshape Background MCP

An experimental Windows stdio server for personal Onshape CAD. Live tools launch an independent headless Edge process and use visible browser controls. Local modeling and inspection run offline. No developer key, direct Onshape REST requests, desktop mouse control or access to a normal Edge profile. The Onshape web app itself still needs the network.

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

## Modeling locally and importing STEP

Use `local_model` with an array of operations. All lengths here are millimeters, all angles are degrees. This example cuts a 6 mm hole in a rounded 40 × 20 × 4 mm plate.

```json
{
  "operations": [
    {
      "op": "box",
      "name": "Plate",
      "size": [
        40,
        20,
        4
      ]
    },
    {
      "op": "fillet",
      "name": "Plate",
      "edges": "vertical",
      "radius": 2
    },
    {
      "op": "cylinder",
      "name": "Bore",
      "radius": 3,
      "height": 10
    },
    {
      "op": "cut",
      "name": "Plate",
      "tool": "Bore"
    }
  ]
}
```

1. Read the returned `modelId`. The server saves an editable JSON recipe and a STEP file, then checks solid count and volume by reopening the STEP. Supply that ID as `baseModelId` to append steps to a new copy. To change an earlier dimension, read the recipe and resubmit the revised operations.
2. Use `local_inspect` with that `modelId` and a `report` of `recipe`, `bounds`, `positions`, `geometry` or `interference`. No browser is involved.
3. For a live upload, call `import_step` with `modelId` and a unique `name` without an extension. This creates a new personal document. Onshape receives imported geometry and the native feature history stays behind. Check `get_elements` and `get_parts` after translation. Inspect the personal list before retrying any upload that times out.

To start from existing CAD, export STEP with `export_part_studio` or `export_assembly`. Start the recipe with `{"op":"from_export","name":"Base","exportId":"<returned id>","solidIndex":0}`. Keep the source export for future replays. Imports accept only locally generated model IDs. Arbitrary file paths and Python programs are unsupported.

Boxes, spheres and cylinders start centered. Profiles for `extrude` and `revolve` begin with a 2D point, followed by points or four-number arcs giving a midpoint and endpoint. The profile closes automatically. Revolve uses the sketch's vertical axis. Fillets and chamfers support top, bottom, vertical or all edges. Boolean tools are consumed. Patterns include the original in the count. `position` sets the solid centroid. `align` centers bounding boxes along a selected side. Local alignment creates no live constraint.

## Verification and limits

The live tests used personal scratch documents. The Part Studio move was checked with STEP subtraction. The assembly translation test used a single free root part, a standard triad orientation and the X axis. The precision drag can save a preview distance before the numeric edit completes. A timeout can leave an intermediate pose. **Always inspect before retrying.** The other axes, UI variants and optional arguments have limited test coverage.

Local unit tests run with `python -m unittest -v`. The browser, account and personal CAD files are excluded from these tests.

## Local data

Session data is encrypted with Windows DPAPI for the current account in %LOCALAPPDATA%\OnshapeBackground. Protect this folder. CAD exports, screenshots and recipes in its exports and models subfolders are ordinary local files. Never commit login state, profile data or customer CAD. Delete account.dpapi to disconnect locally. Removing that file does not revoke a server-side login.

## Credits

Independent browser implementation. MCP interface schemas adapted from [hedless/onshape-mcp](https://github.com/hedless/onshape-mcp/tree/a9c2a5efbcebdf79d6d010184bff22658e7abfa6), whose README identifies the MIT license. See [notice](NOTICE.md). No affiliation with Onshape or PTC.
