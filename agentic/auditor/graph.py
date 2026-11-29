"""The Auditor as a LangGraph graph: ReAct loop, budget check, citation check.

    START -> agent -> tools -> agent ... -> verify -> END
                 \\-> (budget used) -> agent answers without tools -> verify
    verify: every [paper_id#n] in the answer must be a passage returned in this run, and
            a tool the request asked for (check, corpus search) must have been called;
            otherwise one reflection round goes back to the agent.

run_check stops the graph with interrupt() until a person answers (S5 pattern).
"""
from __future__ import annotations

import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from . import policy, prompts, settings
from .llm import with_tools
from .memory import Run, lessons

# Any passage id in the answer, whatever wraps it: [2311.01704#3], 【2202.02370#1】, (2202.02370#1).
# S5 trace, request 1: gpt-oss wrote 【...】 citations the bracket-only pattern did not see.
# S9 run B5: an uploaded report's passage ids (upload-xxxxxxxx#n) were cited too, unseen by the pattern.
CITATION = re.compile(r"(?<![\w.])((?:\d{4}\.\d{4,5}|upload-[0-9a-f]{8})#\w+)")
RULE_ID = re.compile(r"\b([GM][1-5])\b")


def citation_problems(run: Run, answer: str) -> list[str]:
    """Passage citations no search returned, and rule ids cited when no audit ran."""
    problems = [f"passage [{c}] was not returned by search_protocols"
                for c in CITATION.findall(answer) if c not in run.passage_ids]
    if not run.audits:   # S9 run A2: the agent named a rule "M1" and gave it a meaning of its own
        problems += [f"rule {r} was cited but audit_protocol never ran" for r in sorted(set(RULE_ID.findall(answer)))]
    return problems


# What the request asks for, and the tool that must have been called for it.
# S5 trace, request 4: the user asked for a cited fix and a check; the agent answered
# from the rules' fix hints and asked for approval in its text, calling neither tool.
REQUIREMENTS = [
    (re.compile(r"pyscf|run (?:a |the )?(?:small )?(?:pyscf )?check|run_check", re.I), "run_check",
     "The user asked for a PySCF check: call run_check now on a model system; the tool asks the "
     "person for approval itself."),
    (re.compile(r"\baudit", re.I), "audit_protocol",
     "The user asked for an audit: call audit_protocol on the report and report its findings by rule id."),
    (re.compile(r"cited fix|similar systems|what protocols|in our corpus", re.I), "search_protocols",
     "The user asked for fixes cited from the corpus: call search_protocols for the findings, "
     "then cite the passages."),
]


def missing_requirements(run: Run) -> list[str]:
    """Instructions for each tool the request asked for that the run never called."""
    called = {"run_check": bool(run.checks), "search_protocols": bool(run.searches),
              "audit_protocol": bool(run.audits)}
    return [msg for pattern, tool, msg in REQUIREMENTS if pattern.search(run.request) and not called[tool]]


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
        problems = citation_problems(run, state["messages"][-1].content or "") + missing_requirements(run)
        run.journal.add("verify", not problems, "; ".join(problems) or "citations ok")
        if problems and run.reflections < settings.budgets().get("max_reflections", 1) \
                and not policy.budget_exceeded(run):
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
