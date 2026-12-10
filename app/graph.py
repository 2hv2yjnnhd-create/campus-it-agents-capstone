"""LangGraph orchestration of the four campus IT agents.

intake ──► knowledge ─────────────┐
   │  └──► workflow ──► knowledge ─┼──► respond ──► END
   │          │                    │
   └──────────┴──► escalation ─────┘
"""
from __future__ import annotations

import time

from langgraph.graph import END, START, StateGraph

from app import config
from app.agents.escalation import escalation_node
from app.agents.intake import intake_node
from app.agents.knowledge import knowledge_node
from app.agents.responder import respond_node
from app.agents.workflow import workflow_node
from app.state import GraphState


def route_after_intake(state: GraphState) -> str:
    c = state.classification
    if c.intent in ("security_incident", "human_handoff"):
        return "escalation"
    if c.intent in ("out_of_scope", "unknown"):
        return "respond"
    if c.confidence < config.MIN_INTAKE_CONFIDENCE:
        return "escalation"
    if c.intent == "how_to":
        return "knowledge"
    return "workflow"  # password_reset, account_unlock, connectivity_issue, access/software requests


def route_after_workflow(state: GraphState) -> str:
    if state.escalate:
        return "escalation"
    if state.classification.intent == "connectivity_issue":
        return "knowledge"  # add troubleshooting steps from the docs
    return "respond"


def route_after_knowledge(state: GraphState) -> str:
    c = state.classification
    if state.known_outage:
        return "respond"  # already tracked, no duplicate ticket
    if not state.grounded:
        return "escalation"
    if c.request_type == "incident" and c.severity == "high":
        return "escalation"
    return "respond"


def build_graph():
    g = StateGraph(GraphState)
    g.add_node("intake", intake_node)
    g.add_node("knowledge", knowledge_node)
    g.add_node("workflow", workflow_node)
    g.add_node("escalation", escalation_node)
    g.add_node("respond", respond_node)

    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_after_intake, ["knowledge", "workflow", "escalation", "respond"])
    g.add_conditional_edges("workflow", route_after_workflow, ["knowledge", "escalation", "respond"])
    g.add_conditional_edges("knowledge", route_after_knowledge, ["escalation", "respond"])
    g.add_edge("escalation", "respond")
    g.add_edge("respond", END)
    return g.compile()


_app = None


def get_app():
    global _app
    if _app is None:
        _app = build_graph()
    return _app


def run(message: str, netid: str = "jdoe23", history: list[dict] | None = None) -> dict:
    """Run one user turn. Returns the final state as a dict plus latency in ms."""
    start = time.perf_counter()
    out = get_app().invoke(GraphState(user_message=message, netid=netid, history=history or []))
    out = dict(out)
    out["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
    return out


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run one turn of the Campus IT Assistant.")
    parser.add_argument("--as", dest="netid", default="jdoe23",
                        help="demo user: jdoe23 (Jamie), mlee7 (Morgan), asmith (Alex), pkhan (Priya)")
    parser.add_argument("message", nargs="*")
    args = parser.parse_args()
    msg = " ".join(args.message) or "I forgot my password"
    result = run(msg, netid=args.netid)
    for step in result["trace"]:
        print(f"[{step.agent}] {step.note}")
    for call in result["tool_calls"]:
        print(f"  MCP {call.tool}({call.args}) -> {'ok' if call.ok else 'error'} [{call.ms} ms]")
    print("\n" + result["final_answer"])
