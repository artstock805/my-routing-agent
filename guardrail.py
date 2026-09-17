# -*- coding: utf-8 -*-
"""④ 검증(가드레일) — 답변 속 숫자의 출처를 역추적한다.

허용 집합 = 조회 결과 + 문서 고정값 + (한 단계 산술 유도값). 출처를 못 찾는 숫자가 있으면 위반.
추가로 '무료배송 기준 금액'을 get_shipping_policy 조회 없이 단정한 경우도 잡는다.
벌칙 없이 숫자 아닌 표현의 환각은 못 잡는다는 한계가 있어서, 종합 판정은 evaluate 가 LLM
채점기(답변 적절성)로 다시 본다.
"""
import json
import re

from context import FIXED_POLICY


def numbers_in(obj):
    """문자열/딕셔너리/리스트에서 정수들을 모두 뽑아낸다(콤마 제거 후)."""
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    return {int(m) for m in re.findall(r"\d+", text)}


def allowed_numbers(tool_results, static_context=""):
    allowed = set()
    for v in FIXED_POLICY.values():
        if isinstance(v, int):
            allowed.add(v)
        elif isinstance(v, list):
            allowed.update(x for x in v if isinstance(x, int))
    allowed |= numbers_in(static_context)
    tool_nums = set()
    for r in (tool_results or {}).values():
        tool_nums |= numbers_in(r)
    allowed |= tool_nums
    base = sorted(allowed)
    for a in base:
        for b in base:
            if a > b:
                allowed.add(a - b)
            allowed.add(a + b)
    return allowed, tool_nums


def guardrail(answer, tool_results=None, static_context="", min_check=1000):
    allowed, tool_nums = allowed_numbers(tool_results, static_context)
    found = numbers_in(answer)
    suspicious = sorted(n for n in found if n >= min_check and n not in allowed)

    violations = []
    if suspicious:
        violations.append({"type": "출처 불명 수치",
                           "detail": f"조회 결과·문서 고정값에 없는 숫자: {suspicious}"})
    if re.search(r"무료\s?배송", answer) and re.search(r"\d[\d,]*\s*원\s*(이상|부터)", answer):
        if "get_shipping_policy" not in (tool_results or {}):
            violations.append({"type": "툴 미호출 단정",
                               "detail": "무료배송 기준액을 get_shipping_policy 조회 없이 단정"})
    return {"ok": not violations, "violations": violations,
            "numbers_in_answer": sorted(found), "from_tools": sorted(tool_nums)}