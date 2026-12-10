"""Campus IT Assistant chat UI.

Run:  streamlit run ui/streamlit_app.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.graph import run  # noqa: E402
from mcp_server import backend  # noqa: E402

DEMO_USERS = {
    "jdoe23": "Jamie Doe · student (Harper Hall resident)",
    "mlee7": "Morgan Lee · student (account locked)",
    "asmith": "Alex Smith · faculty (VPN user)",
    "pkhan": "Priya Khan · staff (no MFA enrolled)",
}
SUGGESTIONS = [
    "I forgot my password",
    "The Wi-Fi in Harper Hall keeps dropping",
    "How much does color printing cost?",
    "I clicked a link in an email and entered my password",
]
AGENT_ICONS = {"Intake": "🧭", "Knowledge": "📚", "Workflow": "⚙️", "Escalation": "🧑‍💼", "Responder": "💬"}

st.set_page_config(page_title="Ridgeview Campus IT Assistant", page_icon="🎓", layout="wide")


def save_feedback(idx: int, rating: str) -> None:
    turn = st.session_state.messages[idx]
    config.FEEDBACK_LOG.parent.mkdir(exist_ok=True)
    with open(config.FEEDBACK_LOG, "a") as f:
        f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "netid": st.session_state.netid,
                            "question": turn.get("question"), "intent": turn.get("intent"), "rating": rating}) + "\n")
    turn["rated"] = rating


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("🎓 Ridgeview IT")
    netid = st.selectbox("Signed in as (demo SSO)", list(DEMO_USERS), format_func=lambda k: DEMO_USERS[k])
    if netid != st.session_state.get("netid"):
        st.session_state.netid = netid
        st.session_state.messages = []
    show_trace = st.toggle("Show agent activity", value=True)

    st.subheader("Service status")
    for key in ["wifi", "vpn", "lms", "email", "printing", "sso"]:
        s = backend.check_service_status(key)
        icon = {"operational": "🟢", "degraded": "🟡", "outage": "🔴"}.get(s["status"], "⚪")
        st.caption(f"{icon} {s['name']}")

    st.subheader("My tickets")
    tickets = backend.list_tickets(netid)["tickets"]
    if not tickets:
        st.caption("No open tickets.")
    for t in tickets[-5:]:
        st.caption(f"**{t['id']}** · {t['priority']} · {t['status']}  \n{t['summary'][:60]}")

    st.divider()
    st.caption(f"LLM: `{config.LLM_PROVIDER}` · embeddings: `{config.EMBEDDINGS_PROVIDER}` · tools: `{config.TOOL_MODE}`")
    if st.button("Reset demo data"):
        backend.reset_state()
        st.session_state.messages = []
        st.rerun()

# ---------------------------------------------------------------- chat
st.title("Campus IT Assistant")
st.caption("Ask about passwords, Wi-Fi, VPN, Canvas, email, printing or software. "
           "I can reset passwords, unlock accounts, check systems and open tickets. Available 24/7.")

if "messages" not in st.session_state:
    st.session_state.messages = []

if not st.session_state.messages:
    cols = st.columns(len(SUGGESTIONS))
    for col, text in zip(cols, SUGGESTIONS):
        if col.button(text, use_container_width=True):
            st.session_state.pending = text
            st.rerun()

for i, m in enumerate(st.session_state.messages):
    with st.chat_message(m["role"], avatar="🎓" if m["role"] == "assistant" else None):
        st.markdown(m["content"])
        if m["role"] != "assistant":
            continue
        if m.get("sources") and "Sources:" not in m["content"]:
            st.caption("Sources: " + ", ".join(sorted({s.source for s in m["sources"]})))
        if show_trace and m.get("trace"):
            with st.expander(f"Agent activity · {m['latency_ms']:.0f} ms"):
                for step in m["trace"]:
                    st.markdown(f"{AGENT_ICONS.get(step.agent, '•')} **{step.agent}**: {step.note}")
                for call in m.get("tool_calls", []):
                    st.code(f"MCP {call.tool}({json.dumps(call.args)[:120]}) -> {'ok' if call.ok else 'error'} [{call.ms} ms]",
                            language="text")
        if "rated" in m:
            st.caption("Thanks for the feedback!")
        else:
            c1, c2, _ = st.columns([1, 1, 10])
            c1.button("👍", key=f"up{i}", on_click=save_feedback, args=(i, "up"))
            c2.button("👎", key=f"down{i}", on_click=save_feedback, args=(i, "down"))

prompt = st.chat_input("Describe your IT issue…") or st.session_state.pop("pending", None)
if prompt:
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.spinner("Working on it…"):
        out = run(prompt, netid=st.session_state.netid, history=history)
    st.session_state.messages.append({
        "role": "assistant", "content": out["final_answer"], "question": prompt,
        "intent": out["classification"].intent, "sources": out["sources"], "trace": out["trace"],
        "tool_calls": out["tool_calls"], "latency_ms": out["latency_ms"],
    })
    st.rerun()
