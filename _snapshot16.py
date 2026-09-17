# -*- coding: utf-8 -*-
import json, io
r = json.load(io.open('data/results.json', encoding='utf-8'))
g = r['goldens']
print('=== 최신 run 16건 (M05/F04 포함) — 전체 ===')
for c in g:
    tools = ','.join(c.get('tools') or ['(없음)'])
    exp = ','.join(c.get('expected_tools') or ['(없음)'])
    print('%-6s %-4s tool_ok=%-5s ans_ok=%-5s | tools[%-28s] exp[%s] | cat=%-12s act=%-8s'
          % (c.get('case') or c.get('id'), c.get('category'), c.get('tool_ok'),
             c.get('answer_ok'), tools, exp, c.get('pred_category'), c.get('pred_action')))
