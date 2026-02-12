import "./AgentGraph.css";

const GRAPH_URL = "http://localhost:8000/graph";

export default function AgentGraph() {
  return (
    <div className="graph-page">
      <header className="graph-header">
        <h1>Agent Graph</h1>
        <a href="/" className="graph-back-link">
          &larr; Back to chat
        </a>
      </header>
      <div className="graph-body">
        <img src={GRAPH_URL} alt="Agent state graph" className="graph-img" />
      </div>
    </div>
  );
}
