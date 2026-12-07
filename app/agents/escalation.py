"""Escalation Agent: hands unresolved or risky cases to a human with a complete, redacted summary.

Sets priority from the Service Desk SLA (kb/service_desk_sla.md) and opens an incident via MCP.
"""
from __future__ import annotations

from app import llm as llm_mod
from app.privacy import redact
from app.state import GraphState, TraceStep
from app.tools import call_tool

AGENT = "Escalation"

SLA = {"P1": "15 minutes", "P2": "1 hour", "P3": "4 business hours", "P4": "1 business day"}

SUMMARY_PROMPT = """You are the Escalation Agent for a campus IT service desk.
Write a handoff note for a human IT engineer (max 120 words) with these headings:
Problem, What the assistant already did, Diagnostics, Suggested next step.
Use only the facts given. Do not include passwords or personal contact details."""


def priority_for(state: GraphState) -> str:
    c = state.classification
    if c.intent == "security_incident":
        return "P1"
    if c.severity == "high":
        return "P2"
    if c.intent == "how_to":
        return "P4"
    return "P3"


def reason_for(state: GraphState) -> str:
    c = state.classification
    if state.escalation_reason:
        return state.escalation_reason
    if c.intent == "security_incident":
        return "Security incident: requires the Information Security Office."
    if c.intent == "human_handoff":
        return "User asked to speak with a person."
    if c.request_type == "incident" and c.severity == "high":
        return "Possible outage affecting multiple users."
    if not state.grounded:
        return "The knowledge base did not contain a confident answer."
    return "Unresolved request."


def _template_summary(state: GraphState, reason: str) -> str:
    c = state.classification
    done = "\n".join(f"- {t.tool}: {t.result.get('summary', t.result.get('error', ''))}" for t in state.tool_calls) or "- none"
    return (f"Problem: {state.user_message}\n"
            f"Classification: {c.intent} / service={c.service} / severity={c.severity}\n"
            f"Why escalated: {reason}\n"
            f"What the assistant already did:\n{done}\n"
            f"Knowledge base sources: {', '.join(s.source for s in state.sources) or 'none'}")


def escalation_node(state: GraphState) -> dict:
    c = state.classification
    priority = priority_for(state)
    reason = reason_for(state)

    summary = _template_summary(state, reason)
    llm = llm_mod.get_llm()
    if llm is not None:
        try:
            msg = llm.invoke([("system", SUMMARY_PROMPT), ("human", summary)])
            summary = (msg.content if isinstance(msg.content, str) else str(msg.content)) + "\n\n---\n" + summary
        except Exception:
            pass
    summary = redact(summary)

    result, record = call_tool(
        AGENT, "create_incident", netid=state.netid,
        summary=f"[AI escalation] {c.intent.replace('_', ' ')}: {redact(state.user_message)[:80]}",
        description=summary, priority=priority, category=c.intent)
    trace = state.trace + [TraceStep(agent=AGENT, note=f"{priority} incident {result.get('incident_id', 'FAILED')}: {reason}")]
    return {"escalate": True, "escalation_reason": reason, "priority": priority,
            "ticket_id": result.get("incident_id") or state.ticket_id,
            "tool_calls": state.tool_calls + [record], "trace": trace}
