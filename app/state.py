"""Shared LangGraph state passed between the agents."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Intent = Literal[
    "password_reset",     # forgot / reset password
    "account_unlock",     # locked out
    "connectivity_issue", # wifi, vpn, lms, email, printing not working
    "how_to",             # informational question answered from the KB
    "access_request",     # needs approval: shares, admin systems, VPN for students
    "software_request",   # install / license request
    "security_incident",  # phishing clicked, compromised account, lost device
    "human_handoff",      # user explicitly asks for a person
    "out_of_scope",       # not an IT request
    "unknown",
]
RequestType = Literal["informational", "action", "incident", "unknown"]


class Classification(BaseModel):
    """Structured output of the Intake Agent."""
    intent: Intent = "unknown"
    request_type: RequestType = "unknown"
    service: Optional[Literal["wifi", "vpn", "lms", "email", "printing", "sso", "software", "other"]] = None
    severity: Literal["low", "medium", "high"] = "low"
    confidence: float = Field(0.0, ge=0, le=1)
    target_netid: Optional[str] = Field(None, description="NetID the action is for, if the user named someone else")
    building: Optional[str] = None
    rationale: str = ""


class Source(BaseModel):
    source: str
    section: str = ""
    relevance: float
    snippet: str


class ToolCall(BaseModel):
    agent: str
    tool: str
    args: dict[str, Any]
    ok: bool
    result: dict[str, Any] = Field(default_factory=dict)
    ms: float = 0.0


class TraceStep(BaseModel):
    agent: str
    note: str
    at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))


def _append(left: list, right: list) -> list:
    return (left or []) + (right or [])


class GraphState(BaseModel):
    # input
    user_message: str
    netid: str = "jdoe23"            # signed-in user (from SSO in production)
    history: list[dict] = Field(default_factory=list)

    # intake
    classification: Optional[Classification] = None

    # knowledge
    sources: list[Source] = Field(default_factory=list)
    knowledge_answer: Optional[str] = None
    grounded: bool = False

    # workflow
    tool_calls: list[ToolCall] = Field(default_factory=list)
    workflow_summary: Optional[str] = None
    workflow_failed: bool = False
    known_outage: bool = False

    # escalation
    escalate: bool = False
    escalation_reason: Optional[str] = None
    ticket_id: Optional[str] = None
    priority: Optional[str] = None

    # output
    final_answer: Optional[str] = None
    trace: list[TraceStep] = Field(default_factory=list)
