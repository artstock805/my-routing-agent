# -*- coding: utf-8 -*-
"""답변 생성. 모델이 스스로 근거 조회 도구를 골라 부르는 그래프다.

agent 노드가 도구를 요청하면 tools 노드로 갔다가 다시 agent 로 돌아온다.
돌아오는 화살표가 곧 루프이고, 상한은 recursion_limit 으로 건다.
"""
import json
from typing import Annotated, TypedDict

from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from common import RATE_LIMITER
from config import ANSWER_MODEL, MAX_TOOL_TURNS
from context import build_answer_prompt
from tools import TOOLS

LC_TOOLS = [tool(fn) for fn in TOOLS.values()]

llm_t = init_chat_model(ANSWER_MODEL, temperature=0,
                        timeout=120, max_retries=5,
                        rate_limiter=RATE_LIMITER,
                        max_output_tokens=2048).bind_tools(LC_TOOLS)


def as_text(content):
    """ChatGoogleGenerativeAI 는 텍스트를 [{'type':'text','text':...}] 로 돌려준다."""
    if isinstance(content, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part)
                       for part in content)
    return content


class ToolState(TypedDict, total=False):
    messages: Annotated[list, add_messages]


def agent(state: ToolState) -> ToolState:
    return {"messages": [llm_t.invoke(state["messages"])]}


def build_tool_graph():
    g = StateGraph(ToolState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(LC_TOOLS))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    return g.compile()


tool_app = build_tool_graph()


def answer_with_tools(question, category, max_turns=MAX_TOOL_TURNS):
    """그래프를 한 바퀴 돌려 (답변, 호출된 도구 결과) 를 돌려준다."""
    init = {"messages": [("system", build_answer_prompt(question, category)),
                         ("human", question)]}
    try:
        out = tool_app.invoke(init, {"recursion_limit": 2 * max_turns + 1})
    except GraphRecursionError:
        return "정확한 확인을 위해 담당자에게 연결해 드리겠습니다.", {}, []
    used = {}
    order = []
    for m in out["messages"]:
        if getattr(m, "name", None) in TOOLS:
            order.append(m.name)
            try:
                used[m.name] = json.loads(m.content)
            except json.JSONDecodeError:
                used[m.name] = m.content
    return as_text(out["messages"][-1].content), used, order