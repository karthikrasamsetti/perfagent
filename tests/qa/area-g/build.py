import json, copy, urllib.request
from qa import *
assert PID, 'Set QA_PROJECT to the QA-G Exports project id'
T='http://127.0.0.1:8010'
users_csv = urllib.request.urlopen(T+'/practice/users.csv').read().decode()
s,d = api('POST','/api/data',files={'file':('users.csv',users_csv,'text/csv')}); print('data',s,str(d)[:200])
DFID = d.get('data_file_id')
mfa_csv = 'email,totp_seed\n'+''.join(f'mfa{n:03d}@practice.test,JBSWY3DPEHPK3PXP\n' for n in range(1,11))
s,dm = api('POST','/api/data',files={'file':('mfa.csv',mfa_csv,'text/csv')}); print('mfa data',s,str(dm)[:200]); MFAID=dm['data_file_id']

def base(name):
    s,r = api('POST','/api/plan',{'target_base_url':T,'project_id':PID,'test_name':name+' v3','endpoints':[{'method':'GET','path':'/products'}],'max_users':2,'duration_seconds':20})
    assert s==200,(s,r)
    return r['plan_id'], r['load_model']

ramp = {'type':'ramp','stages':[{'duration_seconds':3,'target_users':2},{'duration_seconds':6,'target_users':2},{'duration_seconds':3,'target_users':0}]}
shop_steps = [
 {'name':'list products','method':'GET','path':'/products','tags':['catalog'],'extract':[{'var':'pid','source':'json','path':'items.0.id'}],'assertions':[{'kind':'status','op':'eq','value':'200'},{'kind':'json_path','op':'exists','path':'items'}]},
 {'name':'view product','method':'GET','path':'/products/${pid}','tags':['catalog'],'assertions':[{'kind':'status','op':'eq','value':'200'},{'kind':'body_contains','value':'price'}]},
 {'name':'random product','method':'GET','path':'/products/${randomInt(1,16)}','assertions':[{'kind':'status','op':'lt','value':'400'}]},
]
cart_steps = [
 {'name':'create cart','method':'POST','path':'/carts','body':{},'extract':[{'var':'cart_id','source':'json','path':'id'}],'assertions':[{'kind':'status','op':'eq','value':'201'}]},
 {'name':'add item','method':'POST','path':'/carts/${cart_id}/items','body':{'product_id':'${pid}','quantity':1},'assertions':[{'kind':'status','op':'lt','value':'400'}]},
]
thr = [{'metric':'p95_ms','op':'<','value':800},{'metric':'error_rate','op':'<','value':0.05},{'metric':'p95_ms','op':'<','value':900,'step':'view product'},{'metric':'p99_ms','op':'<','value':1500,'tag':'catalog'}]
plans = {}
def mk(key, lm_mut, tools=('k6',), gen_extra=None):
    pid, lm = base('QA-G '+key)
    lm['scenarios'] = [{'name':'Shop','weight':1,'steps':copy.deepcopy(shop_steps),'think_time':{'min_seconds':0.2,'max_seconds':0.5}}]
    lm['load_profile'] = copy.deepcopy(ramp); lm['thresholds']=copy.deepcopy(thr)
    lm_mut(lm)
    out = {'plan_id':pid,'scripts':{}}
    for tool in tools:
        body={'tool':tool,'load_model':lm}
        if gen_extra: body.update(gen_extra)
        s,r = api('POST',f'/api/plan/{pid}/generate',body)
        out['scripts'][tool]={'status':s,'script_id':r.get('script_id') if isinstance(r,dict) else None,'detail':None if s==200 else r}
        if s==200:
            open(f"{OUT}/{key}.{tool}.{r['filename'].split('.')[-1]}",'w').write(r['content'])
        print(key,tool,s, '' if s==200 else str(r)[:300])
    plans[key]=out

ALL=('k6','jmeter','gatling','locust')
mk('plain', lambda lm: None, ALL)
def data_unique(lm):
    st=lm['scenarios'][0]['steps']
    st.insert(0,{'name':'login','method':'POST','path':'/auth/login','body':{'email':'${email}','password':'${password}'},'extract':[{'var':'tok','source':'json','path':'access_token'}],'assertions':[{'kind':'status','op':'eq','value':'200'}]})
    for c in copy.deepcopy(cart_steps):
        c['headers']={'Authorization':'Bearer ${tok}'}; st.append(c)
