# -*- coding: utf-8 -*-
import re, io

s = io.open('tools.py', encoding='utf-8').read()

print('=== tools.py 내 데이터 레지스트리 (ORDER/상품/적금/배송 등) ===')
print('파일 크기(문자):', len(s))

# 주문번호 패턴(만들어둔 건 기준으로 갱신 됐을 것으로 예측 — O-1001, O-2200 이런 식)
for pat, 이름 in [(r'O-\d{4,5}', '주문번호'), (r'TRK-\d+', '추적번호'),
                  (r'[A-Z]{2}\d{4}', '상품코드'), (r'C-\d{4}', '고객/계좌번호'),
                  (r'\d\.\d%', '금리%')]:
    m = sorted(set(re.findall(pat, s)))
    print('  %-6s %-10s -> %s' % (이름, pat, m[:16]))

print()
# get_order_status / search_financial_product 실데이터 블록 추출
i = s.find('def get_order_status')
print('=== get_order_status 본문 ===')
print(s[i:i+1600])
