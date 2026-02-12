"""
Custom callback handler that collects a structured execution trace.

HOW THIS WORKS
==============
LangChain fires "callback events" at every stage of agent execution — when
the LLM is called, when it responds, when a tool runs, etc. By subclassing
BaseCallbackHandler and implementing the relevant on_* methods, we can
record each event into an ordered list of trace steps.

This is the exact same mechanism that production observability tools like
LangSmith and Langfuse use under the hood. The only difference is where
the trace data ends up — they ship it to a cloud dashboard, we return it
inline with the API response.

USAGE
=====
    collector = TraceCollector()
    agent.invoke({"messages": [...]}, config={"callbacks": [collector]})
    trace = collector.get_trace()  # list of step dicts
"""

import json
import time
from typing import Any, Dict, List, Optional, Union
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import LLMResult


class TraceCollector(BaseCallbackHandler):
    """
    Collects an ordered list of trace steps during agent execution.

    Each step records:
      - step number (auto-incrementing)
      - type ("llm" or "tool")
      - name (e.g. "ChatAnthropic" or "add")
      - input / output (summarized)
      - duration_ms
    """

    def __init__(self) -> None:
        super().__init__()
        self.steps = []  # type: List[Dict[str, Any]]
        # Maps run_id -> partial step data while we wait for the _end callback
        self._pending = {}  # type: Dict[UUID, Dict[str, Any]]
        self._step_counter = 0

    # ------------------------------------------------------------------
    # LLM callbacks
    # ------------------------------------------------------------------

    @staticmethod
    def _format_messages(messages: List[Any]) -> List[Dict[str, Any]]:
        """
        Convert LangChain message objects into readable dicts for the trace.

        on_chat_model_start gives us the real message objects — HumanMessage,
        AIMessage (possibly with tool_calls), ToolMessage, etc. We format each
        one so you can see exactly what the LLM received.
        """
        formatted = []
        for msg in messages:
            entry = {"role": type(msg).__name__, "content": msg.content}
            # If the AI previously requested tool calls, include them
            if isinstance(msg, AIMessage) and msg.tool_calls:
                entry["tool_calls"] = [
                    {"name": tc["name"], "args": tc["args"]}
                    for tc in msg.tool_calls
                ]
            # ToolMessage carries the tool_call_id linking it to the request
            if isinstance(msg, ToolMessage):
                entry["tool_call_id"] = msg.tool_call_id
            formatted.append(entry)
        return formatted

    def on_chat_model_start(
        self,
        serialized: Dict[str, Any],
        messages: List[List[Any]],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """
        Called when a chat model is invoked (preferred over on_llm_start).

        Unlike on_llm_start which only gets a pre-stringified prompt,
        this callback receives the actual message objects — so we can
        show exactly what was sent to the LLM API.
        """
        # messages is a list of message lists (one per batch); we take the first
        msg_list = messages[0] if messages else []
        self._pending[run_id] = {
            "type": "llm",
            "name": serialized.get("id", ["unknown"])[-1] if serialized.get("id") else "LLM",
            "input": self._format_messages(msg_list),
            "start_time": time.time(),
        }

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Called when the LLM returns. Compute duration and record output."""
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return

        # Extract output text from the LLMResult
        output = ""
        if response.generations and response.generations[0]:
            gen = response.generations[0][0]
            text = gen.text
            # For chat models that return tool calls, the text may be empty
            # but the message object has tool_calls
            msg = getattr(gen, "message", None)
            if msg and hasattr(msg, "tool_calls") and msg.tool_calls:
                # Show each tool call with its arguments so you can see
                # exactly what the LLM decided to invoke
                parts = []
                for tc in msg.tool_calls:
                    args_str = ", ".join(
                        "{}={}".format(k, v) for k, v in tc["args"].items()
                    )
                    parts.append("{}({})".format(tc["name"], args_str))
                output = "[tool calls: {}]".format(", ".join(parts))
            elif text:
                output = text[:200]
            else:
                output = "(empty)"

        self._step_counter += 1
        self.steps.append({
            "step": self._step_counter,
            "type": "llm",
            "name": pending["name"],
            "input": pending["input"],
            "output": output,
            "duration_ms": round((time.time() - pending["start_time"]) * 1000),
        })

    # ------------------------------------------------------------------
    # Tool callbacks
    # ------------------------------------------------------------------

    def on_tool_start(
        self,
        serialized: Dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Called when a tool is invoked. Record the tool name and args."""
        self._pending[run_id] = {
            "type": "tool",
            "name": serialized.get("name", "unknown_tool"),
            "input": input_str[:200],
            "start_time": time.time(),
        }

    def on_tool_end(
        self,
        output: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Called when a tool returns. Compute duration and record result."""
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return

        self._step_counter += 1
        self.steps.append({
            "step": self._step_counter,
            "type": "tool",
            "name": pending["name"],
            "input": pending["input"],
            "output": str(output)[:200],
            "duration_ms": round((time.time() - pending["start_time"]) * 1000),
        })

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_trace(self) -> List[Dict[str, Any]]:
        """Return the collected trace steps. Call after agent.invoke() completes."""
        return self.steps
