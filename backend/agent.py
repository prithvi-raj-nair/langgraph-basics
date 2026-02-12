"""
LangGraph agent with a single tool loop.

HOW THIS AGENT WORKS (read this first!)
========================================
LangGraph models an agent as a **graph** of nodes connected by edges.
Each node is a Python function that reads and updates a shared "state" dict.
Edges define which node runs next. Some edges are **conditional** — they
pick the next node based on what's in the state (e.g. "did the LLM want
to call a tool?").

Our graph has only two nodes and looks like this:

  START → llm_call ─┬─(has tool_calls)───→ tool_node ──→ llm_call  (loop!)
                     └─(no tool_calls)────→ END

1. The user's message enters at START and goes to `llm_call`.
2. `llm_call` sends the conversation to Claude. Claude may either:
   a. Return a tool call (e.g. "call add(2, 3)") → we route to `tool_node`.
   b. Return a plain text reply → we route to END (done).
3. `tool_node` executes the requested tool and appends the result to state.
4. Control loops back to `llm_call` so Claude can see the tool result and
   decide what to do next (call another tool or give a final answer).

This loop is the core pattern behind every LangGraph agent — even complex
ones with many tools are just bigger versions of this same idea.
"""

from typing import Literal

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.checkpoint.memory import InMemorySaver


# =============================================================================
# TOOLS
# =============================================================================
# A "tool" is a plain Python function that the LLM can choose to call.
# The @tool decorator converts it into a format LangChain/LangGraph understands.
# The docstring becomes the tool's description — this is what the LLM reads
# to decide *when* to use the tool, so make it clear and descriptive.

@tool
def add(a: float, b: float) -> float:
    """Add two numbers together and return the result."""
    return a + b


# We keep a list of all tools and a name→tool lookup dict.
# The list is passed to the LLM so it knows what tools exist.
# The dict is used by tool_node to find the right function to call.
TOOLS = [add]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


# =============================================================================
# LLM SETUP
# =============================================================================
# ChatAnthropic is the LangChain wrapper around Claude.
# .bind_tools(TOOLS) tells the LLM about our available tools. After binding,
# whenever we call the LLM, it can choose to return tool_calls in its response
# instead of (or in addition to) plain text.

llm = ChatAnthropic(model="claude-haiku-4-5-20251001")
llm_with_tools = llm.bind_tools(TOOLS)


# =============================================================================
# NODES (the functions that make up the graph)
# =============================================================================
# In LangGraph, a "node" is just a function that:
#   - Receives the current state (a dict with a "messages" list)
#   - Returns updates to that state (e.g. new messages to append)
#
# MessagesState is a built-in state type with a single key: "messages".
# When you return {"messages": [...]}, LangGraph *appends* those messages
# to the existing list (it doesn't replace it).

def llm_call(state: MessagesState):
    """
    NODE 1: Call the LLM with the full conversation so far.

    The LLM sees all previous messages (user messages, tool results, etc.)
    and decides what to do next. Its response is appended to the state.
    The response may contain tool_calls if the LLM wants to use a tool.
    """
    return {"messages": [llm_with_tools.invoke(state["messages"])]}


def tool_node(state: MessagesState):
    """
    NODE 2: Execute the tool(s) the LLM just requested.

    We look at the last message (which came from the LLM) and run each
    tool call it contains. The results are wrapped in ToolMessage objects
    so the LLM can read them in the next loop iteration.

    The tool_call_id links each result back to the specific call that
    requested it — this is required by the LangChain message protocol.
    """
    results = []
    for tc in state["messages"][-1].tool_calls:
        # Look up the tool function by name and invoke it with the LLM's args
        observation = TOOLS_BY_NAME[tc["name"]].invoke(tc["args"])
        results.append(
            ToolMessage(content=str(observation), tool_call_id=tc["id"])
        )
    return {"messages": results}


# =============================================================================
# ROUTING (conditional edge logic)
# =============================================================================
# This function is used as a "conditional edge" — LangGraph calls it after
# llm_call to decide which node to go to next.
# It returns the NAME of the next node (as a string).

def should_continue(state: MessagesState) -> Literal["tool_node", "__end__"]:
    """
    If the LLM's last message contains tool_calls → go to tool_node.
    Otherwise → go to END (the conversation is complete).
    """
    if state["messages"][-1].tool_calls:
        return "tool_node"
    return END


# =============================================================================
# BUILD THE GRAPH
# =============================================================================
# This is where we wire everything together:
# 1. Create a StateGraph that uses MessagesState (a list of messages).
# 2. Register our two node functions.
# 3. Connect them with edges:
#    - START → llm_call                       (always start with the LLM)
#    - llm_call → should_continue → ...       (conditional: tool_node or END)
#    - tool_node → llm_call                   (after running tools, ask the LLM again)
# 4. .compile() turns the graph into a runnable object we can call with .invoke().

builder = StateGraph(MessagesState)

# Step 1: Add nodes
builder.add_node("llm_call", llm_call)
builder.add_node("tool_node", tool_node)

# Step 2: Add edges
builder.add_edge(START, "llm_call")
builder.add_conditional_edges("llm_call", should_continue, ["tool_node", END])
builder.add_edge("tool_node", "llm_call")  # loop back after tool execution

# Step 3: Compile into a runnable agent
# The checkpointer gives the agent "memory" — it saves the conversation state
# for each thread_id so the agent can recall previous messages when the same
# thread continues. InMemorySaver stores everything in RAM (resets on restart).
checkpointer = InMemorySaver()
agent = builder.compile(checkpointer=checkpointer)
