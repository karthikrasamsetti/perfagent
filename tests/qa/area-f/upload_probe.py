import os, sys, time, threading, urllib.request, subprocess, json, statistics
B=os.environ.get("QA_BASE", "http://127.0.0.1:8091")
def probe(stop, out):
    while not stop.is_set():
        t=time.perf_counter()
        urllib.request.urlopen(B+'/api/workspace/session').read()
        out.append((time.perf_counter()-t)*1000); time.sleep(0.05)
def run(cmd):
    stop=threading.Event(); lat=[]; th=threading.Thread(target=probe,args=(stop,lat)); th.start(); time.sleep(0.5)
    base=list(lat); t=time.perf_counter()
    r=subprocess.run(cmd,capture_output=True,text=True); el=(time.perf_counter()-t)*1000
    stop.set(); th.join()
    during=lat[len(base):]
    return el, r.stdout[:300], max(during) if during else None, statistics.median(base) if base else None
for f in sys.argv[1:]:
    for i in range(3):
        el,out,mx,b=run(['curl','-s','-w','\\n%{http_code}','-F',f'file=@{f};filename=QA-F-{f}','-H','Accept: application/json',B+'/api/data'])
        print(json.dumps({'file':f,'ms':round(el),'probe_baseline_med':b and round(b,1),'probe_max_during':mx and round(mx),'resp':out[-200:]}))
