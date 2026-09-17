# -*- coding: utf-8 -*-
"""카테고리 판정 라우터. State 하나와 노드 둘로 된 그래프다.

classify 는 모델이 하는 일(판정), gate 는 정책이 정하는 일(처리/이관/범위 밖)이다.
둘을 나눠 둔 덕에 임계값만 바꿀 때 모델을 다시 부르지 않아도 된다.
"""
from typing import Literal, Optional, TypedDict

from langchain.chat_models import init_chat_model
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from common import RATE_LIMITER
from config import CONF_THRESHOLD, MODEL
from prompts import ROUTE_GUIDE

class RouterState(TypedDict, total=False):
    question: str
    route: str
    confidence: float
    reason: str
    action: str            # HANDLE / ESCALATE / OUT_OF_SCOPE
    message: Optional[str]


def gate(state: RouterState) -> RouterState:
    """① 판정 — 확신도와 응대 범위를 보고 처리/이관/범위 밖을 정한다."""
    if state["confidence"] < CONF_THRESHOLD:
        return {"action": "ESCALATE",
                "message": "정확한 확인을 위해 담당자에게 연결해 드리겠습니다."}
    if state["route"] == "OTHER":
        return {"action": "OUT_OF_SCOPE",
                "message": "해당 내용은 담당 부서·기관을 통해 문의해 주셔야 확인이 가능합니다."}
    return {"action": "HANDLE", "message": None}


def build(node=None):
    g = StateGraph(RouterState)
    g.add_node("classify", node or globals()["classify"])
    g.add_node("gate", globals()["gate"])
    g.add_edge(START, "classify")
    g.add_edge("classify", "gate")
    g.add_edge("gate", END)
    return g.compile()


class RouteDecision(BaseModel):
    route: Literal["MALL", "FINANCE", "INTERNAL", "OTHER"] = Field(
        description="문의를 배정할 카테고리. 네 값 중 하나만 사용한다.")
    confidence: float = Field(
        ge=0.0, le=1.0,
        description="판단의 확신도. 두 카테고리 사이에서 애매하면 0.5 미만으로 낮춘다.")
    reason: str = Field(
        description="그 카테고리로 판단한 근거를 한 문장으로. 고객이 원하는 결과를 기준으로 쓴다.")


_router_chain = None


def classify(state):
    global _router_chain
    if _router_chain is None:
        _router_chain = init_chat_model(
            MODEL, temperature=0, timeout=60, max_retries=5,
            rate_limiter=RATE_LIMITER
        ).with_structured_output(RouteDecision)
    d = _router_chain.invoke(
        [("system", ROUTE_GUIDE), ("human", f"고객 문의: {state['question']}")])
    return {"route": d.route, "confidence": d.confidence, "reason": d.reason}


app = build()


def route(question):
    """문의 한 줄을 라우터에 통과시킨다."""
    return app.invoke({"question": question})