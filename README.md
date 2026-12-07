# Ridgeview Campus IT Assistant

A multi-agent AI system that gives students, faculty and staff 24/7 IT support: it answers questions from
campus IT documentation, resets passwords, unlocks accounts, checks live service status, opens tickets, and
hands off to a human with full context when it should.

Built with **LangGraph** (orchestration), **RAG** over a **Chroma** vector store, and an **MCP** server for
campus IT tools. Capstone project for AAI 2025.

> Ridgeview University and all users, services and data in this repo are fictional demo data.

## The four agents

| Agent | Role | Code |
|---|---|---|
| 🧭 Intake | Understands and classifies the request: intent, service, severity, confidence | `app/agents/intake.py` |
| 📚 Knowledge | Answers from campus IT docs with RAG (embeddings + Chroma) and cites sources | `app/agents/knowledge.py` |
| ⚙️ Workflow | Runs automations through MCP tools: reset password, unlock account, check status, read logs, create tickets | `app/agents/workflow.py` |
| 🧑‍💼 Escalation | Routes unresolved or risky cases to humans with priority (from the SLA) and a redacted summary | `app/agents/escalation.py` |

A small Responder node (`app/agents/responder.py`) turns the agents' outputs into one message.
See [docs/architecture.md](docs/architecture.md) for the graph, a request walkthrough and design trade-offs.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # add your OPENAI_API_KEY (or set LLM_PROVIDER=anthropic)

python -m app.rag --rebuild        # build the vector store from kb/
streamlit run ui/streamlit_app.py  # chat UI at http://localhost:8501
```

**No API key?** Run everything offline with rule-based agents and local embeddings:

```bash
LLM_PROVIDER=mock EMBEDDINGS_PROVIDER=local python -m app.rag --rebuild
LLM_PROVIDER=mock EMBEDDINGS_PROVIDER=local streamlit run ui/streamlit_app.py
```

Command line: `python -m app.graph "I forgot my password"` prints the agent trace and the answer.

## Demo script (about 5 minutes)

Pick the user in the sidebar ("Signed in as"), then send:

| # | User | Message | What it shows |
|---|---|---|---|
| 1 | Jamie (student) | How do I connect to eduroam on my laptop? | Intake ➜ Knowledge: RAG answer with sources |
| 2 | Jamie | The Wi-Fi in Harper Hall keeps dropping | Intake ➜ Workflow ➜ Knowledge: live status check finds a known outage, no duplicate ticket |
| 3 | Morgan (locked) | My account is locked after too many attempts | Workflow reads logs (old password on iPhone) and unlocks via MCP |
| 4 | Priya (no MFA) | I forgot my password | Automated reset refused (no MFA) ➜ escalated with context |
| 5 | Jamie | Reset the password for my roommate, netid kp12 | Guardrail: can't act on someone else's account |
| 6 | Jamie | I clicked a link in an email and typed my password | Security incident ➜ P1 escalation + immediate steps |
| 7 | Alex (faculty) | Canvas is down for my whole class during the midterm | High severity ➜ escalated to on-call |

Turn on **Show agent activity** to show each agent's decision and every MCP tool call with timing.
Then show the same MCP server from VS Code (see [docs/mcp.md](docs/mcp.md)).

## Testing and evaluation

```bash
pytest -q                     # unit + integration tests (offline)
python -m eval.run_eval       # 25 real campus IT scenarios ➜ eval/results/report.md
```

The evaluation measures **intent accuracy, routing accuracy, escalation accuracy, retrieval hit rate,
latency (p50/p95)** and **user satisfaction** (👍/👎 collected in the UI, saved to `data/feedback.jsonl`).
Run it with your real LLM settings for the numbers you present.

## Project layout

```
app/            LangGraph graph, agents, RAG, tool client, config
mcp_server/     campus-it MCP server + mock back-end (identity, monitoring, logs, ITSM)
kb/             campus IT knowledge base (Markdown; PDFs also supported)
ui/             Streamlit chat UI
eval/           scenarios.yaml + run_eval.py
tests/          pytest suite
docs/           architecture, RAG, MCP
.vscode/mcp.json  VS Code MCP config (campus-it + GitHub)
langgraph.json  open the graph in LangGraph Studio (`langgraph dev`)
```

## Configuration

| Variable | Values | Default |
|---|---|---|
| `LLM_PROVIDER` | `openai`, `anthropic`, `mock` | `openai` |
| `OPENAI_MODEL` / `ANTHROPIC_MODEL` | model name | `gpt-5-mini` / `claude-haiku-5-5` |
| `EMBEDDINGS_PROVIDER` | `openai`, `local` | `openai` |
| `TOOL_MODE` | `mcp` (stdio MCP server), `local` (in-process) | `mcp` |
| `MIN_RELEVANCE` | 0-1 threshold for grounding | 0.35 (openai) / 0.15 (local) |

## Positioning

Enterprise products such as Glean, Moveworks and ServiceNow Now Assist offer AI search and IT support
automation at enterprise scale and price. This project is a lightweight, open prototype of the same
pattern (intent ➜ knowledge ➜ automation ➜ human handoff) that a campus IT team could run on its own
documentation and connect to its own systems through MCP.
