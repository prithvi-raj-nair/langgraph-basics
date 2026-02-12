# Project Overview

This is a LangGraph basics project — a learning/experimentation repo for building agent workflows with LangGraph (Python).

## Stack

- **Backend**: Python 3.9, FastAPI, LangGraph, langchain-anthropic (Claude Haiku 4.5)
- **Frontend**: Vite + React 19
- **Dev runner**: `concurrently` starts both servers from root

## Project Structure

```
├── .env                  ← ANTHROPIC_API_KEY (not committed)
├── package.json          ← root: "npm run dev" starts both servers
├── backend/
│   ├── requirements.txt  ← Python dependencies
│   ├── agent.py          ← LangGraph StateGraph agent with tools
│   ├── server.py         ← FastAPI /chat and /graph endpoints
│   └── tracer.py         ← TraceCollector callback handler for observability
├── frontend/
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx       ← Chat UI with trace panel (route: /)
│       └── AgentGraph.jsx ← Graph visualization page (route: /agent_graph)
└── docs/
    ├── observability.md  ← How LangChain callbacks work
    └── obs-plan.md       ← Implementation plan for observability feature
```

## How to Run

```bash
# First time setup (installs Python + Node dependencies)
npm run setup

# Start both backend (port 8000) and frontend (port 5173)
npm run dev
```

## Instructions for Claude

- **Use Context7 MCP** to fetch up-to-date documentation when researching libraries (LangGraph, LangChain, FastAPI, etc.) before writing code.
- **Always update this CLAUDE.md** if major structural changes happen in the project (new directories, new services, changed ports, added dependencies, etc.).
- **Add helpful comments in agent code** — the user is a beginner learning LangGraph. Explain *why* things are done, not just *what* they do. Comments should teach concepts like nodes, edges, state, and tool binding.
- **Run and test the app after making changes**:
  - For UI changes: use Playwright MCP to open the app in a browser and verify visually.
  - For backend changes: hit the API directly (e.g. `curl` the `/chat` endpoint) to verify.
  - Always check server logs for errors after starting.
- **Python 3.9 constraints**: Do not use `list[dict] | None` syntax. Use `Optional[List[Dict]]` from `typing`. Use `pip3` (not `pip`) and `python3 -m uvicorn` (not `uvicorn` directly).

## Observability / Tracing

The app has a built-in execution trace system using LangChain's `BaseCallbackHandler`:

- **`backend/tracer.py`** — `TraceCollector` class that implements `on_chat_model_start`, `on_llm_end`, `on_tool_start`, `on_tool_end` to record each step with inputs, outputs, and duration.
- **`backend/server.py`** — Creates a per-request `TraceCollector`, passes it via `config={"callbacks": [collector]}`, and includes the trace in the `/chat` response.
- **Frontend** — Two-panel layout: chat on the left, trace viewer on the right. Each trace step is expandable to show full inputs/outputs. LLM steps get a blue badge, tool steps get green.
- The `/chat` response shape is: `{ reply, tool_calls, trace }` where `trace` is an array of step objects.

## Conversation Memory

The agent has multi-turn memory using LangGraph's built-in checkpointer:

- **`backend/agent.py`** — `InMemorySaver` checkpointer is passed to `builder.compile()`. This stores conversation state in RAM (resets on server restart).
- **`backend/server.py`** — The `/chat` endpoint accepts a `thread_id` field. It's passed via `config["configurable"]["thread_id"]` so the checkpointer saves/loads the right conversation. Response extraction only processes messages from the current turn (everything after the last `HumanMessage`).
- **Frontend** — Generates a `thread_id` (UUID) via `useState`, sends it with every request. A "New Chat" button resets the thread and clears messages.
- The `/chat` request shape is: `{ message, thread_id }`.

## Graph Visualization

- **`GET /graph`** — Backend endpoint that returns a PNG image of the agent's `StateGraph` using LangGraph's built-in `draw_mermaid_png()` (calls the Mermaid.ink API, no extra installs).
- **`/agent_graph`** — Frontend page that displays the PNG in a simple layout. Routing is done via `window.location.pathname` check in `main.jsx` (no router library).
- The chat page header has a "View Graph" link; the graph page has a "Back to chat" link.
