# MCP integration

## 1. The campus-it MCP server (used by the agents)
`mcp_server/campus_it_server.py` exposes the campus back-end as MCP tools:

| Tool | System | Used by |
|---|---|---|
| `lookup_user` | Identity provider | Workflow |
| `send_password_reset` | Identity provider | Workflow |
| `unlock_account` | Identity provider | Workflow |
| `check_service_status` | Monitoring | Workflow |
| `get_recent_logs` | Logging | Workflow |
| `create_ticket` | ITSM | Workflow |
| `create_incident` | ITSM | Escalation |
| `list_tickets` | ITSM | UI / VS Code |

With `TOOL_MODE=mcp` (default) the agents start this server as a subprocess and talk to it over stdio
using the MCP protocol (`app/tools.py`). The agents only know tool names and arguments, not how each
system works.

## 2. VS Code as an MCP client (GitHub + campus-it)
`.vscode/mcp.json` registers two servers for VS Code (GitHub Copilot Chat in Agent mode):

- **campus-it**: the same server the agents use. In Copilot Chat try:
  "Check the status of the wifi service" or "List tickets for jdoe23".
- **github**: GitHub's remote MCP server (`https://api.githubcopilot.com/mcp/`). Sign in when prompted.
  Try: "Create a GitHub issue in this repo titled 'Harper Hall Wi-Fi drops' with the incident details" or
  "List open issues in this repo".

Steps:
1. Open the project folder in VS Code (1.99+) with GitHub Copilot enabled.
2. Create the venv first (`python -m venv .venv` and install requirements). On Windows change the command in
   `.vscode/mcp.json` to `${workspaceFolder}\\.venv\\Scripts\\python.exe`.
3. Open `.vscode/mcp.json` and click **Start** above each server (or run "MCP: List Servers").
4. Open Copilot Chat, switch to **Agent** mode, click the tools icon and confirm both servers' tools are listed.

For Jira instead of GitHub, add the Atlassian Rovo MCP server following
[Atlassian's IDE setup guide](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/setting-up-ides/).
GitHub's own guide: [Set up the GitHub MCP server](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/set-up-the-github-mcp-server).

## 3. Why MCP instead of direct API calls

| | Traditional API integration | MCP |
|---|---|---|
| Integration work | Custom client code per system and per AI app | One server per system, reused by every MCP client |
| Discovery | Read docs, hard-code endpoints | Client calls `list_tools` and gets names, descriptions, JSON schemas |
| Reuse | Agent code tied to one app | Same server used by our LangGraph agents, VS Code, Claude Desktop |
| Swapping systems | Change agent code | Replace the server; agents keep calling `create_ticket` |
| Security boundary | Credentials spread through app code | Credentials live in the server; clients get only the tools |

Demo idea: show the *same* `check_service_status` tool being called by the LangGraph Workflow Agent (in the
agent activity panel of the UI) and by Copilot Chat in VS Code.
