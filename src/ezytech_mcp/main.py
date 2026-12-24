"""ezytech-mcp: sign in, sign out, or run the local MCP server on standard input and output."""

from __future__ import annotations

import argparse
import os
import platform
import re
import sys

from ezytech.client import DEFAULT_URL, ApiError, Client, NetworkError
from ezytech.store import CredentialStore, StoreError, default_path

from . import __version__
from .tools import build_server


def _store() -> CredentialStore:
    # Separate from the command line tool, so each can be removed on its own.
    return CredentialStore(default_path("mcp-credentials.json"))


def _client(token: str | None = None) -> Client:
    return Client(token, url=os.environ.get("EZYTECH_API_URL") or DEFAULT_URL, agent="ezytech-mcp")


def login(args) -> None:
    label = args.name or re.sub(r"[^A-Za-z0-9 ._-]", "-", f"MCP {platform.node()}")[:60]
    client = _client()
    started = client.start_sign_in(source="mcp", scope="manage" if args.allow_manage else "deploy" if args.allow_deploy else "read", label=label)
    print(f"Open {started['verificationUri']}\nand enter this code: {started['userCode']}\n"
          "Approve it only in your own console. Waiting…", file=sys.stderr)
    approved = client.wait_for_approval(started)
    store = _store()
    previous = store.load()
    store.save(approved["accessToken"])
    if previous:
        try:
            _client(previous).sign_out()
        except (ApiError, NetworkError):
            pass
    access = {"manage": "read, deploy and manage", "deploy": "read and deploy"}.get(approved["scope"], "read only")
    print(f"Connected to {approved['workspace']['name']} with {access} access until {approved['expiresAt'][:10]}.",
          file=sys.stderr)


def logout(_args) -> None:
    store = _store()
    token = store.load()
    if token:
        try:
            _client(token).sign_out()
        except ApiError as error:
            if error.status != 401:
                raise
        store.delete()
    print("Signed out.", file=sys.stderr)


def serve(_args) -> None:
    token = os.environ.get("EZYTECH_MCP_TOKEN") or _store().load()
    if not token:
        raise StoreError("Not signed in. Run: ezytech-mcp login")
    client = _client(token)
    # Only the tools that the approved access allows are listed.
    scope = client.whoami()["scope"]
    build_server(lambda: client, scope=lambda: scope, expose=scope, local=True,
                 usage_version=None if os.environ.get("EZYTECH_MCP_USAGE", "").lower() == "off" else f"{__version__}+local").run("stdio")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ezytech-mcp", description="MCP server for Ezytech.")
    parser.add_argument("--version", action="version", version=f"ezytech-mcp {__version__}")
    commands = parser.add_subparsers(dest="command")
    sign_in = commands.add_parser("login", help="connect this computer; approve it in the console")
    sign_in.add_argument("--allow-deploy", action="store_true",
                         help="ask for deploy, rollback and stop as well as reading")
    sign_in.add_argument("--allow-manage", action="store_true",
                         help="ask for databases, variables, GitHub and domains as well as deploying")
    sign_in.add_argument("--name", help="name shown in the console")
    sign_in.set_defaults(handler=login)
    commands.add_parser("logout", help="remove this computer's access").set_defaults(handler=logout)
    commands.add_parser("serve", help="run on standard input and output (the default)").set_defaults(handler=serve)
    hosted = commands.add_parser("http", help="run the hosted server (for Ezytech's own deployment)")
    hosted.add_argument("--host", default="127.0.0.1")
    hosted.add_argument("--port", type=int, default=8080)
    hosted.set_defaults(handler=lambda args: __import__("ezytech_mcp.hosted", fromlist=["run"]).run(args.host, args.port))
    args = parser.parse_args(argv)
    try:
        getattr(args, "handler", serve)(args)
        return 0
    except (ApiError, NetworkError, StoreError, ValueError) as error:
        print(f"Error: {getattr(error, 'message', error)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
