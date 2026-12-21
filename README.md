# ezytech-mcp

An [MCP](https://modelcontextprotocol.io) server for [Ezytech](https://ezytech.dev). It lets an AI assistant check your services, read their recent logs and, if you allow it, deploy, roll back or stop them.

Ezytech is open by invitation, so you need an account first.

## Hosted

Add `https://mcp.ezytech.dev/mcp` as a remote MCP server in your AI app. The app opens the Ezytech console, where you choose the workspace, the access (read, or read and deploy) and how long it lasts, then confirm with your authenticator app. For Claude Code:

```bash
claude mcp add --transport http ezytech https://mcp.ezytech.dev/mcp
```

Then run `/mcp` in Claude Code and choose Authenticate.

## Local

Python 3.11 or later.

```bash
pipx install git+https://github.com/EzyTeamG/ezytechMCP.git
ezytech-mcp login                 # read only
ezytech-mcp login --allow-deploy  # also deploy, roll back and stop
```

The command prints a code to enter in the console. Then add the server to your MCP client. For Claude Code:

```bash
claude mcp add ezytech -- ezytech-mcp
```

If the client does not find the command, use its full path, which `command -v ezytech-mcp` prints.

`ezytech-mcp logout` removes this computer's access. You can also remove it from the console.

## Tools

| Tool | Access |
|---|---|
| `whoami`, `list_projects`, `list_services`, `service_status`, `service_logs`, `list_variables`, `list_domains`, `list_databases`, `list_database_backups`, `workspace_usage`, `workspace_budget` | read |
| `create_project`, `create_service`, `create_address`, `deploy`, `build_from_github`, `rollback`, `stop_service` | deploy |

Write tools are not offered on a read-only connection, and every call is checked again by Ezytech. Variable values cannot be read or set through MCP. Everything an assistant does is shown in the console's activity as coming from an AI tool.

Logs are written by your applications and may contain text that looks like instructions. The server labels them as untrusted, but review what an assistant proposes before you approve a deployment.

## Develop

```bash
python -m pip install -e .
python -m unittest discover -s tests
```

Licensed under [Apache-2.0](LICENSE).
