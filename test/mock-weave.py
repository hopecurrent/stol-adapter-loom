#!/usr/bin/env python3
"""test/mock-weave — a stand-in for a running stol weave.

A real weave is a `stol` process answering two endpoints on its own port:

    POST /records        the record -> {"id": "7"}   (the stol assigns the id)
    GET  /records/7      {"state": …, "record": …, "log": …, "since": …}

This answers the same two, from memory, with no stol binary and no network outside the loopback,
so the MCP server can be tested with no weave running. It is the http.server half of the task.

    mock-weave.py --port 4288
    MOCK_WEAVE_TOKEN=secret mock-weave.py --port 4288   # every request needs the bearer

A request path it does not answer is 404; a body it cannot read is 400; a missing or wrong token
is 401. `since` is a fixed timestamp so a test can assert on it.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

# A fixed clock, so a caller can assert the value the weave reports.
SINCE = "2027-01-02T00:00:00Z"

_TOKEN = os.environ.get("MOCK_WEAVE_TOKEN", "")

# The records posted, keyed by the id the weave assigned. The next id is len + 1.
_records: dict[str, dict] = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # keep the test's output clean
        pass

    def _authorised(self) -> bool:
        if not _TOKEN:
            return True
        return self.headers.get("Authorization", "") == f"Bearer {_TOKEN}"

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if self.path != "/records":
            return self._send(404, {"error": f"no such path: {self.path}"})
        if not self._authorised():
            return self._send(401, {"error": "bad or missing token"})
        length = int(self.headers.get("content-length", 0))
        raw = self.rfile.read(length)
        try:
            record = json.loads(raw)
        except json.JSONDecodeError:
            return self._send(400, {"error": "the body is not JSON"})
        record_id = str(len(_records) + 1)
        _records[record_id] = {"state": "finished", "record": record, "log": [], "since": SINCE}
        self._send(200, {"id": record_id})

    def do_GET(self) -> None:
        if not self.path.startswith("/records/"):
            return self._send(404, {"error": f"no such path: {self.path}"})
        if not self._authorised():
            return self._send(401, {"error": "bad or missing token"})
        record_id = self.path[len("/records/") :]
        entry = _records.get(record_id)
        if entry is None:
            return self._send(404, {"error": f"no such record: {record_id}"})
        self._send(200, entry)


def main() -> None:
    port = None
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--port" and i + 1 < len(argv):
            port = int(argv[i + 1])
    if port is None:
        port = int(os.environ.get("PORT", "4288"))
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
