from qa import *
import json, os, time, random
F=OUT.replace('/gen','/fixtures'); Z=OUT.replace('/gen','/zips')
assert PID, 'Set QA_PROJECT to the QA-G Exports project id'
log=[]
def rec(name, s, r):
    short = r if isinstance(r,str) else json.dumps(r)[:260]
    log.append({'case':name,'status':s,'resp':short[:400]}); print(f'{name:40s} {s} {short[:200]}')

# ---------- endpoint imports
openapi_small=json.dumps({'openapi':'3.0.0','info':{'title':'t','version':'1'},'servers':[{'url':'http://127.0.0.1:8010'}],'paths':{'/products':{'get':{'responses':{'200':{'description':'ok','content':{'application/json':{'schema':{'type':'object','properties':{'items':{'type':'array'}}}}}}}}},'/carts':{'post':{'requestBody':{'content':{'application/json':{'schema':{'type':'object','properties':{'note':{'type':'string'}}}}}},'responses':{'201':{'description':'c'}}}}}})
paths={}
for i in range(3000):
    paths[f'/r{i}/{{id}}']={'get':{'parameters':[{'name':'id','in':'path','required':True,'schema':{'type':'integer'}}],'responses':{'200':{'description':'x'}}},'post':{'requestBody':{'content':{'application/json':{'schema':{'$ref':'#/components/schemas/S'}}}},'responses':{'201':{'description':'y'}}}}
openapi_large=json.dumps({'openapi':'3.0.3','info':{'title':'big','version':'1'},'paths':paths,'components':{'schemas':{'S':{'type':'object','properties':{'a':{'type':'string'},'b':{'type':'integer'},'c':{'$ref':'#/components/schemas/S2'}}},'S2':{'type':'object','properties':{'d':{'type':'boolean'}}}}}})
openapi_yaml="openapi: 3.0.0\ninfo: {title: y, version: '1'}\nservers: [{url: 'http://127.0.0.1:8010'}]\npaths:\n  /products:\n    get:\n      responses: {'200': {description: ok}}\n"
recursive=json.dumps({'openapi':'3.0.0','info':{'title':'r','version':'1'},'paths':{'/a':{'post':{'requestBody':{'content':{'application/json':{'schema':{'$ref':'#/components/schemas/N'}}}},'responses':{'200':{'description':'x'}}}}},'components':{'schemas':{'N':{'type':'object','properties':{'child':{'$ref':'#/components/schemas/N'}}}}}})
postman=json.dumps({'info':{'name':'QA-G','schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json'},'variable':[{'key':'base','value':'http://127.0.0.1:8010'}],'item':[{'name':'folder','item':[{'name':'login','request':{'method':'POST','url':'{{base}}/auth/login','header':[{'key':'Content-Type','value':'application/json'}],'body':{'mode':'raw','raw':'{"email":"user001@practice.test","password":"Practice-123"}'}}},{'name':'products','request':{'method':'GET','url':{'raw':'{{base}}/products?limit=5','host':['{{base}}'],'path':['products'],'query':[{'key':'limit','value':'5'}]},'header':[{'key':'Authorization','value':'Bearer abc.def.ghi'}]}}]}]})
har=json.dumps({'log':{'version':'1.2','creator':{'name':'qa','version':'1'},'entries':[
 {'startedDateTime':'2026-12-22T10:00:00Z','time':20,'request':{'method':'POST','url':'http://127.0.0.1:8010/auth/login','headers':[{'name':'Content-Type','value':'application/json'}],'postData':{'mimeType':'application/json','text':'{"email":"user001@practice.test","password":"Practice-123"}'},'queryString':[],'cookies':[]},'response':{'status':200,'content':{'mimeType':'application/json','text':'{"access_token":"tok123456789","expires_in":300}'},'headers':[]},'timings':{}},
 {'startedDateTime':'2026-12-22T10:00:01Z','time':20,'request':{'method':'POST','url':'http://127.0.0.1:8010/carts','headers':[{'name':'Authorization','value':'Bearer tok123456789'}],'postData':{'mimeType':'application/json','text':'{}'},'queryString':[],'cookies':[]},'response':{'status':201,'content':{'mimeType':'application/json','text':'{"id":"c-77"}'},'headers':[]},'timings':{}},
 {'startedDateTime':'2026-12-22T10:00:02Z','time':20,'request':{'method':'GET','url':'http://127.0.0.1:8010/carts/c-77','headers':[{'name':'Authorization','value':'Bearer tok123456789'}],'queryString':[],'cookies':[]},'response':{'status':200,'content':{'mimeType':'application/json','text':'{"id":"c-77","items":[]}'},'headers':[]},'timings':{}},
 {'startedDateTime':'2026-12-22T10:00:03Z','time':5,'request':{'method':'GET','url':'http://127.0.0.1:8010/static/app.js','headers':[],'queryString':[],'cookies':[]},'response':{'status':200,'content':{'mimeType':'application/javascript'},'headers':[]},'timings':{}}]}})
