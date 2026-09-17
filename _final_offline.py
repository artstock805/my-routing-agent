# -*- coding: utf-8 -*-
# 오프라인 확정 — 문자열 비교(결정적)로 tool_ok 재계산, 답변은 저장값 사용
import json, io
R = json.load(io.open('data/results.json', encoding='utf-8'))
G = json.load(io.open('data/goldenset.json', encoding='utf-8'))['goldens']
GID = {c['id']: c for c in G}

out = []
for c in R['goldens']:
    cid = c.get('case') or c['id']
    ge = GID.get(cid, {})
    exp = ge.get('expected_tools') or []
    act = c['tools'] or []
    tool_ok = (sorted(exp) == sorted(act))
    out.append({'id': cid, 'category': c.get('category'), 'tool_ok': tool_ok,
                'answer_ok': c.get('answer_ok'), 'tools': act, 'expected': exp})

nt = sum(1 for x in out if x['tool_ok'])
na = sum(1 for x in out if x['answer_ok'])
print('총 %d건 | ① 도구 %d/%d (%.1f%%) | ② 답변 %d/%d (%.1f%%)' % (
    len(out), nt, len(out), 100*nt/len(out), na, len(out), 100*na/len(out)))
print()
for x in out:
    flag = ''
    if not x['tool_ok']: flag += ' TOOL-X'
    if not x['answer_ok']: flag += ' ANS-X'
    print('  %-5s tool=%s ans=%s %-8s %s' % (x['id'], 'Y' if x['tool_ok'] else 'N',
          'Y' if x['answer_ok'] else 'N', x['category'], flag))

import json as j
j.dump({'goldens': out}, io.open('data/final_offline.json', 'w', encoding='utf-8'),
       ensure_ascii=False, indent=2)
io.open('data/final_offline.json', 'a', encoding='utf-8').write('\n')
print()
print('▶ data/final_offline.json 저장 완료')
