# -*- coding: utf-8 -*-
"""남은 실패 F02·O02·O03 을 재실행하고 채점 사유(must/forbid 충족 여부)를 직접 출력한다."""
import io, json
from agent import customer_agent
from evaluate import grade_answer

G = {g["id"]: g for g in json.load(io.open("data/goldenset.json", encoding="utf-8"))["goldens"]}

for cid in ["F02", "O02", "O03"]:
    case = G[cid]
    out = customer_agent(case["question"])
    called = set(out.get("tools") or [])
    exp = set(case.get("expected_tools") or [])
    g = grade_answer(out.get("answer", ""), case)
    print("════", cid, "|", case["category"], "→", out.get("category"),
          "|", out.get("action"), "(exp", case["expected_action"], ")")
    print("  Q:", case["question"])
    print("  tools:", sorted(called), "/ exp", sorted(exp), " ok=", exp == called)
    print("  answer:", out.get("answer"))
    print("  must  :", case.get("must"), " forbid:", case.get("forbid"))
    print("  answer_ok:", g.overall_ok, " action_ok:", g.action_ok)
    if getattr(g, "must", None):
        for m in g.must:
            print(f"    must[{m.fact}] ok={m.ok} note={m.note}")
    if getattr(g, "forbid", None):
        for f in g.forbid:
            print(f"    forbid[{f.fact}] ok={f.ok} note={f.note}")
    print("  reason:", getattr(g, "reason", None))
    print()
