# -*- coding: utf-8 -*-
import json, io
r = json.load(io.open('data/results.json', encoding='utf-8'))
g = r['goldens']
for c in g:
    if c.get('case') in ('F04', 'M05'):
        print('===== %s %s =====' % (c.get('case'), c.get('category')))
        print('질문:', c['question'])
        print('tool_ok:', c['tool_ok'], '| answer_ok:', c['answer_ok'])
        print('tools :', c['tools'])
        print('expected_tools:', c.get('expected_tools'))
        print('missing:', c.get('missing_tools'), '| extra:', c.get('extra_tools'))
        print('must:', c.get('must'), '| forbid:', c.get('forbid'))
        print('답변:', (c.get('answer') or '')[:260])
        print()
        print('goldenset 원문:')
        gg = json.load(io.open('data/goldenset.json', encoding='utf-8'))['goldens']
        for x in gg:
            if x['id'] in ('M05', 'F04'):
                print('  ', json.dumps(x, ensure_ascii=False)[:500])
        print()
