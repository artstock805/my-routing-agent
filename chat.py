# -*- coding: utf-8 -*-
"""CLI 대화 — `python chat.py "문의"` """
import json
import sys

from agent import customer_agent


def main():
    q = " ".join(sys.argv[1:]) or "캔버스화 배송비 얼마예요?"
    out = customer_agent(q)
    print(f"[카테고리] {out.get('category')}  (conf={out.get('confidence'):.2f}, "
          f"action={out.get('action')})")
    print(f"[근거] {out.get('reason') or ''}")
    if out.get("tools"):
        print(f"[호출 도구] {', '.join(out['tools'])}")
    print(f"[답변] {out.get('answer','')}")
    if out.get("guardrail_ok") is not None:
        print(f"[검증] {'통과' if out['guardrail_ok'] else '점검 필요'}")
    if out.get("results"):
        print("\n[조회 결과]")
        print(json.dumps(out["results"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()