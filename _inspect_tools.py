# -*- coding: utf-8 -*-
import re, io
s = io.open('tools.py', encoding='utf-8').read()
print('파일 크기(문자):', len(s))

def hits(pat, name, limit=16):
    m = sorted(set(re.findall(pat, s)))
    print('  %-6s %s -> %s' % (name, pat, m[:limit]))

hits(r'O-\d{4,5}', '주문번호')
hits(r'TRK-\d+', '추적번호')
hits(r'\d{6}', '숫자6자리')
hits(r'C-\d{4}', 'C-xxxx')
hits(r'\d\.\d%', '금리%')
hits(r'[가-힣]{2,}적금', '적금상품')
hits(r'[가-힣]{2,}(은행|저축|금융)', '금융사')
hits(r'연 \d', '연xx%')

print()
print('=== get_order_status 함수 본문 ===')
i = s.find('get_order_status')
print(s[i:i+1800])
