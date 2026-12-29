"""Use an installed MCP server from a terminal, or run the smoke test."""

import sys
import asyncio
import json
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    path = Path(__file__).with_name("server.py").resolve()
    async with stdio_client(
        StdioServerParameters(command=sys.executable, args=[str(path)])
    ) as (reader, writer):
        async with ClientSession(reader, writer) as c:
            await c.initialize()
            tools = (await c.list_tools()).tools
            print("Registered", len(tools), [t.name for t in tools])
            jobs = (
                json.load(sys.stdin)
                if "--jobs" in sys.argv
                else [["search_documents", {"query": "FRC Team 1234"}]]
            )
            for name, args in jobs:
                result = await c.call_tool(name, args)
                print(
                    name,
                    "ERROR" if result.isError else "OK",
                    result.content[0].text,
                    flush=True,
                )
            if "--jobs" not in sys.argv:
                assert result.isError and "prohibited" in result.content[0].text


if __name__ == "__main__":
    asyncio.run(main())
