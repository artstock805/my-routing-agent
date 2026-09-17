# -*- coding: utf-8 -*-
import io
p = io.open("prompts.py", encoding="utf-8").read()
for key in ("CATEGORY_RULES =", "ROUTE_GUIDE =", "ANSWER_RULES =", "GRADE_RULES ="):
    i = p.find(key)
    print("=" * 30, key, "@", i)
    seg = p[i:]
    # 닫는 삼중따옴표까지
    strip = seg[seg.find('"""') + 3:]
    end = strip.find('"""')
    print(strip[:end][:4000])
    print()
