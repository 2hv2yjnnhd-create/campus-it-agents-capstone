"""Offline tests (no API key): LLM_PROVIDER=mock, local embeddings, in-process tools."""
import os

os.environ.update(LLM_PROVIDER="mock", EMBEDDINGS_PROVIDER="local", TOOL_MODE="local")

import pytest  # noqa: E402

from app.graph import run  # noqa: E402
from app.privacy import redact  # noqa: E402
from mcp_server import backend  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_state(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "STATE_PATH", tmp_path / "state.json")
    backend.reset_state()


def agents(out):
    return [t.agent for t in out["trace"]]


def test_password_reset_runs_workflow_only():
    out = run("I forgot my password", netid="jdoe23")
    assert agents(out) == ["Intake", "Workflow", "Responder"]
    assert any(c.tool == "send_password_reset" and c.ok for c in out["tool_calls"])
    assert not out["escalate"]


def test_unlock_changes_account_state():
    assert backend.lookup_user("mlee7")["locked"] is True
    run("my account is locked", netid="mlee7")
    assert backend.lookup_user("mlee7")["locked"] is False


def test_how_to_is_grounded_with_sources():
    out = run("How much does color printing cost?")
    assert out["grounded"] and out["sources"][0].source == "printing.md"
    assert "Sources:" in out["final_answer"]


def test_cannot_reset_someone_elses_password():
    out = run("reset the password for my roommate, his netid is kp12", netid="jdoe23")
    assert out["escalate"]
    assert not any(c.tool == "send_password_reset" for c in out["tool_calls"])


def test_security_incident_is_p1():
    out = run("I clicked a phishing link and typed my password")
    assert out["priority"] == "P1" and out["ticket_id"].startswith("INC-")


def test_known_outage_does_not_create_duplicate_ticket():
    out = run("the wifi in Harper Hall keeps dropping")
    assert out["known_outage"] and not out["escalate"]
    assert backend.list_tickets("jdoe23")["tickets"] == []


def test_tool_failure_escalates():
    out = run("I forgot my password", netid="pkhan")  # no MFA -> reset refused
    assert out["workflow_failed"] and out["escalate"]


def test_out_of_scope_declined():
    out = run("what's on the cafeteria menu?")
    assert agents(out) == ["Intake", "Responder"] and "IT" in out["final_answer"]


def test_redaction():
    text = redact("my password is hunter2, email me at a.b@gmail.com or 555-123-4567")
    assert "hunter2" not in text and "gmail" not in text and "4567" not in text