mk('data_unique', data_unique, ALL, {'data_file_id':DFID,'data_row_mode':'unique'})
def made_rows(lm):
    lm['data_file']={'filename':'made.csv','fields':['x'],'generator':{'rows':50,'seed':3,'start':1,'columns':[{'name':'sku','kind':'pattern','pattern':'sku-{n:04}-{run}'},{'name':'qty','kind':'number','min':1,'max':3},{'name':'pw','kind':'env','env':'PERF_FILL_QA_PW'}]},'row_mode':'unique'}
    lm['scenarios'][0]['steps'][2]['query_params']={'q':'${sku}','n':'${qty}'}
mk('made_rows', made_rows, ALL)
def signin_totp(lm):
    lm['data_file']={'data_file_id':MFAID,'filename':'mfa.csv','fields':['email','totp_seed'],'row_count':10,'row_mode':'sequential'}
    lm['auth']={'kind':'sign_in','url':'/auth/login','fields':{'email':'${email}','password':'${env:PERF_FILL_QA_PASSWORD}'},'mfa':{'url':'/auth/mfa','seed':'${totp_seed}'},'session':'per_user'}
    lm['scenarios'][0]['steps'] += copy.deepcopy(cart_steps)
    lm['scenarios'][0]['steps'].append({'name':'me','method':'GET','path':'/me','assertions':[{'kind':'status','op':'eq','value':'200'}]})
mk('signin_totp', signin_totp, ALL)
def signin_env_totp(lm):
    lm['auth']={'kind':'sign_in','url':'/auth/login','fields':{'email':'mfa001@practice.test','password':'${env:PERF_FILL_QA_PASSWORD}'},'mfa':{'url':'/auth/mfa','seed':'${env:PERF_FILL_TOTP_SEED}'},'session':'shared'}
mk('signin_env_totp', signin_env_totp, ('k6',))
def bcap(lm):
    lm['auth']={'kind':'browser_capture','steps':[{'kind':'goto','path':'/shop/login'},{'kind':'fill','selector':'#email','value':'${env:PERF_FILL_QA_USER}'},{'kind':'fill','selector':'#password','value':'${env:PERF_FILL_QA_PASSWORD}'},{'kind':'click','selector':'button[type=submit]','navigates':True}],'store':'local_storage','key':'practice_token','pool_size':2,'rate_per_second':1}
mk('browser_capture', bcap, ('k6','jmeter'))
def bypass(lm):
    lm['access']={'bypass_header':{'name':'X-QA-Load','env':'PERF_FILL_BOT_BYPASS'}}
mk('bypass', bypass, ('k6','locust','jmeter','gatling'))
def browser(lm):
    lm['browser']={'pages':[{'name':'shop','path':'/shop'}],'journeys':[{'name':'browse','steps':[{'kind':'goto','path':'/shop'},{'kind':'expect_text','selector':'body','text':'Practice'}]}],'timeout_seconds':30}
    lm['thresholds'].append({'metric':'lcp_p75_ms','op':'<','value':4000,'page':'shop'})
mk('browser', browser, ALL)
def crate(lm):
    lm['load_profile']={'type':'ramp','stages':[{'duration_seconds':10,'target_users':2}],'arrival_rate':2,'pre_allocated_vus':2}
mk('constant_rate', crate, ALL)
def rate_stages(lm):
    lm['load_profile']={'type':'ramp','stages':[{'duration_seconds':10,'target_users':2}],'executor_options':{'executor':'ramping-arrival-rate','start_rate':1,'rate_stages':[{'duration_seconds':5,'target_rate':2},{'duration_seconds':5,'target_rate':1}]},'pre_allocated_vus':3}
mk('rate_stages', rate_stages, ('k6',))
def iters(lm):
    lm['load_profile']={'type':'ramp','stages':[{'duration_seconds':20,'target_users':2}],'executor_options':{'executor':'shared-iterations','iterations':4}}
mk('iterations', iters, ('k6','locust'))
json.dump({'DFID':DFID,'MFAID':dm.get('data_file_id'),'plans':plans},open(OUT+'/plans.json','w'),indent=1)
