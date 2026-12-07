"""Responder: composes the final user-facing message from what the other agents produced."""
from __future__ import annotations

from app.agents.escalation import SLA
from app.state import GraphState, TraceStep

SECURITY_STEPS = (
    "While you wait, please do this now:\n"
    "1. Change your password at https://password.ridgeview.edu\n"
    "2. Review your MFA methods at https://mfa.ridgeview.edu and remove anything you don't recognize\n"
    "3. Don't approve any MFA prompt you didn't start"
)


def respond_node(state: GraphState) -> dict:
    c = state.classification
    parts: list[str] = []

    if c.intent == "out_of_scope":
        parts.append("I'm the campus IT assistant, so I can only help with IT topics like accounts, Wi-Fi, VPN, "
                     "Canvas, email, printing and software. For other questions, try the Ridgeview help center.")
    elif c.intent == "unknown" and not state.escalate:
        parts.append("Could you tell me a bit more? For example, which service (Wi-Fi, VPN, Canvas, email, printing) "
                     "and what happens when you try to use it, including any error message.")
    else:
        if state.known_outage:
            parts.append("⚠️ This looks related to a **known issue** that IT is already working on, "
                         "so there's no need to open a new ticket. Details from our status check are below.")
        if state.workflow_summary and not state.workflow_failed:
            if c.intent in ("access_request", "software_request"):
                parts.append(f"I've submitted your request as ticket **{state.ticket_id}**. It needs approval "
                             "from the data owner or your supervisor; typical turnaround is 2-5 business days.")
            elif c.intent in ("password_reset", "account_unlock"):
                parts.append("Done. Here's what I did:\n" + state.workflow_summary)
            else:
                parts.append("I checked our systems:\n" + state.workflow_summary)
        if state.knowledge_answer:
            parts.append(state.knowledge_answer)
        if state.escalate:
            sla = SLA.get(state.priority or "P3")
            if state.workflow_failed and state.workflow_summary:
                parts.append(state.workflow_summary)
            parts.append(f"I've passed this to the IT team as **{state.ticket_id or 'a new incident'}** "
                         f"(priority {state.priority}, first response within {sla}). "
                         "They have the full details, so you won't need to repeat yourself.")
            if c.intent == "security_incident":
                parts.append(SECURITY_STEPS)

    answer = "\n\n".join(p for p in parts if p)
    return {"final_answer": answer, "trace": state.trace + [TraceStep(agent="Responder", note="composed final answer")]}
