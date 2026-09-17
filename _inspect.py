# -*- coding: utf-8 -*-
import json, io

d = json.load(io.open("data/results.json", encoding="utf-8"))["goldens"]
gs = json.load(io.open("data/goldenset.json", encoding="utf-8"))["goldens"]
gm = {x["id"]: x for x in gs}

for x in d:
    if not (x.get("tool_ok") and x.get("answer_ok")):
        cid = x["case"]
        g = gm.get(cid, {})
        print("====", cid, "|", g.get("category"), "->", x.get("pred_category"),
              "|", x.get("pred_action"), "(exp", g.get("expected_action"), ")",
              "| tool_ok", x.get("tool_ok"), "answer_ok", x.get("answer_ok"))
        print("  Q:", x.get("question"))
        print("  must:", g.get("must"), " forbid:", g.get("forbid"))
        print("  tools:", x.get("tools"), " exp_tools:", x.get("expected_tools"))
        print("  pred_cat:", x.get("pred_category"), " exp_cat:", g.get("category"))
        print("  answer:", repr(x.get("answer")))
        gr = x.get("g")
        print("  grade:", json.dumps(gr, ensure_ascii=False)[:1100] if gr else None)
        print()