curl_txt="curl -X POST 'http://127.0.0.1:8010/auth/login' -H 'Content-Type: application/json' -H 'Authorization: Bearer sekret-token-xyz' --data-raw '{\"email\":\"user001@practice.test\",\"password\":\"Practice-123\"}'\n\ncurl 'http://127.0.0.1:8010/products?limit=3' -H 'X-Api-Key: abcd1234efgh'\n"
jmx=open(OUT+'/plain.jmeter.jmx').read()
cases=[('openapi small','api.json',openapi_small),('openapi large 3000 paths x2','big.json',openapi_large),('openapi yaml','api.yaml',openapi_yaml),('openapi recursive $ref','rec.json',recursive),
 ('postman v2.1','col.json',postman),('har','cap.har',har),('curl','cmds.curl',curl_txt),('jmx (generated)','plan.jmx',jmx),
 ('malformed json','bad.json','{"openapi": "3.0.0", "paths": {'),('empty','empty.json',''),('json array','arr.json','[1,2,3]'),('binary','bin.json',bytes(range(256))*10),
 ('wrong ext','x.exe','hello'),('jmx with DTD XXE','x.jmx','<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><jmeterTestPlan>&x;</jmeterTestPlan>'),
 ('har no entries','e.har','{"log":{"entries":[]}}'),('openapi no paths','np.json','{"openapi":"3.0.0","info":{"title":"x","version":"1"}}'),('curl garbage','g.curl','curl'),
 ('swagger2','sw.json',json.dumps({'swagger':'2.0','info':{'title':'s','version':'1'},'host':'127.0.0.1:8010','basePath':'/','schemes':['http'],'paths':{'/products':{'get':{'responses':{'200':{'description':'ok'}}}}}})),
 ('postman v1-ish','pm1.json',json.dumps({'id':'x','name':'old','requests':[{'url':'http://127.0.0.1:8010/products','method':'GET'}]})),
 ('openapi paths is list','pl.json','{"openapi":"3.0.0","info":{"title":"x","version":"1"},"paths":[1,2]}'),
 ('openapi op is string','os.json','{"openapi":"3.0.0","info":{"title":"x","version":"1"},"paths":{"/a":{"get":"nope"}}}'),
 ('postman item not list','pmi.json','{"info":{"schema":"https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},"item":{"a":1}}'),
 ('har entries wrong type','hw.har','{"log":{"entries":[{"request":"x"}]}}'),
 ('har url missing','hu.har','{"log":{"entries":[{"request":{"method":"GET"},"response":{"status":200}}]}}'),
]
for name,fn,content in cases:
    for fname in (fn,):
        open(F+'/'+fname.replace('/','_'),'wb').write(content if isinstance(content,bytes) else content.encode())
    t=time.time(); s,r=api('POST','/api/import-endpoints',files={'file':(fn,content,'application/octet-stream')})
    if s==200 and isinstance(r,dict):
        summ={'n':len(r.get('endpoints',[])),'source':r.get('source'),'base':r.get('base_url'),'warn':r.get('warnings',[])[:3],'secret_headers_shown':[e.get('secret_headers_shown') for e in r.get('endpoints',[])[:3]],'dt':round(time.time()-t,2)}
        rec('import '+name,s,summ)
        blob=json.dumps(r)
        if 'Practice-123' in blob or 'sekret-token-xyz' in blob or 'abc.def.ghi' in blob or 'tok123456789' in blob:
            print('   !! raw secret present in response:', [x for x in ['Practice-123','sekret-token-xyz','abc.def.ghi','tok123456789','abcd1234efgh'] if x in blob])
        json.dump(r,open(F+f'/resp-{fn}.json','w'),indent=1)
    else:
        rec('import '+name,s,r)
json.dump(log,open(F+'/imports-log.json','w'),indent=1)
