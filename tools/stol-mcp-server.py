#!/usr/bin/env python3
"""stol-mcp-server — an MCP server that exposes a stol weave's record API as two tools.

A weave runs as its own `stol` on its own port. A *put* is one record POSTed to it; the stol
assigns the id and keeps the sender's object under `record.id`. This server wraps that pair of
HTTP calls so a Hermes session reaches a weave without `curl` over a terminal.

    POST http://127.0.0.1:PORT/records      a record -> {"id": "7"}
    GET  http://127.0.0.1:PORT/records/7     state, record, log, since

Tools:

    stol_put(port, record)          POST the record, return its id and the HTTP status
    stol_read(port, record_id)      GET the record, return its state, record and since

The token, when the weave wants one, comes from the environment variable named by the
threading's token field (default `STOL_TOKEN`), or is passed per call.

Run it with `python stol-mcp-server.py`; it speaks the MCP stdio transport, which is what
Hermes launches. See README.md for how to register it with Hermes.

Requires: the `mcp` Python SDK (`pip install mcp`).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import quote

from mcp.server.mcpserver import MCPServer

# One request's timeout, in seconds.
DEFAULT_TIMEOUT = 30

# The environment variable a weave's token is read from when the caller names none.
DEFAULT_TOKEN_ENV = "STOL_TOKEN"

server = MCPServer(
    name="stol-mcp",
    instructions=(
        "Reach a running stol weave. stol_put posts one record to a weave's port and returns "
        "the id the stol assigned; stol_read reads that record back until its state rests."
    ),
)


def _resolve_token(token: str, token_env: str) -> str:
    """The token to send: the per-call one if given, else the one in the named environment."""
    if token:
        return token
    return os.environ.get(token_env or DEFAULT_TOKEN_ENV, "")


def _request(url: str, *, method: str, body: bytes | None, token: str, timeout: int) -> tuple[int, str]:
    """One HTTP request. Returns (status, body-text). A non-2xx costs a RuntimeError."""
    request = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        request.add_header("content-type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8", "replace")
        raise RuntimeError(f"stol answered HTTP {error.code} for {method} {url}: {text}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"could not reach the weave at {url}: {error.reason}") from error


@server.tool()
def stol_put(
    port: int,
    record: dict[str, Any],
    token: str = "",
    token_env: str = DEFAULT_TOKEN_ENV,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Post one record to a weave (POST http://127.0.0.1:port/records).

    The stol assigns its own id and keeps the sender's object under `record.id`. A second put of
    the same identity to the same weave changes nothing.

    Returns the stol's id and the HTTP status.
    """
    url = f"http://127.0.0.1:{port}/records"
    body = json.dumps(record).encode("utf-8")
    status, text = _request(
        url,
        method="POST",
        body=body,
        token=_resolve_token(token, token_env),
        timeout=timeout,
    )
    answer = json.loads(text) if text.strip() else {}
    return {"id": answer.get("id"), "status": status}


@server.tool()
def stol_read(
    port: int,
    record_id: str,
    token: str = "",
    token_env: str = DEFAULT_TOKEN_ENV,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Read one record back from a weave (GET http://127.0.0.1:port/records/record_id).

    Returns the record's state, the record object, and the since timestamp. stol pushes nothing,
    so a caller polls this with a growing wait until the state is a rest.
    """
    url = f"http://127.0.0.1:{port}/records/{quote(str(record_id), safe='')}"
    _, text = _request(
        url,
        method="GET",
        body=None,
        token=_resolve_token(token, token_env),
        timeout=timeout,
    )
    answer = json.loads(text) if text.strip() else {}
    return {
        "state": answer.get("state"),
        "record": answer.get("record"),
        "since": answer.get("since"),
    }


if __name__ == "__main__":
    server.run()
