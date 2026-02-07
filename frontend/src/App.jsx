import { useState, useRef, useEffect } from "react";
import "./App.css";

const API_URL = "http://localhost:8000/chat";

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendMessage(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading) return;

    const userMsg = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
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
    <div className="chat-container">
      <header className="chat-header">
        <h1>LangGraph Agent</h1>
        <span className="subtitle">Addition tool demo</span>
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
  );
}
