"""Second independent client, restricted to the disposable loopback test."""
import asyncio
import json
import re
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def run(url):
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/mcp", url):
        raise ValueError("Expected the local test server")
    cases = json.load(sys.stdin)
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http:
        async with streamable_http_client(url, http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listing = await session.list_tools()
                assert {t.name for t in listing.tools} == set(cases)
                for tool in listing.tools:
                    assert tool.inputSchema and tool.outputSchema
                    assert tool.annotations.readOnlyHint is True
                    assert tool.annotations.destructiveHint is False
                    assert tool.annotations.openWorldHint is False
                    args, expected = cases[tool.name]
                    result = await session.call_tool(tool.name, args)
                    assert result.isError == (expected is None)
                    assert result.structuredContent == expected
    print("Python MCP client passed discovery and five calls")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
