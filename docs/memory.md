# Conversation Memory in LangGraph

## The problem

Right now, every `/chat` request creates a fresh invocation with only the user's latest message:

```python
result = agent.invoke(
    {"messages": [HumanMessage(content=req.message)]},  # only the new message!
)
```

And the graph is compiled without a checkpointer:

```python
agent = builder.compile()  # no checkpointer = no memory
```

So the agent starts from scratch on every request — it has zero context about previous messages.

## How LLMs "remember" things

LLMs are stateless. They don't have a memory between calls. "Memory" is achieved by sending previous messages alongside the new one. The question is: **who manages that message history?**

## Three approaches

### 1. LangGraph Checkpointer (recommended)

LangGraph has a built-in **persistence layer** via checkpointers. When you compile a graph with a checkpointer and pass a `thread_id`, LangGraph automatically saves the full graph state (including all messages) after each invocation. On the next call with the same `thread_id`, it loads the previous state and appends the new message.

```python
from langgraph.checkpoint.memory import InMemorySaver

checkpointer = InMemorySaver()
agent = builder.compile(checkpointer=checkpointer)

# Only send the NEW message — LangGraph loads the rest from the checkpoint
result = agent.invoke(
    {"messages": [HumanMessage(content="what's my name?")]},
    config={"configurable": {"thread_id": "user-123"}},
)
```

**Available checkpointer backends:**

| Checkpointer | Storage | Use case |
|---|---|---|
| `InMemorySaver` | Python dict in RAM | Development & testing (lost on restart) |
| `SqliteSaver` | SQLite file on disk | Single-server, persistent across restarts |
| `PostgresSaver` | PostgreSQL | Production, multi-server |
| `RedisSaver` | Redis | Production, high-throughput |
| `MongoDBSaver` | MongoDB | Production |

Swapping backends is a one-line change — same API, different storage.

**What else checkpointers unlock:**

- **Time travel** — replay or fork from any past checkpoint
- **Human-in-the-loop** — pause execution, let a human inspect/approve, then resume
- **Fault tolerance** — restart from the last successful step if a node fails
- **Thread isolation** — different `thread_id` = completely separate conversation

**Downsides:**

- `InMemorySaver` loses data on server restart (use `SqliteSaver` for persistence)
- Conversation history grows unbounded — eventually need trimming (see below)

### 2. Client-side history

The frontend already tracks all messages in React state. You could send the **entire conversation** to the backend with each request, and the backend reconstructs LangChain message objects from it.

```
Frontend sends: { messages: [all previous messages + new one] }
Backend builds: [HumanMessage(...), AIMessage(...), ...] from the array
```

**Pros:**

- Backend stays completely stateless — no server-side storage needed
- Simple conceptually

**Cons:**

- Tool calls are hard to reconstruct. Our agent uses tools, so the history includes `AIMessage` objects with `tool_calls` and corresponding `ToolMessage` objects. Serializing and deserializing these correctly from the client is fragile and error-prone.
- History grows unbounded on the client — every message is re-sent every time, wasting tokens.
- No time travel, no human-in-the-loop, no fault tolerance — you lose all the features LangGraph checkpointers provide.
- The client becomes the source of truth for conversation state, which is backwards for a server-side agent.

### 3. Server-side manual history (no checkpointer)

Keep a `dict` (or database) of conversations on the server, keyed by some session ID. Prepend the stored history to each new message before calling `agent.invoke()`.

```python
conversations = {}  # session_id → list of messages

history = conversations.get(session_id, [])
history.append(HumanMessage(content=req.message))
result = agent.invoke({"messages": history})
conversations[session_id] = result["messages"]
```

**Pros:**

- Full control over what goes in the history
- No extra dependency

**Cons:**

- You're reimplementing what the checkpointer already does, but worse (no time travel, no fault tolerance, no human-in-the-loop).
- You have to handle cleanup, serialization, and thread management yourself.
- Fighting the framework — if you're using LangGraph, use its built-in persistence.

## Managing long conversations

Regardless of approach, long conversations eventually hit the LLM's context window limit. Two strategies:

1. **Trimming** — Use LangChain's `trim_messages()` to keep only the most recent N messages (or N tokens). Simple and effective.
2. **Summarization** — Add a graph node that periodically summarizes older messages into a single summary message, then discards the originals. More complex but preserves more context.

For this project, trimming is sufficient. Summarization can be added later if needed.

## Decision

**Use Approach 1: LangGraph Checkpointer with `InMemorySaver`.**

It's the idiomatic solution, requires minimal code changes, and gives us room to grow (swap to `SqliteSaver` or `PostgresSaver` later, add human-in-the-loop, etc.).

See `docs/memory-plan.md` for the step-by-step implementation plan.

## References

- [LangGraph Persistence Docs](https://docs.langchain.com/oss/python/langgraph/persistence)
- [LangGraph Add Memory How-To](https://docs.langchain.com/oss/python/langgraph/add-memory)
- [LangGraph Memory Overview](https://docs.langchain.com/oss/python/langgraph/memory)
- [langgraph-checkpoint on PyPI](https://pypi.org/project/langgraph-checkpoint/)
