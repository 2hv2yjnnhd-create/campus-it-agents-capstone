"""Intake Agent: understands and classifies the request (intent, service, severity, confidence)."""
from __future__ import annotations

import re

from app import llm as llm_mod
from app.state import Classification, GraphState, TraceStep

SYSTEM_PROMPT = """You are the Intake Agent for Ridgeview University's campus IT assistant.
Classify the user's latest message. Do not answer it.

Intents:
- password_reset: forgot password, wants to reset/change it, password expired
- account_unlock: account locked, "too many attempts"
- connectivity_issue: a campus service is not working (wifi/eduroam, vpn, canvas/lms, email/outlook/teams, printing, sso/login)
- how_to: question about how to do something or a policy (answerable from documentation)
- access_request: wants access to a share, system, VPN (as a student), shared mailbox, admin system; needs approval
- software_request: wants software installed or licensed on a university computer
- security_incident: clicked a phishing link, gave away a password, suspicious MFA prompts, compromised account, lost/stolen device
- human_handoff: explicitly asks for a human/agent/person
- out_of_scope: not about campus IT
- unknown: too vague to tell

request_type: informational (how_to), action (password_reset, account_unlock, access_request, software_request),
incident (connectivity_issue, security_incident), unknown (human_handoff, out_of_scope, unknown).
severity: high for security incidents, outages affecting many people, or exam-time LMS failures; medium for one user blocked
from working; low for questions.
service: wifi, vpn, lms, email, printing, sso, software, other, or null.
target_netid: only if the user asks for an action on SOMEONE ELSE's account (e.g. "reset my roommate's password, netid kp12").
confidence: 0-1, how sure you are of the intent."""

# ------------------------------------------------------------------ offline fallback
_RULES: list[tuple[str, str, str]] = [
    # (intent, regex, service)
    ("security_incident", r"phish|clicked (a|the|on)|scam|hacked|compromis|suspicious|stolen|lost (my )?(laptop|phone|device)|didn'?t (start|request).*(mfa|prompt|code)|(mfa|prompt|code).{0,40}(didn'?t|did not) (start|request)|gave .*password|mfa prompts? i", "sso"),
    ("human_handoff", r"\b(human|real person|talk to (someone|a person|an agent)|speak (to|with) (someone|a person|an agent)|live agent)\b", None),
    ("account_unlock", r"locked|lock ?out|too many (attempts|tries)|unlock", "sso"),
    ("password_reset", r"(forgot|reset|change|expired|new).{0,25}password|password.{0,20}(reset|forgot|expired)|can'?t remember my password", "sso"),
    ("access_request", r"(need|request|get|give me|want) (access|permission)|access to (the )?(share|drive|folder|banner|workday|vpn|shared mailbox)|shared mailbox", None),
    ("software_request", r"install|license|need (matlab|spss|stata|adobe|photoshop)|software (request|center)", "software"),
    ("connectivity_issue", r"(not|isn'?t|won'?t|can'?t|cannot|doesn'?t|keeps?|stopped).{0,30}(work|connect|load|drop|print|sync|open|sign|log)|down|outage|no internet|disconnect|error|froze|slow|not showing|missing|isn'?t (receiving|getting)", None),
    ("how_to", r"^(how|what|where|when|can i|do i|is there|which|who)\b|\?$|how (do|can|to)", None),
]
_SERVICES = [
    ("wifi", r"wi-?fi|eduroam|wireless|internet|ridgeguest|network"),
    ("vpn", r"\bvpn\b|globalprotect"),
    ("lms", r"canvas|\blms\b|course|assignment|quiz"),
    ("email", r"e-?mail|outlook|teams|onedrive|office|mailbox|microsoft 365"),
    ("printing", r"print"),
    ("software", r"matlab|spss|stata|adobe|software"),
    ("sso", r"password|login|log in|sign in|mfa|netid|account"),
]
_OUT_OF_SCOPE = r"\b(cafeteria|menu|parking|tuition|weather|grade appeal|dining|sports|football|joke)\b"


def classify_offline(text: str) -> Classification:
    t = text.lower().strip()
    service = next((s for s, rx in _SERVICES if re.search(rx, t)), None)
    building = None
    if m := re.search(r"\b([A-Z][a-z]+ (Hall|Library|Center|Building))\b", text):
        building = m.group(1)
    if re.search(_OUT_OF_SCOPE, t) and not service:
        return Classification(intent="out_of_scope", request_type="unknown", confidence=0.8, rationale="offline rule: out of scope")
    for intent, rx, default_service in _RULES:
        if re.search(rx, t):
            request_type = {
                "password_reset": "action", "account_unlock": "action", "access_request": "action",
                "software_request": "action", "connectivity_issue": "incident", "security_incident": "incident",
                "how_to": "informational",
            }.get(intent, "unknown")
            severity = "high" if intent == "security_incident" or re.search(r"everyone|whole (building|floor|class)|all students|exam", t) else (
                "medium" if request_type in ("action", "incident") else "low")
            target = None
            if m := re.search(r"(?:netid|net id)\s*(?:is\s*)?([a-z]+\d*)", t):
                target = m.group(1)
            return Classification(intent=intent, request_type=request_type, service=service or default_service,
                                  severity=severity, confidence=0.75, target_netid=target, building=building,
                                  rationale=f"offline rule matched: {intent}")
    return Classification(intent="unknown", request_type="unknown", service=service, confidence=0.3,
                          rationale="no rule matched")


# ------------------------------------------------------------------ node
def intake_node(state: GraphState) -> dict:
    llm = llm_mod.get_llm()
    if llm is None:
        c = classify_offline(state.user_message)
    else:
        history = "\n".join(f"{m['role']}: {m['content']}" for m in state.history[-4:])
        prompt = [("system", SYSTEM_PROMPT),
                  ("human", f"Recent conversation:\n{history or '(none)'}\n\nLatest message:\n{state.user_message}")]
        try:
            c = llm.with_structured_output(Classification).invoke(prompt)
        except Exception as e:  # LLM outage -> degrade gracefully to rules
            c = classify_offline(state.user_message)
            c.rationale += f" (LLM error: {type(e).__name__})"
    if c.target_netid and c.target_netid.lower() == state.netid.lower():
        c.target_netid = None
    note = f"intent={c.intent}, type={c.request_type}, service={c.service}, severity={c.severity}, confidence={c.confidence:.2f}"
    return {"classification": c, "trace": state.trace + [TraceStep(agent="Intake", note=note)]}
