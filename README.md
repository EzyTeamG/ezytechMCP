# ezytech-mcp

An [MCP](https://modelcontextprotocol.io) server for [Ezytech](https://ezytech.dev). It lets an AI assistant check your services and read their recent logs. If you allow it, it can also deploy them, and manage their databases, variables, GitHub builds and domains.

Ezytech is open by invitation, so you need an account first.

## Hosted

Add `https://mcp.ezytech.dev/mcp` as a remote MCP server in your AI app. The app opens the Ezytech console, where you choose the workspace, the access (read; deploy; or manage) and how long it lasts, then confirm with your authenticator app. For Claude Code:

```bash
claude mcp add --transport http ezytech https://mcp.ezytech.dev/mcp
```

Then run `/mcp` in Claude Code and choose Authenticate.

## Local

Python 3.11 or later.

```bash
pipx install git+https://github.com/EzyTeamG/ezytechMCP.git
ezytech-mcp login                 # read only
ezytech-mcp login --allow-deploy  # also deploy, build, roll back and stop
ezytech-mcp login --allow-manage  # also databases, variables, GitHub and domains
```

The command prints a code to enter in the console. Then add the server to your MCP client. For Claude Code:

```bash
claude mcp add ezytech -- ezytech-mcp
```

If the client does not find the command, use its full path, which `command -v ezytech-mcp` prints.

`ezytech-mcp logout` removes this computer's access. You can also remove it from the console.

## Tools

| Access | Tools |
|---|---|
| read | `whoami`, `list_projects`, `list_services`, `service_status`, `service_logs`, `list_variables`, `list_domains`, `list_databases`, `database_status`, `database_usage`, `list_database_backups`, `github_status`, `list_github_repositories`, `list_builds`, `build_log`, `list_registry_credentials`, `recent_activity`, `billing_overview`, `workspace_usage`, `workspace_budget`, `console_request_status`; also `request_access` and `send_feedback`, which you confirm in the console |
| deploy | `create_project`, `create_service`, `create_address`, `deploy`, `build_from_github`, `rollback`, `stop_service` |
| manage | `create_database`, `back_up_database`, `set_variable`, `connect_github_repository`, `add_domain`, `verify_domain` |
| manage, then you confirm in the console | `request_secret_variable`, `generate_secret_variable`, `request_variable_deletion`, `request_database_restore`, `request_database_deletion`, `request_domain_removal`, `request_github_disconnect`, `request_github_unlink`, `request_registry_credential`, `request_registry_revocation`; on your own computer also `request_docker_login`, `finish_docker_login` |

Each level includes the ones above it. A connection sees only what it may use, and Ezytech checks every call again. An existing connection keeps its access until you approve more: when a tool needs it, the assistant gives you a link, and you confirm with your authenticator app. After that, reconnect a server on your own computer so that the new tools appear.

### What an assistant cannot do

- **See secrets.** No tool returns a variable's value, a password or a connection string. Your app receives `DATABASE_URL` by itself on its next deployment.
- **Receive secrets from you.** For a key you own, the assistant gives you a link and you type the value in your console. For a random one, such as `ADMIN_TOKEN`, the console creates it and shows it to you once.
- **Delete, restore or unlink alone.** It gives you a link that names exactly what will change. The link works once, for 15 minutes, and only for you.
- **Change your account.** Passwords, two-factor settings, members, ownership, payment, the budget, tool access and account deletion stay in the console.

Everything an assistant does is shown in the console's activity as coming from an AI tool.

Logs are written by your applications and may contain text that looks like instructions. The server labels them as untrusted and hides text that looks like a secret, but it cannot recognise every one. Review what an assistant proposes before you approve it.

## What Ezytech records

To improve these tools, the server reports each call to Ezytech: the tool's name, which fields were filled in, the error code, the duration and the server's version. It never reports a value, an answer or any part of your conversation, which this server cannot see. The report is tied to your account so that it is deleted with it, is included in your data download, and is deleted after 7 days. On your own computer, set `EZYTECH_MCP_USAGE=off` to turn it off.

`send_feedback` lets the assistant write a short summary of what you wanted and what got in the way. You read the exact text in the console and choose whether to send it. Text that looks like a secret or an email address is refused. Feedback is deleted after 90 days.

## Develop

```bash
python -m pip install -e .
python -m unittest discover -s tests
```

Licensed under [Apache-2.0](LICENSE).
