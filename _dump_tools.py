# -*- coding: utf-8 -*-
import re, io, ast

s = io.open('tools.py', encoding='utf-8').read()

# ORDERS / PRODUCTS / 상품 프리픽스 / 금리 상수 선언부 발췌
for word in ['ORDERS', 'PRODUCTS', 'FINANCIAL', '금리', 'order_id']:
    i = s.find(word)
    print('--- 등장 최초 위치 %-12s @ %d' % (word, i))

print()
print('=== ORDERS dict 할당 부분 (첫 2500자) ===')
i = s.find('ORDERS =')
if i < 0:
    i = s.find('ORDERS=')
if i < 0:
    i = s.find('ORDERS')
print(s[i:i+2500])
