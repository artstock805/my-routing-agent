# -*- coding: utf-8 -*-
"""남은 실패 3건만 재실행 → 채점 사유(must/forbid 충족 여부·grade.reason)를 출력한다."""
import io, json
from agent import customer_agent

GOLD = json.load(io.open("data/goldenset.json", encoding="utf-8"))["goldens"]
byid = {g["id"]: g for g in GOLD}
targets = ["F02", "O03"]  # O02는 tools를 재호출하는 대신 기존 답변으로 사유만 채점

from evaluate import grade_answer

for cid in targets:
    c = byid[cid]
    out = customer_agent(c["question"])
    g = grade_answer(out["answer"], c)
    print("==================================================", cid)
    print("Q:", c["question"])
    print("category exp/act:", out["category"], "/", out["action"],
          "(exp", c["expected_action"], ")")
    print("tools:", sorted(out["tools"] or []), "exp", sorted(c.get("expected_tools") or []))
    print("answer:", out["answer"])
    print("-- grade --")
    for m in g.must:
        print(f"  must[{m.fact}] ok={m.ok} note={m.note}")
    for f in g.forbid:
        print(f"  forbid[{f.fact}] ok={f.ok} note={f.note}")
    print("  action_ok:", g.action_ok, "| overall:", g.overall_ok, "| reason:", g.reason)
    print()
