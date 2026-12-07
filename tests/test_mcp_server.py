"""Checks the campus-it MCP server speaks real MCP over stdio."""
import os

os.environ.update(LLM_PROVIDER="mock", EMBEDDINGS_PROVIDER="local", TOOL_MODE="mcp")

from app.tools import MCPToolClient  # noqa: E402


def test_mcp_server_lists_and_calls_tools():
    client = MCPToolClient()
    assert {"send_password_reset", "check_service_status", "create_incident"} <= set(client.list_tools())
    result = client.call("check_service_status", service="eduroam")
    assert result["service"] == "wifi" and result["status"] in ("operational", "degraded", "outage")
