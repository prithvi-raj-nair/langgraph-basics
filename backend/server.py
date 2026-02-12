"""FastAPI server that exposes the LangGraph agent over HTTP."""

import os
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

# Load .env from project root
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from agent import agent  # noqa: E402  (must import after env is loaded)
from tracer import TraceCollector  # noqa: E402

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    thread_id: str


class ChatResponse(BaseModel):
    reply: str
    tool_calls: Optional[List[Dict]] = None
    trace: Optional[List[Dict]] = None


@app.get("/graph")
async def graph_image():
    """Return a PNG visualization of the agent's StateGraph.

    Uses LangGraph's built-in draw_mermaid_png() which calls the Mermaid.ink
    API to render the graph as a PNG image — no extra installs needed.
    """
    png_bytes = agent.get_graph().draw_mermaid_png()
    return Response(content=png_bytes, media_type="image/png")


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    # Create a fresh trace collector for this request — it records every
    # callback event (LLM calls, tool invocations) as a structured step.
    collector = TraceCollector()
    result = agent.invoke(
        {"messages": [HumanMessage(content=req.message)]},
        config={
            "callbacks": [collector],
            # The thread_id tells the checkpointer which conversation to
            # load/save. Each unique thread_id gets its own message history.
            "configurable": {"thread_id": req.thread_id},
        },
    )

    # With the checkpointer, result["messages"] contains the ENTIRE conversation
    # history (all previous turns + this turn). We only want to extract tool calls
    # and the reply from *this* turn, so we find the last HumanMessage (the one
    # we just sent) and only look at messages after it.
    all_msgs = result["messages"]
    last_human_idx = len(all_msgs) - 1
    while last_human_idx >= 0 and not isinstance(all_msgs[last_human_idx], HumanMessage):
        last_human_idx -= 1
    new_msgs = all_msgs[last_human_idx + 1:]

    tool_calls_log = []
    final_reply = ""

    for msg in new_msgs:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls_log.append({"tool": tc["name"], "args": tc["args"]})
        if isinstance(msg, ToolMessage):
            tool_calls_log[-1]["result"] = msg.content
        if isinstance(msg, AIMessage) and not msg.tool_calls:
            final_reply = msg.content

    return ChatResponse(
        reply=final_reply,
        tool_calls=tool_calls_log if tool_calls_log else None,
        trace=collector.get_trace() or None,
    )
