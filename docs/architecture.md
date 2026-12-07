# Architecture

## Agent graph (LangGraph)

```mermaid
flowchart LR
    U([Student / Faculty / Staff]) --> UI[Streamlit chat UI]
    UI --> I

    subgraph LG[LangGraph orchestration · shared GraphState]
        I[🧭 Intake Agent<br/>classify intent, service,<br/>severity, confidence]
        K[📚 Knowledge Agent<br/>RAG over campus IT docs]
        W[⚙️ Workflow Agent<br/>plans + runs automations]
        E[🧑‍💼 Escalation Agent<br/>priority + handoff note]
        R[💬 Responder<br/>composes final answer]

        I -- how_to --> K
        I -- reset / unlock / outage / requests --> W
        I -- security / wants human / low confidence --> E
        I -- out of scope / unclear --> R
        W -- connectivity issue --> K
        W -- tool failed / guardrail --> E
        W -- done --> R
        K -- not grounded / high severity --> E
        K -- answered --> R
        E --> R
    end

    K <--> V[(Chroma vector DB<br/>embeddings of kb/*.md, *.pdf)]
    W --> M
    E --> M
    subgraph MCPL[MCP tool layer]
        M[campus-it MCP server<br/>stdio]
        M --> IDP[Identity: lookup_user,<br/>send_password_reset, unlock_account]
        M --> MON[Monitoring: check_service_status,<br/>get_recent_logs]
        M --> ITSM[ITSM: create_ticket,<br/>create_incident, list_tickets]
    end
    ITSM --> H([Human IT staff])
```

## Request walkthrough: "The Wi-Fi in Harper Hall keeps dropping"

```mermaid
sequenceDiagram
    participant U as Student
    participant I as Intake
    participant W as Workflow
    participant M as MCP server
    participant K as Knowledge
    participant R as Responder
    U->>I: "The Wi-Fi in Harper Hall keeps dropping"
    I->>W: connectivity_issue, service=wifi, severity=medium
    W->>M: check_service_status(wifi)
    M-->>W: degraded, Harper Hall (known issue)
    W->>M: get_recent_logs(jdoe23, wifi)
    M-->>W: AP-3F-12 reboot
    W->>K: add troubleshooting steps
    K->>K: retrieve wifi_eduroam.md > Troubleshooting
    K->>R: grounded answer + sources
    R-->>U: known issue, no ticket needed + steps + sources
```

## Separation of concerns

| Agent | Owns | Never does |
|---|---|---|
| Intake | Understanding the request (structured output) | Answer or act |
| Knowledge | Answers from documentation, with citations | Call back-end systems |
| Workflow | Deterministic, auditable plan of tool calls | Make up answers |
| Escalation | Priority (from the SLA), redacted handoff note, incident | Fix the problem itself |
| Responder | One clear message to the user | Decide routing |

Each agent can be changed, tested or scaled independently; in an enterprise the Workflow tools would
be owned by the identity, network and ITSM teams behind their own MCP servers.

## Design decisions and trade-offs

- **Deterministic workflow plans instead of free-form tool calling.** Resetting passwords and unlocking
  accounts are sensitive, so the Workflow Agent maps intents to a fixed, reviewable plan. The LLM decides
  *what* the user needs; code decides *which* tools run. Trade-off: less flexible for new request types.
- **Guardrails in code, not prompts.** Account actions only ever target the signed-in user's NetID. Requests
  for someone else's account escalate to a human.
- **Known-outage deduplication.** If monitoring shows a degraded service, the user is told it's a known
  issue and no duplicate ticket is created.
- **Graceful degradation.** If the LLM call fails, Intake falls back to rules; if a tool fails, the case
  escalates with full context instead of erroring.
- **Provider-agnostic.** `LLM_PROVIDER=openai|anthropic|mock`, `EMBEDDINGS_PROVIDER=openai|local`.
