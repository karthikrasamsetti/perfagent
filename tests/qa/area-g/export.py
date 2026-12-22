import json, zipfile, io, os, sys
from qa import *
G=OUT; Z=G.replace('/gen','/zips'); os.makedirs(Z,exist_ok=True)
d=json.load(open(G+'/plans.json'))
res={}
s,r=api('POST',f"/api/scripts/{d['plans']['plain']['scripts']['k6']['script_id']}/export/git",{'framework_name':'qa-g-fw','test_name':'plain','repo_url':'file://'+G.replace('/gen','/bare/repo.git'),'branch':'main'})
print('git file://',s,r)
for k,v in d['plans'].items():
    sid=v['scripts']['k6']['script_id']
    if not sid: continue
    body={'framework_name':'qa-g-fw','test_name':k.replace('_','-'),'ci':['github','azure','jenkins','gitlab']}
    s,c,h=api('POST',f'/api/scripts/{sid}/export/zip',body,raw=True)
    print(k,s,h.get('X-Required-Secrets') if s==200 else c[:300])
    if s==200:
        zf=zipfile.ZipFile(io.BytesIO(c)); dest=f'{Z}/{k}'; zf.extractall(dest)
        res[k]={'files':zf.namelist(),'secrets':h.get('X-Required-Secrets')}
# non-k6 export
s,c,h=api('POST',f"/api/scripts/{d['plans']['plain']['scripts']['locust']['script_id']}/export/zip",{'framework_name':'x','test_name':'y'},raw=True); print('locust export',s,c[:200])
json.dump(res,open(Z+'/index.json','w'),indent=1)
