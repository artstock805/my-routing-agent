# -*- coding: utf-8 -*-
"""데모 화면 — `streamlit run app.py`

문의를 넣으면 ① 카테고리 판정 → ② 근거 조회 도구 → ③ 답변 → ④ 검증 결과까지 한 눈에 보여준다.
"""
import json

import streamlit as st

from agent import customer_agent
from config import DATA

st.set_page_config(page_title="라우팅 에이전트 데모", page_icon="🔀", layout="wide")

st.title("🔀 라우팅 에이전트 데모")
st.caption("입력 하나 → ① 카테고리 판정 → ② 카테고리별 근거 조회 → ③ 근거만으로 답변 → ④ 검증 → 모르면 이관")

EXAMPLES = [
    "캔버스화 배송비 얼마예요?",
    "주문번호 O-1001 언제 출고되나요?",
    "후드티 언제 재입고 되나요?",
    "반품 신청한 R-3001 상태 어때요?",
    "다올 정기예금 중도해지하면 이자 얼마나 깎이나요?",
    "C-1002 계좌 해지하면 얼마 받아요?",
    "ISA C-3001 4년 지났는데 돈 빼도 한도 복원되나요?",
    "사번 E-1001 연차 며칠 남았나요?",
    "회식비 정산 기준 알려주세요",
    "입사했는데 노트북 언제 받아요?",
    "모두몰 오프라인 매장 어디 있어요?",
    "O-2002 배송 언제 도착하나요?",
]


@st.cache_data
def load_goldens():
    return json.loads((DATA / "goldenset.json").read_text(encoding="utf-8"))["goldens"]


with st.sidebar:
    st.header("예시 문의")
    sel = st.selectbox("평가셋 예시를 고르거나 직접 입력하세요", [""] + EXAMPLES)
    q = st.text_input("문의 입력", value=sel if sel else "")
    run = st.button("🚀 실행", type="primary")
    st.divider()
    st.caption("①~④ 구조가 모두 보이도록 답변·근거·검증을 함께 표시합니다.")

if run and q.strip():
    with st.spinner("판정 → 근거 조회 → 답변 …"):
        out = customer_agent(q.strip())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("카테고리", out.get("category") or "-")
    c2.metric("확신도", f"{out.get('confidence', 0):.2f}")
    c3.metric("행동", out.get("action") or "-")
    c4.metric("검증", "✅" if out.get("guardrail_ok") else "⚙️")

    if out.get("reason"):
        st.write(f"**판정 근거**: {out['reason']}")

    st.subheader("답변")
    st.info(out.get("answer") or "-")

    if out.get("tools"):
        st.subheader("호출한 근거 조회 도구")
        st.write(", ".join(out["tools"]))
        with st.expander("조회 결과 속 근거 문서 본문", expanded=False):
            for name, res in (out.get("results") or {}).items():
                st.markdown(f"**`{name}`**")
                body = res.get("evidence") or json.dumps(
                    {k: v for k, v in res.items() if k != "evidence"},
                    ensure_ascii=False, indent=1)
                st.code(body, language="text")

    if out.get("guardrail_ok") is False:
        st.warning("검증에서 출처 불명 수치가 발견되어 재생성을 거쳤습니다.")

    st.divider()
    with st.expander("파이프라인 상태 (JSON)"):
        st.json({k: v for k, v in out.items()
                 if k in ("question", "category", "route", "confidence", "action",
                          "tools", "guardrail_ok", "answer", "reason")})

elif run:
    st.warning("문의 내용을 입력해 주세요.")