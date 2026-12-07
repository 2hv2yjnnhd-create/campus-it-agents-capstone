"""Tool access for the agents.

TOOL_MODE=mcp   -> the agents talk to the campus-it MCP server over stdio (standard MCP protocol)
TOOL_MODE=local -> same functions called in-process (fast tests, no subprocess)

Either way the agents only see `call_tool(name, **args) -> dict`.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from functools import lru_cache

from app import config
from mcp_server import backend


class LocalToolClient:
    def list_tools(self) -> list[str]:
        return list(backend.TOOLS)

    def call(self, name: str, **args) -> dict:
        return backend.TOOLS[name](**args)


class MCPToolClient:
    """Keeps one MCP stdio session open on a background event loop and exposes a sync `call`."""

    def __init__(self):
        from mcp import ClientSession, StdioServerParameters
        self._params = StdioServerParameters(
            command=sys.executable, args=["-m", "mcp_server.campus_it_server"], cwd=str(config.ROOT)
        )
        self._ClientSession = ClientSession
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._session = None
        self._tools: list[str] = []
        threading.Thread(target=self._run, daemon=True).start()
        if not self._ready.wait(timeout=30):
            raise RuntimeError("MCP server did not start")

    def _run(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._main())

    async def _main(self):
        from mcp.client.stdio import stdio_client
        async with stdio_client(self._params) as (read, write):
            async with self._ClientSession(read, write) as session:
                await session.initialize()
                self._tools = [t.name for t in (await session.list_tools()).tools]
                self._session = session
                self._ready.set()
                await asyncio.Event().wait()  # keep the session open

    def list_tools(self) -> list[str]:
        return self._tools

    def call(self, name: str, **args) -> dict:
        fut = asyncio.run_coroutine_threadsafe(self._session.call_tool(name, args), self._loop)
        result = fut.result(timeout=30)
        if result.isError:
            return {"error": " ".join(getattr(c, "text", "") for c in result.content)}
        if result.structuredContent:
            data = result.structuredContent
            return data.get("result", data) if isinstance(data, dict) else {"result": data}
        text = " ".join(getattr(c, "text", "") for c in result.content)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"result": text}


@lru_cache(maxsize=1)
def get_tool_client():
    return MCPToolClient() if config.TOOL_MODE == "mcp" else LocalToolClient()


def call_tool(agent: str, name: str, **args):
    """Call a tool and return (result_dict, ToolCall record for the trace)."""
    from app.state import ToolCall
    start = time.perf_counter()
    try:
        result = get_tool_client().call(name, **args)
    except Exception as e:  # tool/transport failure must not crash the graph
        result = {"error": f"{type(e).__name__}: {e}"}
    ms = (time.perf_counter() - start) * 1000
    return result, ToolCall(agent=agent, tool=name, args=args, ok="error" not in result, result=result, ms=round(ms, 1))
