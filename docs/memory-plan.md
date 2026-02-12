# Memory Implementation Plan

## Requirements

1. The agent remembers previous messages within a conversation (multi-turn memory)
2. Uses LangGraph's built-in checkpointer (`InMemorySaver` for now)
3. Each browser session gets its own conversation thread (isolated history)
4. The frontend sends a `thread_id` so the backend knows which conversation to resume
5. Existing features (tool calls, traces, graph visualization) continue to work unchanged

## How it will work

```
Browser generates thread_id (UUID) on page load
                ↓
POST /chat { message: "hi, I'm Bob", thread_id: "abc-123" }
                ↓
Backend passes thread_id to agent.invoke() via config
                ↓
LangGraph checkpointer saves state for thread "abc-123"
                ↓
POST /chat { message: "what's my name?", thread_id: "abc-123" }
                ↓
Checkpointer loads previous state → agent sees full history → "Your name is Bob!"
```

## Implementation steps

### Step 1: Update `backend/agent.py`

Add `InMemorySaver` as the checkpointer when compiling the graph.

**Current code (line 154):**
```python
agent = builder.compile()
```

**New code:**
```python
from langgraph.checkpoint.memory import InMemorySaver

checkpointer = InMemorySaver()
agent = builder.compile(checkpointer=checkpointer)
```

That's it for the agent — LangGraph handles the rest internally.

### Step 2: Update `backend/server.py`

**Changes to `ChatRequest` model:**

Add `thread_id` so the frontend can specify which conversation thread to use:
```python
class ChatRequest(BaseModel):
    message: str
    thread_id: str
```

**Changes to `agent.invoke()` call (line 56-59):**

Pass the `thread_id` inside the config's `configurable` dict. The checkpointer uses this to save/load the right conversation.

```python
# Currently:
result = agent.invoke(
    {"messages": [HumanMessage(content=req.message)]},
    config={"callbacks": [collector]},
)

# Will become:
result = agent.invoke(
    {"messages": [HumanMessage(content=req.message)]},
    config={
        "callbacks": [collector],
        "configurable": {"thread_id": req.thread_id},
    },
)
```

Note: we still only send the **new** message. The checkpointer automatically loads the previous messages for this thread and appends the new one.

**Response extraction needs updating:**

With the checkpointer, `result["messages"]` now contains the **entire conversation history** (all previous messages + the new ones from this turn). The current code walks all messages to find tool calls and the final reply, which means it would pick up tool calls from previous turns too.

Fix: only process messages that are new in this turn. We can do this by looking at just the messages after the user's latest `HumanMessage`, or by counting messages before/after.

```python
# Find where the new messages start (after the latest HumanMessage)
# The last HumanMessage is the one we just sent
all_msgs = result["messages"]
# Walk backwards to find our HumanMessage, then process everything after it
last_human_idx = len(all_msgs) - 1
while last_human_idx >= 0 and not isinstance(all_msgs[last_human_idx], HumanMessage):
    last_human_idx -= 1
new_msgs = all_msgs[last_human_idx + 1:]  # everything after our message

tool_calls_log = []
final_reply = ""
for msg in new_msgs:
    # ... same logic as before, but only over new messages
```

### Step 3: Update `frontend/src/App.jsx`

**Generate a `thread_id` on mount:**

```js
import { useState, useRef, useEffect, useMemo } from "react";

// Inside the App component:
const threadId = useMemo(() => crypto.randomUUID(), []);
```

This gives each browser tab its own conversation. Refreshing the page starts a new thread (which is fine — `InMemorySaver` loses state on server restart anyway).

**Send `thread_id` with each request:**

```js
// Currently (line 125-128):
body: JSON.stringify({ message: text }),

// Will become:
body: JSON.stringify({ message: text, thread_id: threadId }),
```

No other frontend changes needed — the chat UI already displays messages correctly.

### Step 4: Add a "New Chat" button (optional but nice)

Add a button that resets the conversation by generating a new `thread_id` and clearing the messages array. This lets the user start fresh without refreshing the page.

```js
function startNewChat() {
    setThreadId(crypto.randomUUID());
    setMessages([]);
    setTrace(null);
}
```

For this to work, `threadId` would need to be a `useState` instead of `useMemo`:

```js
const [threadId, setThreadId] = useState(() => crypto.randomUUID());
```

## Files changed

| File | Action | Summary |
|---|---|---|
| `backend/agent.py` | **Edit** | Add `InMemorySaver` checkpointer to `builder.compile()` |
| `backend/server.py` | **Edit** | Accept `thread_id` in request, pass in config, fix response extraction to only process new messages |
| `frontend/src/App.jsx` | **Edit** | Generate `thread_id`, send with requests, add "New Chat" button |

## Testing

1. Start servers with `npm run dev`
2. Open `http://localhost:5173`
3. Send "Hi, my name is Bob" — get a greeting back
4. Send "What's my name?" — agent should reply "Bob" (proves memory works)
5. Click "New Chat" (or refresh) → send "What's my name?" — agent should NOT know the name (proves thread isolation)
6. Send "What is 2 + 3?" — verify tool calls and traces still work correctly with the checkpointer
7. Check server logs for errors after each step
