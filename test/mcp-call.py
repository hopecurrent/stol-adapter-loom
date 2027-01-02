#!/usr/bin/env python3
"""test/mcp-call — drive the stol MCP server's two tools and report what came back.

The server at `tools/stol-mcp-server.py` is loaded and connected to in process (the MCP SDK's
in-memory transport), so the tools run exactly as Hermes would run them, over the MCP protocol,
with no subprocess and no stdio.

    mcp-call --port 4288 --put '{"id":"a"}'
    mcp-call --port 4288 --put '{"id":"a"}' --read-after

It prints one JSON object of what it observed and exits 0, or writes the reason to stderr and
exits 1. The bash test asserts on the JSON.

Requires: the `mcp` Python SDK.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER_PATH = ROOT / "tools" / "stol-mcp-server.py"


def load_server():
    """Import tools/stol-mcp-server.py by path (its name has dashes, so it is not importable)."""
    spec = importlib.util.spec_from_file_location("stol_mcp_server", SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.server


def payload(result) -> dict:
    """The dict a tool returned, however the SDK wrapped it (structured content or JSON text)."""
    if getattr(result, "is_error", False):
        text = "".join(getattr(block, "text", "") or "" for block in getattr(result, "content", []) or [])
        raise RuntimeError(text.strip() or "the tool returned an error")
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        return structured.get("result", structured)
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            parsed = json.loads(text)
            return parsed.get("result", parsed)
    raise RuntimeError("the tool returned no JSON payload")


async def drive(port: int, record: dict, read_after: str) -> dict:
    from mcp.client.client import Client

    server = load_server()
    observed: dict = {"tools": []}
    # A token passed per call, rather than read from STOL_TOKEN by the tool.
    per_call = os.environ.get("MCP_CALL_TOKEN")
    async with Client(server) as client:
        listing = await client.list_tools()
        observed["tools"] = sorted(tool.name for tool in listing.tools)

        put_args: dict = {"port": port, "record": record}
        if per_call:
            put_args["token"] = per_call
        put = await client.call_tool("stol_put", put_args)
        observed["put"] = payload(put)

        record_id = observed["put"].get("id")
        if read_after == "yes":
            read_args: dict = {"port": port, "record_id": record_id}
            if per_call:
                read_args["token"] = per_call
            read = await client.call_tool("stol_read", read_args)
            observed["read"] = payload(read)
    return observed


def main() -> int:
    parser = argparse.ArgumentParser(description="call the stol MCP tools")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--put", required=True, help="the record, as JSON")
    parser.add_argument("--read-after", action="store_true", help="read the record back after the put")
    args = parser.parse_args()

    # A per-call token, when the test wants one.
    if os.environ.get("PER_CALL_TOKEN"):
        os.environ["MCP_CALL_TOKEN"] = os.environ["PER_CALL_TOKEN"]

    try:
        observed = asyncio.run(drive(args.port, json.loads(args.put), "yes" if args.read_after else "no"))
    except Exception as error:  # the tool refused, or the weave answered non-2xx
        sys.stderr.write(f"mcp-call: {type(error).__name__}: {error}\n")
        return 1
    print(json.dumps(observed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
