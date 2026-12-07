"""Mock campus IT back-end systems (identity provider, monitoring, logs, ITSM).

Every tool returns a plain dict so it can be exposed over MCP or called in-process.
State lives in a JSON file so tickets survive restarts and can be shown in the demo.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "data" / "seed.json"
STATE_PATH = Path(os.getenv("CAMPUS_IT_STATE", ROOT / "data" / "state.json"))

_lock = threading.Lock()

SERVICE_ALIASES = {
    "wifi": "wifi", "wi-fi": "wifi", "eduroam": "wifi", "wireless": "wifi", "internet": "wifi",
    "vpn": "vpn", "globalprotect": "vpn",
    "lms": "lms", "canvas": "lms",
    "email": "email", "outlook": "email", "m365": "email", "office": "email", "teams": "email",
    "printing": "printing", "printer": "printing", "print": "printing",
    "sso": "sso", "password": "sso", "login": "sso", "account": "sso",
}


def _load() -> dict:
    if not STATE_PATH.exists():
        reset_state()
    return json.loads(STATE_PATH.read_text())


def _save(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2))


def reset_state() -> dict:
    """Restore the demo data to its initial seed (useful before a demo or test run)."""
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SEED_PATH, STATE_PATH)
    return {"ok": True, "summary": "Demo state reset."}


def _mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_service(service: str | None) -> str | None:
    if not service:
        return None
    return SERVICE_ALIASES.get(service.strip().lower(), service.strip().lower())


# ---------------------------------------------------------------- identity (IdP)
def lookup_user(netid: str) -> dict:
    state = _load()
    user = state["users"].get((netid or "").lower())
    if not user:
        return {"error": f"No account found for NetID '{netid}'."}
    return {
        "netid": netid.lower(),
        "name": user["name"],
        "role": user["role"],
        "department": user["department"],
        "locked": user["locked"],
        "mfa_enrolled": user["mfa_enrolled"],
        "vpn_access": user["vpn_access"],
        "recovery_email": _mask_email(user["recovery_email"]),
        "summary": f"{user['name']} ({user['role']}, {user['department']}); locked={user['locked']}",
    }


def send_password_reset(netid: str) -> dict:
    """Send a one-time password reset link to the user's recovery email (never reveals a password)."""
    with _lock:
        state = _load()
        user = state["users"].get((netid or "").lower())
        if not user:
            return {"error": f"No account found for NetID '{netid}'."}
        if not user["mfa_enrolled"]:
            return {"error": "User is not enrolled in MFA; identity must be verified in person or by video call."}
        expires = (_now() + timedelta(minutes=30)).strftime("%H:%M UTC")
        return {
            "ok": True,
            "summary": f"One-time reset link sent to {_mask_email(user['recovery_email'])}, valid until {expires}.",
        }


def unlock_account(netid: str) -> dict:
    with _lock:
        state = _load()
        user = state["users"].get((netid or "").lower())
        if not user:
            return {"error": f"No account found for NetID '{netid}'."}
        if not user["locked"]:
            return {"ok": True, "summary": "Account was not locked; no change made."}
        user["locked"] = False
        user["failed_logins_24h"] = 0
        _save(state)
        return {"ok": True, "summary": "Account unlocked. Update any saved passwords on phones or laptops to avoid a new lockout."}


# ---------------------------------------------------------------- monitoring & logs
def check_service_status(service: str) -> dict:
    state = _load()
    key = normalize_service(service)
    svc = state["services"].get(key or "")
    if not svc:
        return {"error": f"Unknown service '{service}'. Known: {', '.join(state['services'])}."}
    return {
        "service": key,
        "name": svc["name"],
        "status": svc["status"],
        "detail": svc["detail"],
        "affected_buildings": svc["affected_buildings"],
        "summary": f"{svc['name']}: {svc['status']}. {svc['detail']}",
    }


def get_recent_logs(netid: str, service: str | None = None, hours: int = 24) -> dict:
    state = _load()
    entries = state["logs"].get((netid or "").lower(), [])
    key = normalize_service(service)
    if key:
        entries = [e for e in entries if e["service"] == key]
    findings = "; ".join(e["detail"] for e in entries) or "No relevant log entries."
    return {"netid": netid, "service": key, "hours": hours, "entries": entries,
            "summary": f"{len(entries)} log entries in last {hours}h. {findings}"}


# ---------------------------------------------------------------- ITSM (tickets)
def _new_id(prefix: str) -> str:
    return f"{prefix}-{random.randint(10000, 99999)}"


def create_ticket(netid: str, summary: str, description: str, priority: str = "P3",
                  category: str = "general") -> dict:
    with _lock:
        state = _load()
        ticket = {
            "id": _new_id("TKT"), "type": "request", "netid": netid, "summary": summary,
            "description": description, "priority": priority, "category": category,
            "status": "open", "created": _now().isoformat(timespec="seconds"),
        }
        state["tickets"].append(ticket)
        _save(state)
    return {"ok": True, "ticket_id": ticket["id"], "summary": f"Ticket {ticket['id']} created ({priority})."}


def create_incident(netid: str, summary: str, description: str, priority: str = "P2",
                    category: str = "general") -> dict:
    with _lock:
        state = _load()
        inc = {
            "id": _new_id("INC"), "type": "incident", "netid": netid, "summary": summary,
            "description": description, "priority": priority, "category": category,
            "status": "assigned", "assigned_group": "Service Desk Tier 2" if priority in ("P3", "P4") else "On-call Engineer",
            "created": _now().isoformat(timespec="seconds"),
        }
        state["tickets"].append(inc)
        _save(state)
    return {"ok": True, "incident_id": inc["id"], "ticket_id": inc["id"],
            "summary": f"Incident {inc['id']} created ({priority}), assigned to {inc['assigned_group']}."}


def list_tickets(netid: str | None = None) -> dict:
    state = _load()
    tickets = [t for t in state["tickets"] if not netid or t["netid"] == netid]
    return {"tickets": tickets, "summary": f"{len(tickets)} tickets."}


TOOLS = {
    "lookup_user": lookup_user,
    "send_password_reset": send_password_reset,
    "unlock_account": unlock_account,
    "check_service_status": check_service_status,
    "get_recent_logs": get_recent_logs,
    "create_ticket": create_ticket,
    "create_incident": create_incident,
    "list_tickets": list_tickets,
}
