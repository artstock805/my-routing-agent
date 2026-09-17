# -*- coding: utf-8 -*-
import json, io
path = 'data/goldenset.json'
raw = json.load(io.open(path, encoding='utf-8'))
g = raw['goldens']

def show(cid):
    c = [x for x in g if x['id'] == cid][0]
    print(json.dumps(c, ensure_ascii=False, indent=2))

print('=== M05 현재 ===')
show('M05')
print('=== F04 현재 ===')
show('F04')
