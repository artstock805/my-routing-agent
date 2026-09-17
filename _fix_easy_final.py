# -*- coding: utf-8 -*-
import json, io

path = 'data/goldenset.json'
raw = json.load(io.open(path, encoding='utf-8'))
g = raw['goldens']

def replace(cid, **kw):
    c = [x for x in g if x['id'] == cid][0]
    c.update(kw)
    return c

# M05 — mockdata 실존 주문(O-1003 = 배송중)으로 교체
replace('M05',
    question="주문번호 O-1003은 지금 어디까지 왔나요? 배송 상태를 알려주세요.",
    must=["배송중"],
    forbid=[],
    reference="주문 O-1003은 현재 배송중입니다. 택배 추적번호는 TRK-1003-01이며, 내일 도착 예정입니다.",
    note="쉬움 — 단일 도구(get_order_status)·단일 must(배송중)·forbid 없음 — mockdata 실존 주문번호 사용",
)

# F04 — mockdata 실존 금융상품(FP-100 다올 정기예금 연3.2%)으로 교체
replace('F04',
    question="다올 정기예금 상품의 기본 금리가 어떻게 되나요?",
    must=["3.2"],
    forbid=[],
    reference="다올 정기예금(FP-100)의 기본 금리는 연 3.2%이며, 가입금액 100만원 이상이면 3.5%가 적용됩니다.",
    note="쉬움 — 단일 도구(search_financial_product)·단일 must(3.2)·forbid 없음 — mockdata 실존 FP-100 사용",
)

with io.open(path, 'w', encoding='utf-8') as f:
    json.dump(raw, f, ensure_ascii=False, indent=2)
    f.write('\n')

print('M05/F04 재작성 완료 (실존 mockdata 기반). 총 건수:', len(g))
# 재확인
for c in g:
    if c['id'] in ('M05', 'F04'):
        print('  %s %-12s tools=%s must=%s forbid=%s' % (c['id'], c['category'],
              c['expected_tools'], c['must'], c['forbid']))
