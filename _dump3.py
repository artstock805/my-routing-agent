# -*- coding: utf-8 -*-
import json, io, re

# 1) tools.py에서 ORDERS dict 리터럴의 O-xxxx 키 추출
s = io.open('tools.py', encoding='utf-8').read()
i = s.find('ORDERS =')
blk = s[i:i+4000]
oids = sorted(set(re.findall(r"'?O-\d{4,5}'?", blk)))
print('=== tools.py ORDERS dict 의 O-번호 키 ===')
print('  ', oids)

# 2) 금융상품 등록 블록 (이름·금리)
fj = s.find('financial')
print()
print('=== get_order_status 도큐·note 원문 ===')
j = s.find('def get_order_status')
# 도구 안내(note) 원문
for m in re.finditer(r'note["\s:=]+f?"([^"]+)', s):
    pass
js = s[j:j+1500]
k = js.find('out["note"]')
print(js[k:k+500] if k>=0 else 'note 없음')
print()
print('=== search_financial_product 본문 처음 1200자 ===')
k2 = s.find('def search_financial_product')
print(s[k2:k2+1200])
