from qa import *
import json
assert PID, 'Set QA_PROJECT to the QA-G Exports project id'
G=OUT
hand = """import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = { stages: [{ duration: '5s', target: 2 }, { duration: '5s', target: 0 }], thresholds: { http_req_duration: ['p(95)<500'], http_req_failed: ['rate<0.01'] } };
const BASE = 'http://127.0.0.1:8010';
export default function () {
  const res = http.post(`${BASE}/auth/login`, JSON.stringify({ email: 'user001@practice.test', password: 'Practice-123' }), { headers: { 'Content-Type': 'application/json' } });
  check(res, { 'status 200': (r) => r.status === 200 });
  const token = res.json('access_token');
  const p = http.get(`${BASE}/products?limit=5`, { headers: { Authorization: `Bearer ${token}` } });
  check(p, { 'has items': (r) => r.body.includes('items') });
  sleep(1);
}
"""
for name, body in [('pasted hand script',{'script':hand,'test_name':'QA-G extract'}),('pasted generated plain',{'script':open(G+'/plain.k6.js').read()}),('pasted garbage',{'script':'this is not js {{{'}),('pasted empty',{'script':'   '}),('pasted no requests',{'script':'export default function(){}'}),('pasted huge',{'script':'//x\n'*400000})]:
    s,r=api('POST','/api/scripts/extract-plan',body)
    if s==200:
        lm=r['load_model']; print(name,s,'steps',[ (st['method'],st['path']) for sc in lm['scenarios'] for st in sc['steps']], 'target',lm['target_base_url'],'fid',r['fidelity_summary'], 'secret in plan' if 'Practice-123' in json.dumps(lm) else '')
    else: print(name,s,str(r)[:200])
s,u=api('POST','/api/scripts/upload',{'project_id':PID,'test_name':'QA-G uploaded','content':hand,'target_base_url':'http://127.0.0.1:8010'}); print('upload',s,str(u)[:150])
sid=u['script_id']
s,r=api('POST',f'/api/scripts/{sid}/validate'); print('validate',s,r)
s,c,h=api('POST',f'/api/scripts/{sid}/export/zip',{'framework_name':'x','test_name':'y'},raw=True); print('export uploaded',s,c[:250])
s,r=api('POST',f'/api/scripts/{sid}/extract-plan'); print('extract saved',s,str(r)[:300] if s!=200 else list(r.keys()))
json.dump(r,open(G+'/extract-saved.json','w'),indent=1)
s,u2=api('POST','/api/scripts/upload',{'project_id':PID,'test_name':'QA-G uploaded bad','content':'import http from "k6/http"; export default function(){ http.get( }','target_base_url':'http://127.0.0.1:8010'}); print('upload bad',s,str(u2)[:150])
if s==200:
    s,r=api('POST',f"/api/scripts/{u2['script_id']}/validate"); print('validate bad',s,str(r)[:300])
s,u3=api('POST','/api/scripts/upload',{'content':'print(1)','tool':'locust','filename':'../../etc/x.py'}); print('upload traversal',s,str(u3)[:200])
s,u3=api('POST','/api/scripts/upload',{'content':'x','tool':'bogus'}); print('upload bogus tool',s,str(u3)[:200])
