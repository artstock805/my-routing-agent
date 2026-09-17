# -*- coding: utf-8 -*-
"""근거 문서를 장 단위로 쪼개고, 카테고리에 필요한 부분만 골라 프롬프트를 조립한다.

문서 전체를 넣지 않는 이유는 두 가지. 입력이 길어 비용·지연이 늘고, 다른 카테고리의 정책이
오답을 유도한다(쇼핑몰 배송 문의에 사내 경비 한도가 섞이는 식). 카테고리의 '베이스 컨텍스트'
(사용법 + 이관 기준 + 안내 문구)만 정적으로 넣고, 실제 숫자·현황은 도구로 조회해서 붙인다.
"""
import json
import re
from pathlib import Path

from config import DOCS

DOC_PATHS = {
    "MALL": DOCS / "mall_policy.md",
    "FINANCE": DOCS / "finance_policy.md",
    "INTERNAL": DOCS / "company_policy.md",
}


def split_sections(text):
    """'## ' 헤딩 단위로 문서를 쪼갠다. 키는 장 번호(문자열), 번호가 없으면 제목 전체."""
    parts = re.split(r"^## ", text, flags=re.M)
    out = {"_header": parts[0].strip()}
    for p in parts[1:]:
        title = p.split("\n", 1)[0].strip()
        m = re.match(r"(\d+)\.", title)
        key = m.group(1) if m else title
        out[key] = "## " + p.rstrip()
    return out


# 제목 → 조회 도구에 인용될 '근거 본문' 키 매핑
TOOL_EVIDENCE = {
    "MALL": {
        "get_shipping_policy": "2",          # 배송 안내
        "get_return_policy": "3",            # 반품·교환·환불
        "get_return_status": "3",
        "get_product_detail": "4",           # 상품 안내
        "get_product_options": "4",
        "get_restock_info": "4",
        "get_order_status": "1",             # 주문 안내
    },
    "FINANCE": {
        "get_financial_product": "1",        # 가입 안내
        "get_contract_status": "3",          # 납입 규정
        "get_withdrawal_policy": "2",        # 해지·환급 규정 / 4 지급·청구
    },
    "INTERNAL": {
        "get_hr_policy": "1",                # 복무 규정
        "get_expense_policy": "2",           # 경비정산 규정
        "get_it_policy": "3",                # IT 지원 규정
    },
}

# 카테고리마다 기본으로 넣는 장: 사용법 + 안내 문구(부록 A) + 이관·범위밖 기준(부록 B)
BASE_SECTIONS = ["0", "부록 A. 상담원용 안내 문구", "부록 B. 이관·범위 밖 기준"]


def _load_all():
    secs = {}
    for cat, p in DOC_PATHS.items():
        secs[cat] = split_sections(p.read_text(encoding="utf-8"))
    return secs


SECTIONS = _load_all()


def evidence_for(category, tool_name, extra_keys=()):
    """조회 도구에 근거 본문(문서 장)으로 끼워 넣을 텍스트를 돌려준다."""
    keys = [TOOL_EVIDENCE[category].get(tool_name)] + list(extra_keys)
    secs = SECTIONS[category]
    blocks = []
    for k in keys:
        if k in secs:
            blocks.append(secs[k])
    return "\n\n".join(blocks)


def build_answer_prompt(question, category, tool_results=None):
    """답변 생성용 시스템 프롬프트. 카테고리 베이스 컨텍스트만 정적으로 넣는다."""
    from prompts import ANSWER_RULES

    secs = SECTIONS[category]
    base = [secs["_header"]] + [secs[k] for k in BASE_SECTIONS if k in secs]
    ctx = "\n\n".join(base)
    tr = json.dumps(tool_results or {}, ensure_ascii=False, indent=1)
    return (f"카테고리: {category}\n"
            f"{ANSWER_RULES}\n"
            f"===== 업무 매뉴얼 (기본) — 카테고리: {category} =====\n{ctx}\n\n"
            f"===== 조회 결과 =====\n{tr}\n")


# 가드레일이 인정하는 '문서에 박혀 있는 고정값'(기준 금액·기간 등). 도구 조회 결과와 함께 허용 집합을 만든다.
FIXED_POLICY = {
    "shipping_base": 2500, "return_full": 5000, "return_partial": 2500,
    "return_window_days": 7, "finance_min_deposit": 1000000, "meal_allowance": 8000,
    "traffic_monthly_cap": 100000, "dinner_allowance": 30000,
    "expense_deadline_days": 14, "annual_leave": 15, "annual_leave_new": 11,
    "extra_week": 40,
}