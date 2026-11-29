"""The Auditor as a LangGraph graph: ReAct loop, budget check, citation check.

    START -> agent -> tools -> agent ... -> verify -> END
                 \\-> (budget used) -> agent answers without tools -> verify
    verify: every [paper_id#n] in the answer must be a passage returned in this run;
            otherwise one reflection round goes back to the agent.

run_check stops the graph with interrupt() until a person answers (S5 pattern).
"""
from __future__ import annotations

import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from . import policy, prompts
from .llm import with_tools
from .memory import Run, lessons

CITATION = re.compile(r"\[(\d{4}\.\d{4,5}#\w+)\]")


def citation_problems(run: Run, answer: str) -> list[str]:
    """Passage citations in the answer that no search of this run returned."""
    return [f"passage [{c}] was not returned by search_protocols"
            for c in CITATION.findall(answer) if c not in run.passage_ids]


def build(run: Run, tools: list, models: list[dict]):
    """Compile the graph of one request (with a checkpointer, needed by interrupt())."""
    llm = with_tools(policy.allowed_models(run, models), tools)
    system = SystemMessage(prompts.SYSTEM.format(lessons=lessons().prompt_block()))

    def agent(state: MessagesState):
        used = policy.budget_exceeded(run)
        if used:
            reply = llm.invoke([system, *state["messages"], HumanMessage(prompts.BUDGET.format(what=used))])
            reply = AIMessage(content=reply.content or f"Budget reached ({used}).")   # no tool call past a budget
        else:
            reply = llm.invoke([system, *state["messages"]])
        run.model_calls += 1
        run.tokens += (reply.usage_metadata or {}).get("total_tokens", 0)
        return {"messages": [reply]}

    def verify(state: MessagesState):
        problems = citation_problems(run, state["messages"][-1].content or "")
        run.journal.add("verify", not problems, "; ".join(problems) or "citations ok")
        if problems and run.reflections < 1 and not policy.budget_exceeded(run):
            run.reflections += 1
            return {"messages": [HumanMessage(prompts.REFLECT.format(problems="; ".join(problems)))]}
        return {}

    def after_verify(state: MessagesState) -> str:
        return "agent" if isinstance(state["messages"][-1], HumanMessage) else END

    g = StateGraph(MessagesState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_node("verify", verify)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: "verify"})
    g.add_edge("tools", "agent")
    g.add_conditional_edges("verify", after_verify, {"agent": "agent", END: END})
    return g.compile(checkpointer=InMemorySaver())
