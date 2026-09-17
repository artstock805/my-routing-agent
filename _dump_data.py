# -*- coding: utf-8 -*-
import json, io
s = io.open('tools.py', encoding='utf-8').read()

# ORDERS/상품/금융상품 dict 순수 키 직접 추출 (별도 파싱 없이 라인 기반)
def dict_keys_regex(label):
    i = s.find(label)
    if i < 0:
        return []
    j = s.find('{', i)
    k = s.find('}', j)
    blk = s[j:k+1]
    # '키' 란 키를 찾되 "주문번호":와 같은 문자열 키만
    import re
    return sorted(set(re.findall(r"'([^']{2,40})'\s*:\s*\{", blk)))

print('=== ORDERS의 주문번호 키 ===', dict_keys_regex('ORDERS'))
print('=== return 관련 order_id ===')
for lbl in ('RETURNS', 'RESTOCK'):
    print(' ', lbl, dict_keys_regex(lbl))
print()
print('=== 금융상품(FINANCIAL) 이름·금리 패턴 ===')
import re
m = re.search(r'search_financial_product', s)
prods = re.findall(r"product_id['\"]\s*:\s*['\"]([^'\"]+)['\"]", s)
print('  product_id 후보:', sorted(set(prods))[:16])
rates = re.findall(r"연\s*\d++(?:\.\d+)?%|\d++(?:\.\d+)?%", s)
print('  금리 표현 후보:', sorted(set(rates))[:16])
names = re.findall(r"name['\"]\s*:\s*['\"]([가-힣A-Za-z0-9 ]+)['\"]", s)
print('  name 후보(내부 dict):', sorted(set(names))[:16])

# tools.py 용어: 금융상품 제품명이 MOCK 데이터 JSON에 있는지?
print()
print('=== data/ 디렉토리 JSON 목록 ===')
import os
for f in os.listdir('data'):
    print(' ', f)
