from qa import *
import zipfile, io, json
assert PID, 'Set QA_PROJECT to the QA-G Exports project id'
d=json.load(open(OUT+'/plans.json'))
s,r=api('POST','/api/plan',{'target_base_url':'http://127.0.0.1:8010','project_id':PID,'test_name':'QA-G signin rate float','endpoints':[{'method':'GET','path':'/me'}],'max_users':2,'duration_seconds':12})
lm=r['load_model']
lm['data_file']={'data_file_id':d['MFAID'],'filename':'mfa.csv','fields':['email','totp_seed'],'row_count':10,'row_mode':'sequential'}
lm['auth']={'kind':'sign_in','url':'/auth/login','fields':{'email':'${email}','password':'${env:PERF_FILL_QA_PASSWORD}'},'mfa':{'url':'/auth/mfa','seed':'${totp_seed}'},'session':'pool','pool_size':2,'rate_per_second':2.5}
s,g=api('POST',f"/api/plan/{r['plan_id']}/generate",{'tool':'k6','load_model':lm}); print('gen',s, str(g)[:200] if s!=200 else '')
for inc in (False, True):
    s,c,h=api('POST',f"/api/scripts/{g['script_id']}/export/zip",{'framework_name':'qa-g-fw','test_name':'signin-float','include_data':inc},raw=True)
    print('zip include_data',inc,s,h.get('x-required-secrets'), c[:200] if s!=200 else '')
    if s==200:
        z=zipfile.ZipFile(io.BytesIO(c)); dest=OUT.replace('/gen','/zips')+f'/signin_float_{inc}'; z.extractall(dest); print([n for n in z.namelist() if 'tests/' in n])
