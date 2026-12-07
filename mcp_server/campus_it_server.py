"""Campus IT MCP server.

Exposes the campus IT back-end (identity, monitoring, logs, ticketing) as MCP tools.
Any MCP client can use it: this project's Workflow/Escalation agents, VS Code
(see .vscode/mcp.json), or Claude Desktop.

Run:  python -m mcp_server.campus_it_server        (stdio transport)
"""
from mcp.server.fastmcp import FastMCP

from mcp_server import backend

mcp = FastMCP("campus-it", log_level="WARNING")


@mcp.tool()
def lookup_user(netid: str) -> dict:
    """Look up a campus account by NetID (role, department, lock and MFA status)."""
    return backend.lookup_user(netid)


@mcp.tool()
def send_password_reset(netid: str) -> dict:
    """Send a one-time password reset link to the user's registered recovery email."""
    return backend.send_password_reset(netid)


@mcp.tool()
def unlock_account(netid: str) -> dict:
    """Unlock a campus account that was locked after too many failed sign-ins."""
    return backend.unlock_account(netid)


@mcp.tool()
def check_service_status(service: str) -> dict:
    """Check the live status of a campus service: wifi, vpn, lms, email, printing or sso."""
    return backend.check_service_status(service)


@mcp.tool()
def get_recent_logs(netid: str, service: str = "", hours: int = 24) -> dict:
    """Get recent authentication/connection log entries for a user, optionally for one service."""
    return backend.get_recent_logs(netid, service or None, hours)


@mcp.tool()
def create_ticket(netid: str, summary: str, description: str, priority: str = "P3",
                  category: str = "general") -> dict:
    """Create a service request ticket in the campus ITSM system."""
    return backend.create_ticket(netid, summary, description, priority, category)


@mcp.tool()
def create_incident(netid: str, summary: str, description: str, priority: str = "P2",
                    category: str = "general") -> dict:
    """Create an incident and assign it to a human IT team (used for escalation)."""
    return backend.create_incident(netid, summary, description, priority, category)


@mcp.tool()
def list_tickets(netid: str = "") -> dict:
    """List tickets and incidents, optionally for one NetID."""
    return backend.list_tickets(netid or None)


if __name__ == "__main__":
    mcp.run()
