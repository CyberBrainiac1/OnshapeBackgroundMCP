"""stdio endpoint. No network listener, REST client, credential parameters or arbitrary scripts."""
import asyncio
import base64
import json
import sys
import subprocess
from pathlib import Path
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from playwright.sync_api import Error as BrowserError
from scope import guard
from worker import SUPPORTED

HERE=Path(__file__).resolve().parent
SCHEMAS=json.loads((HERE/"schemas.json").read_text(encoding="utf8"))
SCHEMAS['move_part_xyz']={"type":"object","properties":{
    **SCHEMAS['get_parts']['properties'],
    "partId":{"type":"string","minLength":1,"description":"Unique exact name from get_parts."},
    "deltaMm":{"type":"array","minItems":3,"maxItems":3,"items":{"type":"number"}},
    "expectedFeatureCount":{"type":"integer","minimum":0,"description":"Count from get_features immediately before this change."}},
    "required":["documentId","workspaceId","elementId","partId","deltaMm","expectedFeatureCount"]}
SCHEMAS['create_document']['properties']['isPublic']['default']=False
NOTICE=("Do not use team or classroom workspaces. Personal Owned by me documents only. "
        "Browser-only tools. Never fall back to REST, Onshape Labs or a user's active browser. "
        "Use visible exact names as part and feature identifiers. Inspect before retrying an uncertain write.")
app=Server("onshape-background",version="0.1.0",instructions=NOTICE)
@app.list_tools()
async def tools():
    return [types.Tool(name=k,description=desc,inputSchema={**SCHEMAS[k],"additionalProperties":False})
            for k,desc in SUPPORTED.items()]

def run(name,args):
    guard(args)
    if name not in SUPPORTED: raise ValueError("Unsupported operation. No browser opened.")
    # Isolate Playwright and the native geometry kernel from MCP's stdin reader.
    proc=subprocess.run([sys.executable,str(HERE/'job.py')],input=json.dumps([name,args]),
        text=True,encoding='utf8',capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
        timeout=300,cwd=HERE)
    if not proc.stdout.strip():raise RuntimeError("Worker stopped. Verify any pending change.")
    result=json.loads(proc.stdout.strip().splitlines()[-1])
    if 'failure' in result:raise ValueError(result['failure'])
    return result['data']

def reply(result,error=False):
    parts=[]
    if isinstance(result,dict) and result.get("pngPath"):
        data=Path(result['pngPath']).read_bytes()
        parts.append(types.ImageContent(type="image",mimeType="image/png",data=base64.b64encode(data).decode("ascii")))
    parts.insert(0,types.TextContent(type="text",text=json.dumps(result,ensure_ascii=False,allow_nan=False)))
    return types.CallToolResult(content=parts,isError=error)

@app.call_tool()
async def call(name,arguments):
    try:
        output=await asyncio.to_thread(run,name,arguments)
        return reply(output)
    except BrowserError:
        msg="Browser action failed or timed out. Confirm sign-in and check the live result before retrying any write."
    except (ValueError,RuntimeError) as e:
        msg=str(e)[:550]
    except Exception as e:
        msg=type(e).__name__+" during execution. Check the document before retrying."
    return reply({"error":msg,"verified":False},True)

async def main():
    async with stdio_server() as (reader,writer):
        await app.run(reader,writer,app.create_initialization_options())
if __name__=="__main__":
    asyncio.run(main())
