# -*- coding: utf-8 -*-
import json, io
r = json.load(io.open('data/results.json', encoding='utf-8'))
for c in r['goldens']:
    if c['id'] in ('F04', 'M05'):
        print('=== %s %s ===' % (c['id'], c['category']))
        print('  질문:', c['question'])
        print('  tool_ok:', c.get('tool_ok'), '| answer_ok:', c.get('answer_ok'))
        print('  tools:', c.get('tools'), '| exp:', c.get('expected_tools'))
        print('  must:', c.get('must'), '| forbid:', c.get('forbid'))
        print('  답변:', (c.get('answer') or '')[:220])
        print()
