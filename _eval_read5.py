# -*- coding: utf-8 -*-
import re, io
t = io.open('_eval_final5.txt', encoding='utf-8', errors='replace').read()
rows = [l for l in t.splitlines() if '%' in l and re.search(r'\d+/\d+', l)]
print('\n'.join(rows[-8:]))
print()
# 결과 json 확정
import json
r = json.load(io.open('data/results.json', encoding='utf-8'))
g = r['goldens']
print('건수:', len(g))
fail = [c for c in g if not (c.get('tool_ok') and c.get('answer_ok'))]
print('실패:', [c['case'] for c in fail])
print('도구 %d/16 · 답변 %d/16' % (
    sum(1 for c in g if c.get('tool_ok')),
    sum(1 for c in g if c.get('answer_ok'))))
