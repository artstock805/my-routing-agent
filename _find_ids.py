# -*- coding: utf-8 -*-
import re, io
s = io.open('tools.py', encoding='utf-8').read()

def find_block(start):
    i = s.find(start)
    j = s.find('{', i)
    depth = 0
    for k in range(j, len(s)):
        if s[k] == '{': depth += 1
        elif s[k] == '}':
            depth -= 1
            if depth == 0:
                return s[j:k+1]
    return ''

o = find_block('ORDERS')
print('ORDERS dict 키(실존 주문번호):')
print(sorted(set(re.findall(r"'O-\d+'", o))))
print()
p = find_block('PRODUCTS')
print('PRODUCTS dict 키(실존 상품코드 Pxxxx):')
print(sorted(set(re.findall(r"'P\d{4}'", p))))
print()
# 상품명
names = set(re.findall(r"'[가-힣]{2,}(?:[캔버스|티셔츠|스니커|가방|백|트레이닝|셔츠|청바지|원피스|점퍼|자켓|코트|바지][가-힣]*)\s?(?:[A-Z]|\d|_)'", s))
print('상품명 샘플:', sorted(names)[:12])
# 적금명/상품명 후보 (FINANCE 계열)
f = find_block('FINANCIAL')
print()
print('FINANCIAL dict 존재:', bool(f))
if f:
    print('FINANCIAL 키:', sorted(set(re.findall(r"'[A-Z]{2}\d{2,}'", f)))[:12])
prod_names = set(re.findall(r"'([가-힣]{2,15}(?:적금|예금|보험|펀드|대출))'", s))
print('금융상품명:', sorted(prod_names))
