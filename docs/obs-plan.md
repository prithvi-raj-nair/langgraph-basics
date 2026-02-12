# Observability Implementation Plan

## Requirements

1. Record a structured execution trace every time the agent handles a request
2. The trace captures each step: which callback fired, inputs, outputs, and duration
3. The trace is returned inline with the `/chat` API response so there's no ambiguity about which trace belongs to which request
4. The trace is displayed in the frontend UI in a panel next to the chat
5. Uses LangChain's `BaseCallbackHandler` — the same mechanism that production tools like LangSmith and Langfuse use

## What a trace looks like

Each `/chat` response will include a `trace` array:

```json
{
  "reply": "The answer is 100.",
  "tool_calls": [{"tool": "add", "args": {"a": 42, "b": 58}, "result": "100.0"}],
  "trace": [
    {
      "step": 1,
      "type": "llm",
      "name": "ChatAnthropic",
      "input": "What is 42 + 58?",
      "output": "[tool call: add(a=42, b=58)]",
      "duration_ms": 520
    },
    {
      "step": 2,
      "type": "tool",
      "name": "add",
      "input": {"a": 42, "b": 58},
      "output": "100.0",
      "duration_ms": 1
    },
    {
      "step": 3,
      "type": "llm",
      "name": "ChatAnthropic",
      "input": "(full conversation with tool result)",
      "output": "The answer is 100.",
      "duration_ms": 310
    }
  ]
}
```

## Implementation steps

### Step 1: Create `backend/tracer.py`

New file with a `TraceCollector` class that extends `BaseCallbackHandler`.

**Callback methods to implement:**

- `on_llm_start(serialized, prompts, run_id, **kwargs)` — record LLM call start time and input
- `on_llm_end(response, run_id, **kwargs)` — record LLM output, compute duration, detect tool calls in output
- `on_tool_start(serialized, input_str, run_id, **kwargs)` — record tool name, args, start time
- `on_tool_end(output, run_id, **kwargs)` — record tool result, compute duration

**Internal state:**

- `self.steps: list` — the ordered list of trace step dicts
- `self._pending: dict` — maps `run_id` to in-progress step data (start time, partial info), moved to `self.steps` on the corresponding `_end` callback
- `self._step_counter: int` — auto-incrementing step number

**Public method:**

- `get_trace() -> list[dict]` — returns `self.steps`, called after `agent.invoke()` completes

**Key details from LangChain callback API:**
- `run_id` is a `UUID` — use it as key in `_pending` dict to match start/end pairs
- `on_llm_start` receives `prompts` (list of strings) or `messages` in kwargs
- `on_llm_end` receives a `LLMResult` object with `.generations` and optionally `.llm_output`
- `on_tool_start` receives `input_str` (string repr of args) and `serialized` dict with tool `name`
- `on_tool_end` receives `output` (string)
- All methods receive `**kwargs` — we must accept them for forward compatibility

**Python 3.9 note:** Use `Optional[List[Dict]]` from `typing`, not `list[dict] | None`.

### Step 2: Update `backend/server.py`

**Changes to the `/chat` endpoint (line 37-57):**

1. Import `TraceCollector` from `tracer`
2. Create a new `TraceCollector()` instance per request
3. Pass it to `agent.invoke()` via `config={"callbacks": [collector]}`
4. After invoke, call `collector.get_trace()` and include it in the response

**Changes to `ChatResponse` model (line 32-34):**

Add a `trace` field:
```python
class ChatResponse(BaseModel):
    reply: str
    tool_calls: Optional[List[Dict]] = None
    trace: Optional[List[Dict]] = None
```

**Current code reference — the invoke call on line 39:**
```python
# Currently:
result = agent.invoke({"messages": [HumanMessage(content=req.message)]})

# Will become:
collector = TraceCollector()
result = agent.invoke(
    {"messages": [HumanMessage(content=req.message)]},
    config={"callbacks": [collector]}
)
trace = collector.get_trace()
```

### Step 3: Update `frontend/src/App.jsx`

**Layout change:**

Switch from a single centered column to a two-panel layout:
- Left panel: chat (existing, currently max-width 640px in `.chat-container`)
- Right panel: trace viewer (new)

**State changes:**

Add a `trace` state variable alongside existing `messages`, `input`, `loading`:
```js
const [trace, setTrace] = useState(null);
```

In `sendMessage()` (line 26-58), after receiving the response, store `data.trace`:
```js
setTrace(data.trace);
```

The trace panel resets on each new request, so you always see the trace for the latest response.

**Trace panel component:**

A simple ordered list of trace steps showing:
- Step number
- Type (LLM or Tool) with a label/badge
- Name (e.g. "ChatAnthropic" or "add")
- Duration in ms
- Collapsible input/output (so it doesn't overwhelm the screen)

### Step 4: Update `frontend/src/App.css`

**Layout changes:**

- Remove `max-width: 640px` from `.chat-container`, replace with a two-column grid or flex layout
- Left column: chat (flex: 1, or ~60% width)
- Right column: trace panel (~40% width)
- Trace panel has its own scroll, dark background, monospace text
- Trace steps styled as a vertical timeline/list with step numbers
- LLM steps and Tool steps get different accent colors (similar to how chat already has `.msg-tool` with green)

## Files changed

| File | Action | Summary |
|---|---|---|
| `backend/tracer.py` | **Create** | `TraceCollector(BaseCallbackHandler)` class |
| `backend/server.py` | **Edit** | Import tracer, create per-request collector, add `trace` to response |
| `frontend/src/App.jsx` | **Edit** | Add trace state, two-panel layout, trace viewer component |
| `frontend/src/App.css` | **Edit** | Two-column layout, trace panel styles |

## Testing

1. Start servers with `npm run dev`
2. Use Playwright to open `http://localhost:5173`
3. Send "What is 42 + 58?"
4. Verify: chat works as before AND trace panel shows 3 steps (LLM → Tool → LLM) with durations
5. Send another message — verify trace panel updates to show the new trace (not the old one)
6. Send a message that doesn't need a tool (e.g. "Hello") — verify trace shows just 1 LLM step
