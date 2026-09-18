# -*- coding: utf-8 -*-
"""대화형 채팅 UI — `streamlit run app.py`

한 번의 실행으로 그래프를 플레이(pipeline)한다. 같은 스레드(thread_id)에 대화 이력이
쌓이므로 후속 질문("주문 O-1001 언제 와요?" → "매장 픽업도 되나요?")도 앞 문맥을 이어받는다.
"""
import json
import uuid

import streamlit as st

from agent import chat_app        # checkpointer(스레드별 이력)가 붙은 대화용 그래프

st.set_page_config(page_title="모두몰 응대 에이전트", page_icon="🤖", layout="wide")

EXAMPLES = [
    "캔버스화 배송비 얼마예요?",
    "주문번호 O-1001 언제 출고되나요?",
    "후드티 언제 재입고 되나요?",
    "반품 신청한 R-3001 상태 어때요?",
    "다올 정기예금 중도해지하면 이자 얼마나 깎이나요?",
    "C-1002 계좌 해지하면 얼마 받아요?",
    "카드 분실신고는 어떻게 하나요? 지점 말고 전화로 되나요?",
]

# ── 세션 초기화 ─────────────────────────────────────
if "thread" not in st.session_state:
    st.session_state.thread = str(uuid.uuid4())   # 이 채팅창의 대화 스레드
if "messages" not in st.session_state:
    st.session_state.messages = []                # 화면에 그릴 대화 목록
    st.session_state.meta = [None]                # 턴별 라우터·도구 메타 (사용자 입력과 1:1 대응)

# ── 사이드바 ────────────────────────────────────────
with st.sidebar:
    st.header("예시 문의")
    for ex in EXAMPLES:
        if st.button(ex, key=f"ex_{ex}"):
            st.session_state.pending = ex
    st.divider()
    if st.button("🔄 새 대화", use_container_width=True):
        st.session_state.thread = str(uuid.uuid4())
        st.session_state.messages = []
        st.session_state.meta = [None]
        st.rerun()
    with st.expander("파이프라인 보기"):
        st.code("문의 → 분류 → 근거조회 → 답변 → 검증 → (실패 시 재시도/이관)")

# ── 기존 메시지 그리기 ──────────────────────────────
for m, meta in zip(st.session_state.messages, st.session_state.meta):
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m["role"] == "assistant" and meta:
            cols = st.columns(3)
            cols[0].metric("카테고리", meta.get("route") or "-")
            cols[1].metric("행동", meta.get("action") or "-")
            cols[2].metric("확신도", f'{meta.get("confidence", 0):.2f}')
            with st.expander("조회 근거 (tools · results)", expanded=False):
                st.write("호출 도구:", ", ".join(meta.get("tools") or []) or "없음")
                st.json(meta.get("results") or {})

# ── 입력 ────────────────────────────────────────────
pending = st.session_state.pop("pending", None)


def submit():
    st.session_state.q = st.session_state.input_box

prompt = st.chat_input("궁금한 점을 물어보세요", key="input_box", on_submit=submit)
if pending:
    prompt = pending

if prompt and prompt.strip():
    st.session_state.messages.append({"role": "user", "content": prompt.strip()})
    st.session_state.meta.append(None)
    with st.chat_message("user"):
        st.markdown(prompt.strip())

    with st.chat_message("assistant"):
        with st.spinner("판정 → 근거 조회 → 답변 …"):
            out = chat_app.invoke(
                {"question": prompt.strip(),
                 "experience": "고객 문의에 근거 조회 후 답변하라"},
                config={"configurable": {"thread_id": st.session_state.thread}})
        st.markdown(out.get("answer") or "-")
        cols = st.columns(3)
        cols[0].metric("카테고리", out.get("route") or "-")
        cols[1].metric("행동", out.get("action") or "-")
        cols[2].metric("확신도", f'{out.get("confidence", 0):.2f}')
        with st.expander("조회 근거 (tools · results)", expanded=False):
            st.write("호출 도구:", ", ".join(out.get("tools") or []) or "없음")
            st.json(out.get("results") or {})
        meta = {"route": out.get("route"), "action": out.get("action"),
                "confidence": out.get("confidence"),
                "tools": out.get("tools"), "results": out.get("results")}
        st.session_state.messages.append({"role": "assistant", "content": out.get("answer")})
        st.session_state.meta.append(meta)
