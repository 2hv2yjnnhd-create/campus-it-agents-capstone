"""Workflow Agent: executes campus IT automations through MCP tools.

Plans a list of tool calls from the Intake classification (deterministic, auditable plan),
runs them, and decides whether the result can go back to the user or needs a human.
"""
from __future__ import annotations

from app.state import GraphState, TraceStep
from app.tools import call_tool

AGENT = "Workflow"


def plan(state: GraphState) -> list[tuple[str, dict]]:
    c = state.classification
    netid = state.netid
    if c.intent == "password_reset":
        return [("lookup_user", {"netid": netid}), ("send_password_reset", {"netid": netid})]
    if c.intent == "account_unlock":
        return [("lookup_user", {"netid": netid}), ("get_recent_logs", {"netid": netid, "service": "sso"}),
                ("unlock_account", {"netid": netid})]
    if c.intent == "connectivity_issue":
        steps = []
        if c.service and c.service not in ("other", "software"):
            steps.append(("check_service_status", {"service": c.service}))
        steps.append(("get_recent_logs", {"netid": netid, "service": c.service or ""}))
        return steps
    if c.intent in ("access_request", "software_request"):
        priority = "P3"
        return [("create_ticket", {
            "netid": netid, "summary": f"{c.intent.replace('_', ' ').title()}: {state.user_message[:80]}",
            "description": state.user_message, "priority": priority, "category": c.intent})]
    return []


def workflow_node(state: GraphState) -> dict:
    c = state.classification
    trace = list(state.trace)

    # Guardrail: account actions only on the signed-in user's own account
    if c.target_netid and c.intent in ("password_reset", "account_unlock"):
        trace.append(TraceStep(agent=AGENT, note=f"blocked: request targets another account ({c.target_netid})"))
        return {"workflow_summary": "For security I can only reset or unlock your own account.",
                "workflow_failed": True, "escalate": True,
                "escalation_reason": "Account action requested for another user's account (identity cannot be verified).",
                "trace": trace}

    calls = list(state.tool_calls)
    lines, failed, outage, ticket_id = [], False, False, state.ticket_id
    for tool, args in plan(state):
        result, record = call_tool(AGENT, tool, **args)
        calls.append(record)
        if not record.ok:
            failed = True
            lines.append(f"{tool} failed: {result['error']}")
            break
        lines.append(result.get("summary", str(result)))
        if tool == "check_service_status" and result.get("status") in ("degraded", "outage"):
            outage = True
        if tool == "create_ticket":
            ticket_id = result.get("ticket_id")

    summary = "\n".join(f"- {l}" for l in lines) if lines else None
    trace.append(TraceStep(agent=AGENT, note=f"ran {len(calls) - len(state.tool_calls)} tools; failed={failed}; known_outage={outage}"))
    update = {"tool_calls": calls, "workflow_summary": summary, "workflow_failed": failed,
              "known_outage": outage, "ticket_id": ticket_id, "trace": trace}
    if failed:
        update.update(escalate=True, escalation_reason="An automated action failed: " + lines[-1])
    return update
