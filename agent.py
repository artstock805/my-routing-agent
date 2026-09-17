# -*- coding: utf-8 -*-
"""판정 → 근거 조립·답변 → 검증 → (가드레일 위반 시 재생성 → 그래도 안 되면 이관) 파이프라인.

route → answer → guard → (END | answer 재시도 | escalate)
"""
import operator
from typing import Annotated, Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from config import GUARDRAIL_RETRY
from answer import answer_with_tools
from context import build_answer_prompt
from guardrail import guardrail
from router import app as router_app
from tools import escalate_to_agent


class AgentState(TypedDict, total=False):
    question: str
    history: Annotated[list, operator.add]
    category: str
    route: str
    confidence: float
    reason: str
    action: str                 # HANDLE / ASK / ANSWER / OUT_OF_SCOPE / ESCALATE / RETRY
    tools: list                 # 호출된 도구(순서대로)
    results: dict
    answer: str
    guardrail_ok: Optional[bool]
    attempts: int


def with_history(state: AgentState) -> str:
    prior = state.get("history") or []
    return " ".join(prior + [state["question"]])


def node_route(state: AgentState) -> AgentState:
    r = router_app.invoke({"question": with_history(state)})
    return {"category": r["route"], "route": r["route"], "confidence": r["confidence"],
            "reason": r["reason"], "action": r["action"]}


def node_answer(state: AgentState) -> AgentState:
    text, results, order = answer_with_tools(with_history(state), state["route"])
    if results.get("get_order_status", {}).get("is_external_channel"):
        return {"action": "OUT_OF_SCOPE", "tools": order, "results": results,
                "answer": text, "history": [state["question"]]}
    if not results and not order:                  # 조회할 식별자가 없어 모델이 되물은 경우
        import re
        if re.search(r"\?|주시겠|알려주|말씀해", text):
            return {"action": "ASK", "tools": [], "results": {}, "answer": text,
                    "history": [state["question"]]}
    return {"tools": order, "results": results, "answer": text,
            "history": [state["question"]],
            "attempts": state.get("attempts", 0) + 1}


def node_guard(state: AgentState) -> AgentState:
    ctx = build_answer_prompt(state["question"], state["route"])
    ok = guardrail(state["answer"], state["results"], ctx)["ok"]
    return {"guardrail_ok": ok, "action": "ANSWER" if ok else "RETRY"}


def node_escalate(state: AgentState) -> AgentState:
    """이관·범위 밖 안내. 모델이 이미 답변(answer)을 만들었다면(예: 외부 채널 '쿠팡' 안내)
    그것을 보존하고 기본 문구로 덮어쓰지 않는다."""
    reason = {"ESCALATE": "분류확신도미달", "OUT_OF_SCOPE": "응대범위밖"}.get(
        state["action"], "가드레일위반")
    if not state.get("answer"):
        msg = ("해당 문의는 응대 범위 밖입니다. 담당 부서·기관(금융사)에 문의해 주셔야 "
               "확인이 가능합니다."
               if state["action"] == "OUT_OF_SCOPE"
               else escalate_to_agent(reason, {"q": state["question"]})["message"])
        state = {**state, "answer": msg}
    return {"answer": state["answer"], "guardrail_ok": state.get("guardrail_ok"),
            "reason": state.get("reason")}


def after_route(state: AgentState) -> str:
    return "answer" if state["action"] == "HANDLE" else "escalate"


def after_answer(state: AgentState) -> str:
    if state["action"] == "ASK" or state.get("answer"):
        # ASK 는 끝. OUT_OF_SCOPE(외부 채널)는 이관. 아니면 검증으로.
        return END if state["action"] == "ASK" else (
            "escalate" if state["action"] == "OUT_OF_SCOPE" else "guard")
    return "escalate"


def after_guard(state: AgentState) -> str:
    if state["guardrail_ok"]:
        return END
    return "answer" if state.get("attempts", 0) < GUARDRAIL_RETRY + 1 else "escalate"


def build_agent(checkpointer=None):
    g = StateGraph(AgentState)
    g.add_node("route", node_route)
    g.add_node("answer", node_answer)
    g.add_node("guard", node_guard)
    g.add_node("escalate", node_escalate)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, {"answer": "answer", "escalate": "escalate"})
    g.add_conditional_edges("answer", after_answer,
                            {"guard": "guard", "escalate": "escalate", END: END})
    g.add_conditional_edges("guard", after_guard,
                            {"answer": "answer", "escalate": "escalate", END: END})
    g.add_edge("escalate", END)
    return g.compile(checkpointer=checkpointer)


agent_app = build_agent()
chat_app = build_agent(checkpointer=InMemorySaver())


def customer_agent(question):
    out = agent_app.invoke({"question": question})
    if out["action"] == "RETRY":
        out["action"] = "ESCALATE"
    return {"question": question, **out}