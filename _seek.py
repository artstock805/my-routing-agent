# -*- coding: utf-8 -*-
import io

p = io.open("prompts.py", encoding="utf-8").read()

print("=== [예시] 블록 (ROUTE_GUIDE) ===")
i = p.find("[예시]")
print(p[i : i + 420])
print()
print("=== ANSWER_RULES INTERNAL 블록 ===")
j = p.find("INTERNAL  :", p.find("ANSWER_RULES"))
print(p[j - 600 : j + 500])
