# Observability in LangGraph

## How it works under the hood

LangGraph/LangChain has a built-in **callback system**. Every time something happens during agent execution (LLM called, tool invoked, etc.), events are fired. A **callback handler** receives those events and decides what to do with them.

```
Agent runs → Callback events fire → Handler records/ships them somewhere
```

## Production options

| Approach | What it is | Where traces go |
|---|---|---|
| **LangSmith** | LangChain's hosted platform (paid, free tier available) | LangSmith cloud dashboard |
| **Langfuse** | Open-source, self-hostable alternative | Self-hosted Langfuse dashboard |
| **Custom callback handler** | You write a `BaseCallbackHandler` subclass | Anywhere you want (DB, file, logging service) |

All three use the **exact same callback mechanism**. The only difference is where the trace data ends up.

## How callbacks are passed to the agent

```python
agent.invoke(
    {"messages": [...]},
    config={"callbacks": [your_handler]}
)
```

## Key callback methods

A handler extends `BaseCallbackHandler` from `langchain_core.callbacks` and implements methods like:

- `on_llm_start` — LLM was called (captures input)
- `on_llm_end` — LLM returned (captures output, token usage)
- `on_tool_start` — Tool was invoked (captures tool name, args)
- `on_tool_end` — Tool returned (captures result)

## Recommended approach for this project

Write a custom `BaseCallbackHandler` that collects a structured trace per request (which node ran, inputs, outputs, duration), store it as JSON, and expose it via an API endpoint. This is essentially what LangSmith and Langfuse do internally — just with fancier storage and a UI on top.
