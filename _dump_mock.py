# -*- coding: utf-8 -*-
import json, io

m = json.load(io.open('data/mockdata.json', encoding='utf-8'))
print('=== mockdata 최상위 키 ===', sorted(m.keys()))
for k in sorted(m.keys()):
    v = m[k]
    print('  %-24s %s' % (k, type(v).__name__,))

# 금융상품
print()
print('=== financial_products (적금·정기예금 등) ===')
for p in (m.get('financial_products') or []):
    print('  %-6s %-22s %-8s 금리%s 최소%s' % (p.get('product_id'), p.get('name'),
          p.get('type'), p.get('base_rate'), p.get('min_deposit')))

# 상품
print()
print('=== products (MALL) ===')
for p in (m.get('products') or []):
    print('  %-6s %-18s %s원' % (p.get('product_id'), p.get('name'), p.get('price')))

# 주문
print()
print('=== orders (주문번호·상태·채널) ===')
for o in (m.get('orders') or []):
    print('  %-7s %-8s ext=%s channel=%s' % (o.get('order_id'), o.get('status'),
          o.get('is_external_channel'), o.get('channel')))
