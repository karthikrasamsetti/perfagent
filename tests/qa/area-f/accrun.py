import json, os, sys, time, urllib.request
B=os.environ.get("QA_BASE", "http://127.0.0.1:8091"); S='http://127.0.0.1:8010/practice/stats'
def get(u): return json.load(urllib.request.urlopen(u))
def post(u, body=None):
    req=urllib.request.Request(u, data=json.dumps(body or {}).encode(), headers={'Content-Type':'application/json'}, method='POST')
    try: return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e: return {'http_error': e.code, 'body': e.read().decode()[:400]}
script=sys.argv[1]; tag=sys.argv[2]; stop_after=float(sys.argv[3]) if len(sys.argv)>3 else None
before=get(S)['responses']; t0=time.time()
for _ in range(40):
    r=post(f'{B}/api/scripts/{script}/run', {'release_label': tag})
    if r.get('http_error')!=429: break
    time.sleep(5)
before=get(S)['responses']; t0=time.time(); print('start', json.dumps(r)[:400])
rid=r.get('run_id')
if not rid: sys.exit()
last=None
while True:
    st=get(f'{B}/api/runs/{rid}')
    if stop_after and time.time()-t0>stop_after:
        print('stop ->', post(f'{B}/api/runs/{rid}/stop')); stop_after=None
    if st.get('status')!=last: print(round(time.time()-t0,1), 'status', st.get('status')); last=st.get('status')
    if st.get('status') in ('finished','stopped','error'): break
    time.sleep(1)
time.sleep(2)
after=get(S)['responses']
delta={k: after.get(k,0)-before.get(k,0) for k in after if after.get(k,0)-before.get(k,0)}
json.dump({'run_id':rid,'live':st,'shop_delta':delta,'wall_s':round(time.time()-t0,1)}, open(f'acc-{tag}.json','w'), indent=1)
print('shop delta', delta, 'wall', round(time.time()-t0,1))
print('live keys', list(st)[:40])
