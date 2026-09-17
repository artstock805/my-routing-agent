# -*- coding: utf-8 -*-
import json, io
m = json.load(io.open('data/mockdata.json', encoding='utf-8'))
print('=== financial_products 실존 (FP-id · name · 금리) ===')
for p in m.get('financial_products') or []:
    print('  %-8s %-20s base_rate=%s' % (p.get('product_id'), p.get('name'),
          p.get('base_rate')))
print()
print('=== orders 실존 (O-id · status) ===')
for o in m.get('orders') or []:
    print('  %-8s %-10s ext=%s' % (o.get('order_id'), o.get('status'),
          o.get('is_external_channel')))
