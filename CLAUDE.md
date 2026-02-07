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
│   └── server.py         ← FastAPI /chat endpoint
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/              ← React chat UI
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
