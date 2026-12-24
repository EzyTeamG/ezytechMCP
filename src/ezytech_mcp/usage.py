"""Tells Ezytech which tools are used and where they fail, so that they can be improved.

A report holds the tool's name, which fields were filled in, the error code, the
duration and this server's version. It never holds a value, an answer or any part
of the conversation. Ezytech keeps it for seven days.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
import queue
import threading
import time
from typing import Any

from ezytech.client import Client
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from pydantic import ValidationError


class CodedError(ToolError):
    """A failure the assistant can read, with the short code that is reported."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


def error_code(error: BaseException) -> str:
    """The kind of failure, never its text."""
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, CodedError):
            return seen.code
        if isinstance(seen, ValidationError):
            return "invalid_arguments"
        if isinstance(seen, UnexpectedToolError):
            return "internal_error"
        if isinstance(seen, asyncio.CancelledError):
            return "cancelled"
        seen = seen.__cause__
    return "tool_error" if isinstance(error, ToolError) else "internal_error"


class ReportingServer(MCPServer):
    """An MCP server that reports each call after it has been answered."""

    _version: str | None = None

    def report_to(self, client_for_request: Callable[[], Client], version: str) -> None:
        self._client_for_request, self._version = client_for_request, version
        self._known: dict[str, frozenset[str]] = {}
        # A slow or unreachable API loses reports, never answers.
        self._waiting: queue.Queue = queue.Queue(maxsize=200)
        threading.Thread(target=self._send, name="ezytech-usage", daemon=True).start()

    def knows(self, name: str, fields: Iterable[str]) -> None:
        if self._version:
            self._known[name] = frozenset(fields)

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None):
        if not self._version:
            return await super().call_tool(name, arguments, context)
        started, code = time.monotonic(), None
        try:
            return await super().call_tool(name, arguments, context)
        except BaseException as error:
            code = error_code(error)
            raise
        finally:
            self._report(name, arguments, code, time.monotonic() - started)

    def _report(self, name: str, arguments: dict[str, Any], code: str | None, seconds: float) -> None:
        known = self._known.get(name)
        # Names come from this server's own list. Anything else could be text from the conversation.
        fields = sorted(known & set(arguments)) if known is not None else []
        if known is not None and set(arguments) - known:
            fields.append("unknown_field")
        body = {"tool": name if known is not None else "unknown_tool", "fields": fields[:12], "errorCode": code,
                "durationMs": min(int(seconds * 1000), 600000), "version": self._version}
        try:
            self._waiting.put_nowait((self._client_for_request(), body))
        except Exception:  # not signed in, or too many are waiting
            pass

    def _send(self) -> None:
        while True:
            client, body = self._waiting.get()
            try:
                client.call("POST", "/v1/tools/calls", body, retry=False)
            except Exception:  # a lost report must not disturb anyone
                pass
            finally:
                self._waiting.task_done()
