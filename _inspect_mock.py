# -*- coding: utf-8 -*-
import re, io

data = json.load(io.open('data/goldenset.json', encoding='utf-8'))
import io
raw = io.open('tools.py', encoding='utf-8').read()

# address_categories 로드와 별개로, tools.py 내 존재하는 MOCK 구조 파악
print('tools.py 전체에서 정의된 상수명/함수명:')
for m in sorted(set(re.findall(r'^(?:def\s+)?([A-Z][A-Z0-9_]{3,})\s*(?:=|\(|\s)', raw, re.M))):
    print('  ', m)

print()
print('=== get_order_status 이 함수가 참조하는 데이터 (ORDERS 상수) ===')
i = raw.find('ORDERS')
print('ORDERS 상수 위치:', i)
# ORDERS 할당 라인 인근
j = raw.find('ORDERS =', i)
if j < 0:
    j = raw.find('get_order_status')
print('ORDERS = 또는 get_order_status 위치:', j)
blk = raw[raw.find('def get_order_status'):raw.find('def get_order_status')+1200]
print(blk)
