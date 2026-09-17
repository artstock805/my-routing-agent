# -*- coding: utf-8 -*-
"""남은 실패 3건의 채점 사유를 재생성한다 (results.json은 g키를 저장하지 않으므로)."""
import json, io

d = json.load(io.open("data/results.json", encoding="utf-8"))["goldens"]
gs = {x["id"]: x for x in json.load(io.open("data/goldenset.json", encoding="utf-8"))["goldens"]}

def _dump_result(results, targets):
    out = []
    for x in results["goldens"]:
        if x["case"] in targets:
            r = x
            g = gs.get(x["case"], {})
            out.append((x["case"], g, r))
    return out

import sys
if __name__ == "__main__":
    targets = ["F02", "O02", "O03"]
    for cid, g, r in _dump_result(d, targets):
        print("====", cid)
        print("  Q      :", g.get("question"))
        print("  category:", g.get("category"), "->", r.get("pred_category"),
              "| expected", g.get("expected_action"), "->", r.get("pred_action"))
        print("  tools  :", r.get("tools"), "| exp:", g.get("expected_tools"))
        print("  ans    :", repr(r.get("answer")))
        print("  must   :", g.get("must"), "forbid:", g.get("forbid"))
        print()
