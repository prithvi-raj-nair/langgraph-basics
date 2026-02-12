import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.jsx";
import AgentGraph from "./AgentGraph.jsx";
import "./index.css";

const page = window.location.pathname;

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    {page === "/agent_graph" ? <AgentGraph /> : <App />}
  </React.StrictMode>
);
