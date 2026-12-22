from qa import *
import zipfile, io
assert PID, 'Set QA_PROJECT to the QA-G Exports project id'
s,r=api('POST','/api/plan',{'target_base_url':'http://127.0.0.1:8010','project_id':PID,'test_name':'QA-G envcol used','endpoints':[{'method':'GET','path':'/products'}],'max_users':2,'duration_seconds':12})
lm=r['load_model']
lm['data_file']={'filename':'gen.csv','fields':['x'],'generator':{'rows':20,'columns':[{'name':'email','kind':'pattern','pattern':'user{n:03}@practice.test'},{'name':'password','kind':'env','env':'PERF_FILL_SHOP_PW'}]},'row_mode':'sequential'}
lm['scenarios'][0]['steps']=[{'name':'login','method':'POST','path':'/auth/login','body':{'email':'${email}','password':'${password}'},'assertions':[{'kind':'status','op':'eq','value':'200'}]}]
s,g=api('POST',f"/api/plan/{r['plan_id']}/generate",{'tool':'k6','load_model':lm}); print('gen',s,str(g)[:300] if s!=200 else '')
s,c,h=api('POST',f"/api/scripts/{g['script_id']}/export/zip",{'framework_name':'qa-g-fw','test_name':'envcol','ci':['github','azure','jenkins','gitlab']},raw=True)
print('zip',s,repr(h.get('x-required-secrets')))
z=zipfile.ZipFile(io.BytesIO(c)); dest=OUT.replace('/gen','/zips')+'/envcol'; z.extractall(dest)
for n in z.namelist():
    t=z.read(n).decode(errors='replace')
    if 'PERF_FILL_SHOP_PW' in t: print('mentions secret:',n)
