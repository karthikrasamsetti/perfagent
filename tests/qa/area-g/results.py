from qa import *
import json, random, time
assert PID, 'Set QA_PROJECT to the QA-G Exports project id'
G=OUT; Z=G.replace('/gen','/zips'); F=G.replace('/gen','/fixtures')
d=json.load(open(G+'/plans.json'))
now=int(time.time()*1000)
random.seed(1)
jm_csv="timeStamp,elapsed,label,responseCode,responseMessage,threadName,dataType,success,failureMessage,bytes,sentBytes,grpThreads,allThreads,URL,Latency,IdleTime,Connect\n"+"".join(f"{now+i*100},{random.randint(10,200)},{'GET products' if i%2 else 'POST cart'},{200 if i%10 else 500},OK,TG 1-1,text,{'true' if i%10 else 'false'},,100,50,2,2,http://127.0.0.1:8010/x,5,0,1\n" for i in range(300))
jm_xml='<?xml version="1.0" encoding="UTF-8"?>\n<testResults version="1.2">\n'+"".join(f'<httpSample t="{random.randint(10,90)}" ts="{now+i*50}" s="true" lb="GET products" rc="200" na="3"/>\n' for i in range(100))+'</testResults>\n'
gat="RUN\tLoadSimulation\tloadsimulation\t%d\t \t3.9.5\n"%now + "".join(f"USER\tShop\tSTART\t{now+i}\n" for i in range(2)) + "".join(f"REQUEST\t\tlist products\t{now+i*40}\t{now+i*40+random.randint(5,60)}\t{'OK' if i%7 else 'KO'}\t{'' if i%7 else 'status.find.is(200), but actually found 503'}\n" for i in range(200))
loc="Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,99.99%,100%\nGET,/products,120,2,20,25.5,8,140,512,4.0,0.07,20,22,25,28,40,60,90,120,140,140,140\nPOST,/carts,60,0,30,33,12,99,64,2.0,0,30,31,33,35,50,70,90,99,99,99,99\n,Aggregated,180,2,22,28,8,140,360,6.0,0.07,22,25,28,30,45,65,90,110,140,140,140\n"
files={
 'k6 handleSummary (gen/plain.summary.json)':('summary.json',open(G+'/plain.summary.json').read()),
 'k6 --summary-export (run-tests)':('plain-summary.json',open(Z+'/plain/qa-g-fw/parts/perf-results-qa-g-fw-part-1/plain-summary.json').read()),
 'k6 merged 2 machines':('plain-summary.json',open(Z+'/plain/qa-g-fw/merged/plain-summary.json').read()),
 'jmeter csv':('results.jtl',jm_csv),'jmeter xml':('results.jtl',jm_xml),'gatling log':('simulation.log',gat),'locust stats':('run_stats.csv',loc),
 'malformed json':('s.json','{"metrics": {'),'json no metrics':('s.json','{"a":1}'),'metrics wrong type':('s.json','{"metrics":[1,2]}'),'metrics values garbage':('s.json','{"metrics":{"http_reqs":"x","http_req_duration":{"p(95)":"abc"}}}'),
 'NaN values':('s.json','{"metrics":{"http_reqs":{"count":NaN},"http_req_duration":{"avg":Infinity}}}'),
 'empty':('s.json',''),'binary':('s.bin',bytes(range(256))*4),'jmeter csv no header':('r.jtl',"1,2,3\n"),'jmeter bad row':('r.jtl',"timeStamp,elapsed,label\nabc,xyz,l\n"),
 'jmeter xml dtd':('r.jtl','<?xml version="1.0"?><!DOCTYPE t [<!ENTITY e SYSTEM "file:///etc/passwd">]><testResults>&e;</testResults>'),
 'gatling no requests':('simulation.log',"RUN\tx\ty\t1\t \t3\n"),'locust no aggregated':('r_stats.csv',"Type,Name,Request Count\nGET,/a,5\n"),'locust zero':('r_stats.csv',"Type,Name,Request Count,Failure Count\n,Aggregated,0,0\n"),
 'xml not jmeter':('r.xml','<foo/>'),'json array':('s.json','[1]'),
}
out={}
for i,(name,(fn,content)) in enumerate(files.items()):
    open(F+'/res-'+str(i)+'-'+fn,'wb').write(content if isinstance(content,bytes) else content.encode())
    s,r=api('POST',f'/api/projects/{PID}/imported-results',files={'file':(fn,content,'application/octet-stream')},data={'target':'http://127.0.0.1:8010','environment':'qa','release':f'qa-g-{i}','test_name':f'QA-G import {name}'[:110]})
    out[name]=(s,r); print(f'{name:42s} {s} {str(r)[:220]}')
json.dump({k:v for k,v in out.items()},open(F+'/result-imports.json','w'),indent=1,default=str)
# ci-results onto plain plan (k6)
s,r=api('POST',f'/api/projects/{PID}/ci-results',files={'file':('plain-summary.json',open(Z+'/plain/qa-g-fw/merged/plain-summary.json').read(),'application/json')},data={'plan_id':d['plans']['plain']['plan_id'],'target':'http://127.0.0.1:8010','environment':'qa','release':'qa-g-ci-1'})
print('ci-results merged on plain',s,str(r)[:300])
s,r=api('POST',f'/api/projects/{PID}/ci-results',files={'file':('x.jtl',jm_csv,'text/csv')},data={'plan_id':d['plans']['plain']['plan_id'],'target':'http://127.0.0.1:8010','environment':'qa','release':'qa-g-ci-2'})
print('ci-results jmeter on plain',s,str(r)[:300])
s,r=api('POST',f'/api/projects/{PID}/ci-results',files={'file':('x.json','{"metrics":{}}','application/json')},data={'plan_id':'nonexistent','target':'http://127.0.0.1:8010','environment':'qa','release':'x'})
print('ci-results bad plan',s,str(r)[:300])
# plan from result
for name in ['jmeter csv','gatling log','locust stats','k6 merged 2 machines']:
    s,r=out[name]
    if s==200:
        s2,p=api('POST',f"/api/plans/{r['plan_id']}/plan-from-result")
        print('plan-from-result',name,s2,str(p)[:300])
