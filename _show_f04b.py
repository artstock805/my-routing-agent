# -*- coding: utf-8 -*-
import json, io
g = json.load(io.open('data/goldenset.json', encoding='utf-8'))['goldens']
c = [x for x in g if x['id'] == 'F04'][0]
print('F04 current expected_tools:', c['expected_tools'], '| must:', c['must'],
      '| note:', c['note'][:60])
