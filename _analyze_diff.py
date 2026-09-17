# -*- coding: utf-8 -*-
import json, io
from collections import Counter

g = json.load(io.open('data/goldenset.json', encoding='utf-8'))['goldens']

def diff(c):
    t = c.get('expected_tools') or []
    must = c.get('must') or []
    forb = c.get('forbid') or []
    score = 0
    if len(t) > 1: score += 1
    if len(must) >= 2: score += 1
    if len(forb) >= 1: score += 1
    if c.get('category') in ('OUT_OF_SCOPE', 'INTERNAL'): score += 1
    if score >= 2: return '어려움'
    if score == 1: return '중간'
    return '쉬움'

print('=== goldenset 난이도 구성 분석 ===')
rows = []
for c in sorted(g, key=lambda x: x['id']):
    d = diff(c)
    rows.append((c['id'], d))
    print("  %s  %s  %-12s  tools=%s  must=%d  forbid=%d" % (
        c['id'], d, c['category'],
        (c.get('expected_tools') or []), len(c.get('must') or []), len(c.get('forbid') or [])))
print()
print('난이도 분포:', dict(Counter(d for _, d in rows)))
print('카테고리 분포:', dict(Counter(c['category'] for c in g)))

# 참고문서(reference) 있는지
from collections import Counter as C2
has_ref = sum(1 for c in g if c.get('reference'))
print('근거문서(reference) 포함 케이스: %d / %d' % (has_ref, len(g)))
