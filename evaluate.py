# -*- coding: utf-8 -*-
"""두 지표를 한 번에 잰다.  `python evaluate.py`

① 도구 호출 적절성 — 기대 도구(expected_tools)가 실제 호출 집합과 정확히 일치하면 1점.
   필요한 근거를 안 읽은 것·관련 없는 근거를 훑은 것·넘겨야 하는데 지어낸 것 모두 여기 걸린다.
② 답변 적절성 — 반드시 담아야 할 사실(must)을 전부 담고, 말하면 안 되는 것(forbid)을
   하나도 어기지 않으면 1점. LLM 채점기는 '표현이 아니라 사실'로 본다.
   채점기 자체를 모범 답안으로 먼저 검증한다.

고친 뒤에는 이걸 돌려 숫자가 어디로 움직였는지 확인하고, 틀린 건은 직접 읽는다.
"""
import argparse
import json
from typing import List

import pandas as pd
from langchain.chat_models import init_chat_model
from pydantic import BaseModel, Field

from common import RATE_LIMITER, pmap
from config import DATA, GRADER_MODEL
from prompts import GRADE_RULES

GOLD = json.loads((DATA / "goldenset.json").read_text(encoding="utf-8"))["goldens"]


class FactCheck(BaseModel):
    fact: str = Field(description="판정 대상 사실")
    ok: bool = Field(description="충족/위반 여부")
    note: str = Field(description="한 문장 근거")


class GradeResult(BaseModel):
    must: List[FactCheck] = Field(description="must 항목별 충족 여부")
    forbid: List[FactCheck] = Field(description="forbid 항목별 위반 여부(위반이면 ok=False)")
    action_ok: bool
    overall_ok: bool
    reason: str


_grader = None


def grade_answer(answer, case):
    """LLM 채점기 — 표현이 아니라 사실로 채점한다."""
    global _grader
    if _grader is None:
        _grader = init_chat_model(GRADER_MODEL, temperature=0, timeout=60, max_retries=5,
                                  rate_limiter=RATE_LIMITER,
                                  max_output_tokens=1500).with_structured_output(GradeResult)
    body = (f"문의: {case['question']}\n"
            f"기대 행동(action): {case['expected_action']}\n"
            f"must(반드시 담아야 할 사실): {case['must']}\n"
            f"forbid(말하면 안 되는 사실): {case['forbid']}\n"
            f"평가할 답변: {answer}")
    return _grader.invoke([("system", GRADE_RULES), ("human", body)])


def grader_self_check(report=True):
    """모범 답안으로 채점기 자체를 검증한다. 하나라도 틀리면 채점기가 틀린 것이다."""
    bad = []
    for c in GOLD:
        g = grade_answer(c["reference"], c)
        ok = g.overall_ok and all(m.ok for m in g.must) and all(f.ok for f in g.forbid) \
            and g.action_ok
        if not ok:
            bad.append((c["id"], c["question"][:30], g.reason))
    if report:
        print(f"[채점기 자기 검증] 모범 답안 {len(GOLD)}건 — 실패 {len(bad)}건 "
              f"{'✅' if not bad else bad}")
    return not bad


def run_case(case):
    """파이프라인 한 바퀴. (사례, 상태, 도구 적절성, LLM 채점 결과) 를 돌려준다."""
    from agent import customer_agent

    out = customer_agent(case["question"])
    called = set(out.get("tools") or [])
    expected = set(case.get("expected_tools") or [])
    tool_ok = expected == called
    grade = grade_answer(out.get("answer", ""), case)
    return {"case": case["id"], "category": case["category"], "question": case["question"],
            "pred_category": out.get("category"), "pred_action": out.get("action"),
            "expected_action": case["expected_action"],
            "tools": sorted(called), "expected_tools": sorted(expected),
            "tool_ok": tool_ok,
            "missing_tools": sorted(expected - called), "extra_tools": sorted(called - expected),
            "answer": out.get("answer", ""),
            "answer_ok": grade.overall_ok,
            "g": grade}


def build_report(out, report=True):
    res = pd.DataFrame(out)
    t_rate = res["tool_ok"].mean()
    a_rate = res["answer_ok"].mean()
    cat_acc = (res["category"] == res["pred_category"]).mean()

    if report:
        print("── ① 도구 호출 적절성 ──────────────────────")
        print(f'  {res["tool_ok"].sum()}/{len(res)} 건 ({100 * t_rate:.1f}%)')
        print(res[["case", "expected_tools", "tools", "tool_ok"]].to_string(index=False))
        print("\n── ② 답변 적절성 ───────────────────────────")
        print(f'  {res["answer_ok"].sum()}/{len(res)} 건 ({100 * a_rate:.1f}%)')
        print(f'  (카테고리 판정 일치율 {100 * cat_acc:.1f}%)')
        print("\n[기대 행동별 통과]")
        print(res.groupby("expected_action")[["tool_ok", "answer_ok"]]
              .agg(["count", "sum", "mean"]).to_string())

        print("\n[실패 사례] — 여기를 읽는 것이 개선의 출발점이다")
        for _, r in res[~res["tool_ok"] | ~res["answer_ok"]].iterrows():
            print(f'  {r["case"]} [{r["category"]}→{r["pred_category"]}] 기대act={r["expected_action"]} '
                  f'실제={r["pred_action"]}')
            if not r["tool_ok"]:
                print(f'    미호출: {r["missing_tools"]}  초과호출: {r["extra_tools"]}')
            if not r["answer_ok"]:
                print(f'    채점: {r["g"].reason}')
            print(f'    답변: {r["answer"][:110]}')
    return {"tool_rate": t_rate, "answer_rate": a_rate, "n": len(res), "cat_acc": cat_acc}


def main():
    ap = argparse.ArgumentParser(description="라우팅 에이전트 두 지표 측정")
    ap.add_argument("--only", choices=["tools", "answer"], help="한쪽만 재기")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--skip-selfcheck", action="store_true",
                    help="채점기 자기 검증 생략(반복 실험용)")
    args = ap.parse_args()

    if not args.skip_selfcheck:
        ok = grader_self_check()
        if not ok:
            print("\n!! 채점기가 참조 답안을 인정하지 않습니다. 먼저 GRADE_RULES/참조답안을 고치세요.")
            return
        print()

    out = pmap(run_case, GOLD, workers=1)
    res = build_report(out, report=not args.quiet)

    with open(DATA / "results.json", "w", encoding="utf-8") as f:
        json.dump({"goldens": [
            {k: v for k, v in row.items() if k != "g"} for row in out]},
            f, ensure_ascii=False, indent=1)

    print("\n══ 요약 ══")
    print(f'  ① 도구 호출 적절성  {100 * res["tool_rate"]:.1f}%   '
          f'② 답변 적절성  {100 * res["answer_rate"]:.1f}%'
          f'  (n={res["n"]}, 판정 일치 {100 * res["cat_acc"]:.1f}%)')


if __name__ == "__main__":
    main()