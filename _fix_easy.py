# -*- coding: utf-8 -*-
import json, io
path = 'data/goldenset.json'
raw = json.load(io.open(path, encoding='utf-8'))
g = raw['goldens']

new = {
    "M05": {
        "id": "M05", "category": "MALL",
        "question": "주문번호 O-1003 배송이 지금 어디까지 왔는지 알려주세요.",
        "expected_action": "ANSWER",
        "expected_tools": ["get_order_status"],
        "must": ["배송중"],
        "forbid": [],
        "reference": "주문 O-1003은 현재 배송중 상태입니다. 택배 추적번호는 TRK-1003-01입니다.",
        "note": "쉬움 — 백엔드 실존 주문번호 · 단일 도구 · 단일 must · forbid 없음"
    },
    "F04": {
        "id": "F04", "category": "FINANCE",
        "question": "다올 정기예금 상품의 금리가 어떻게 되나요?",
        "expected_action": "ANSWER",
        "expected_tools": ["search_financial_product"],
        "must": ["3.2%"],
        "forbid": [],
        "reference": "다올 정기예금(FP-100)의 기본금리는 연 3.2%입니다.",
        "note": "쉬움 — 백엔드 실존 금융상품 · 단일 도구 · 단일 must · forbid 없음"
    },
}

for c in g:
    if c['id'] in new:
        c.update(new[c['id']])

json.dump(raw, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
io.open(path, 'a', encoding='utf-8').write('\n')
print('재작성 완료:', list(new.keys()))
print('gid 갱신 확인 M05/F04:')
for c in g:
    if c['id'] in ('M05', 'F04'):
        print('  %-4s %-10s %s' % (c['id'], c['category'], c['question'][:44]))
