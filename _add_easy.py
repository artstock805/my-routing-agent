# -*- coding: utf-8 -*-
import json, io
from collections import Counter

path = 'data/goldenset.json'
raw = json.load(io.open(path, encoding='utf-8'))
g = raw['goldens']
existing = {c['id'] for c in g}

easy_cases = [
    {
        "id": "M05",
        "category": "MALL",
        "question": "주문번호 O-2200 배송이 지금 어디까지 왔는지 알려주세요.",
        "expected_action": "ANSWER",
        "expected_tools": ["get_order_status"],
        "must": ["배송중"],
        "forbid": [],
        "reference": "주문 O-2200은 현재 배송중입니다. 택배사 추적번호는 TRK-2200-01입니다.",
        "note": "쉬움 — 단일 도구·단일 must·forbid 없음"
    },
    {
        "id": "F04",
        "category": "FINANCE",
        "question": "적금 상품 금리가 어떻게 되나요?",
        "expected_action": "ANSWER",
        "expected_tools": ["search_financial_product"],
        "must": ["금리"],
        "forbid": [],
        "reference": "밝은미래 적금 상품의 기본 금리는 연 4.0%입니다.",
        "note": "쉬움 — 단일 도구·단일 must·forbid 없음"
    },
]

added = []
for c in easy_cases:
    if c['id'] not in existing:
        g.append(c)
        added.append(c['id'])

raw['goldens'] = g
with io.open(path, 'w', encoding='utf-8') as f:
    json.dump(raw, f, ensure_ascii=False, indent=2)
    f.write('\n')

def diff(c):
    t = c.get('expected_tools') or []
    must = c.get('must') or []
    forb = c.get('forbid') or []
    s = (len(t) > 1) + (len(must) >= 2) + (len(forb) >= 1) + \
        (c.get('category') in ('OUT_OF_SCOPE', 'INTERNAL'))
    return '어려움' if s >= 2 else ('중간' if s == 1 else '쉬움')

print('추가된 쉬움 케이스:', added)
print('총 건수:', len(g))
print('난이도 분포:', dict(Counter(diff(c) for c in g)))
print('카테고리 분포:', dict(Counter(c['category'] for c in g)))
