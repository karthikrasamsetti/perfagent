from qa import *
import zipfile, io, os
regs=[{'name':'eu-west','github_runs_on':['self-hosted','eu'],'azure_pool':'Perf EU','weight':2,'machines':2},{'name':'us-east','github_runs_on':['ubuntu-latest'],'azure_pool':'Perf US','weight':1,'machines':1}]
s,p=api('POST','/api/projects',{'name':'QA-G Regions','target_url':'http://127.0.0.1:8010','ci':['github','azure','jenkins'],'load_regions':regs})
print('project',s,str(p)[:300])
PID=p['project_id']
bad=[('reserved',[{'name':'all','github_runs_on':['x'],'azure_pool':'p'}]),('dup',[{'name':'a','github_runs_on':['x'],'azure_pool':'p'},{'name':'a','github_runs_on':['y'],'azure_pool':'q'}]),
 ('nolabel',[{'name':'a','azure_pool':'p'}]),('inject',[{'name':'a','github_runs_on':['x"; rm -rf /'],'azure_pool':'p'}]),('toomany',[{'name':f'r{i}','github_runs_on':['x'],'azure_pool':'p','machines':10} for i in range(3)]),
 ('mshosted',[{'name':'a','github_runs_on':['x'],'azure_pool':'Microsoft-hosted'}]),('pooltrail',[{'name':'a','github_runs_on':['x'],'azure_pool':'Pool '}]),('extra',[{'name':'a','github_runs_on':['x'],'azure_pool':'p','foo':1}])]
for n,r in bad:
    s,o=api('POST','/api/projects',{'name':'QA-G bad '+n,'ci':['github','azure'],'load_regions':r})
    msg=o['detail'][0]['msg'] if s==422 and isinstance(o.get('detail'),list) else o
    print('bad',n,s,str(msg)[:160])
s,r=api('POST','/api/plan',{'target_base_url':'http://127.0.0.1:8010','project_id':PID,'test_name':'QA-G regions','endpoints':[{'method':'GET','path':'/products'}],'max_users':3,'duration_seconds':15})
plan=r['plan_id']; lm=r['load_model']
s,g=api('POST',f'/api/plan/{plan}/generate',{'tool':'k6','load_model':lm}); print('gen',s)
s,c,h=api('POST',f"/api/scripts/{g['script_id']}/export/zip",{'test_name':'regions'},raw=True)
print('zip',s,h.get('x-required-secrets'), c[:200] if s!=200 else '')
Z=OUT.replace('/gen','/zips')+'/regions'; zipfile.ZipFile(io.BytesIO(c)).extractall(Z); print(zipfile.ZipFile(io.BytesIO(c)).namelist())
# export via git to get warnings? not possible; re-check warnings via export git error path
open(Z+'/ids.txt','w').write(f"{PID} {plan} {g['script_id']}")
