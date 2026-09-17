# -*- coding: utf-8 -*-
import json, io
r = json.load(io.open('data/results.json', encoding='utf-8'))
print('최상위 키:', sorted(r.keys()))
g = r['goldens']
print('goldens 수:', len(g))
print('원소 키집합:', sorted(set().union(*(x.keys() for x in g))))
print()
for c in g:
    ident = c.get('case') or c.get('id') or c.get('goldens_id')
    if ident in ('F04', 'M05'):
        print('===== %s =====' % ident)
        for k in c:
            print('  %-16s %s' % (k, json.dumps(c[k], ensure_ascii=False)[:300]))
        print()
