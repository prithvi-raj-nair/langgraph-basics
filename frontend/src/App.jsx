import { useState, useRef, useEffect } from "react";
import "./App.css";

const API_URL = "http://localhost:8000/chat";

/** Format a trace step's input/output for display */
function formatValue(val) {
  if (val == null) return "(none)";
  // LLM inputs are now arrays of message objects — render them clearly
  if (Array.isArray(val)) {
    return val
      .map((msg) => {
        // content can be a string or an array of content blocks (Anthropic format)
        const content =
          typeof msg.content === "string"
            ? msg.content
            : Array.isArray(msg.content)
              ? msg.content
                  .map((b) => (b.text ? b.text : `[${b.type}: ${b.name || ""}]`))
                  .join(" ")
              : "(no content)";
        let line = `[${msg.role}] ${content || "(no content)"}`;
        if (msg.tool_calls) {
          for (const tc of msg.tool_calls) {
            const args = Object.entries(tc.args)
              .map(([k, v]) => `${k}=${v}`)
              .join(", ");
            line += `\n  → tool call: ${tc.name}(${args})`;
          }
        }
        if (msg.tool_call_id) {
          line += `  (tool_call_id: ${msg.tool_call_id})`;
        }
        return line;
      })
      .join("\n");
  }
  if (typeof val === "object") return JSON.stringify(val, null, 2);
  return String(val);
}

function TracePanel({ trace }) {
  const [expanded, setExpanded] = useState({});

  function toggle(step) {
    setExpanded((prev) => ({ ...prev, [step]: !prev[step] }));
  }

  if (!trace) {
    return (
      <div className="trace-panel">
        <div className="trace-header">Execution Trace</div>
        <div className="trace-empty">Send a message to see the trace.</div>
      </div>
    );
  }

  return (
    <div className="trace-panel">
      <div className="trace-header">
        Execution Trace
        <span className="trace-count">{trace.length} steps</span>
      </div>
      <div className="trace-steps">
        {trace.map((s) => (
          <div key={s.step} className={`trace-step trace-step-${s.type}`}>
            <div className="trace-step-header" onClick={() => toggle(s.step)}>
              <span className="trace-step-num">{s.step}</span>
              <span className={`trace-badge trace-badge-${s.type}`}>
                {s.type === "llm" ? "LLM" : "Tool"}
              </span>
              <span className="trace-step-name">{s.name}</span>
              <span className="trace-step-duration">{s.duration_ms}ms</span>
              <span className="trace-chevron">
                {expanded[s.step] ? "\u25BC" : "\u25B6"}
              </span>
            </div>
            {expanded[s.step] && (
              <div className="trace-step-detail">
                <div className="trace-detail-row">
                  <span className="trace-detail-label">Input</span>
                  <pre className="trace-detail-value">
                    {formatValue(s.input)}
                  </pre>
                </div>
                <div className="trace-detail-row">
                  <span className="trace-detail-label">Output</span>
                  <pre className="trace-detail-value">
                    {formatValue(s.output)}
                  </pre>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [trace, setTrace] = useState(null);
  const [threadId, setThreadId] = useState(() => crypto.randomUUID());
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function startNewChat() {
    setThreadId(crypto.randomUUID());
    setMessages([]);
    setTrace(null);
  }

  async function sendMessage(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading) return;

    const userMsg = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);
    setTrace(null);

    try {
      const res = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, thread_id: threadId }),
      });
      const data = await res.json();

      // If the agent used tools, show that step
      if (data.tool_calls) {
        for (const tc of data.tool_calls) {
          setMessages((prev) => [
            ...prev,
            {
              role: "tool",
              content: `Called **${tc.tool}**(${Object.values(tc.args).join(", ")}) → ${tc.result}`,
            },
          ]);
        }
      }

      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: data.reply },
      ]);

      // Store the execution trace for the trace panel
      if (data.trace) {
        setTrace(data.trace);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Error: could not reach the backend." },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-layout">
      <div className="chat-container">
        <header className="chat-header">
          <h1>LangGraph Agent</h1>
          <span className="subtitle">Addition tool demo</span>
          <button className="new-chat-btn" onClick={startNewChat}>New Chat</button>
          <a href="/agent_graph" className="graph-link">View Graph</a>
        </header>

        <div className="chat-messages">
          {messages.length === 0 && (
            <div className="empty-state">
              Ask me to add two numbers!<br />
              e.g. "What is 42 + 58?"
            </div>
          )}
          {messages.map((msg, i) => (
            <div key={i} className={`msg msg-${msg.role}`}>
              <div className="msg-label">
                {msg.role === "user"
                  ? "You"
                  : msg.role === "tool"
                    ? "Tool"
                    : "Agent"}
              </div>
              <div className="msg-body">{msg.content}</div>
            </div>
          ))}
          {loading && (
            <div className="msg msg-assistant">
              <div className="msg-label">Agent</div>
              <div className="msg-body typing">Thinking...</div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form className="chat-input" onSubmit={sendMessage}>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type a message..."
            disabled={loading}
          />
          <button type="submit" disabled={loading || !input.trim()}>
            Send
          </button>
        </form>
      </div>

      <TracePanel trace={trace} />
    </div>
  );
}
