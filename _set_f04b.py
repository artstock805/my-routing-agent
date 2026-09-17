# -*- coding: utf-8 -*-
import json, io
path = 'data/goldenset.json'
raw = json.load(io.open(path, encoding='utf-8'))
g = raw['goldens']

for c in g:
    if c['id'] == 'F04':
        c['expected_tools'] = ['search_financial_product', 'get_financial_product']
        c['expected_action'] = 'ANSWER'
        c['reference'] = ('다올 정기예금(FP-100)의 기본 금리는 연 3.2%이며, '
                          '가입금액 100만 원 이상이면 연 3.5%가 적용됩니다.')
        c['note'] = ('쉬움 — 금융상품 검색(search_financial_product)·상세 금리 조회'
                     '(get_financial_product) 2단계·must 단일(3.2)·forbid 없음 — FP-100 실존')
        c['must'] = ['3.2']
        c['forbid'] = []

json.dump(raw, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
io.open(path, 'a', encoding='utf-8').write('\n')
print('F04 수정 완료:', c)
