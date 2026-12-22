import json,sys,statistics as st
for mode in sys.argv[1:]:
    rows=[json.loads(l) for l in open(f'routes-{mode}.log') if l.startswith('{')]
    print('==',mode)
    names=[]; [names.append(r['name']) for r in rows if r['name'] not in names]
    for n in names:
        rs=[r for r in rows if r['name']==n]
        med=lambda k: round(st.median([r[k] or 0 for r in rs]))
        print(f"{n:12} ready {med('ready'):6} ttfb {med('ttfb'):4} dcl {med('dcl'):5} load {med('load'):5} lcp {med('lcp'):6} LT {med('longTasks'):2}/{med('longTaskMs'):4}ms max {med('maxLong'):4} api {med('apiCalls'):3}/{med('uniqueApi'):3} js {rs[0]['bytes']['js']//1024}K css {rs[0]['bytes']['css']//1024}K apiB {rs[0]['bytes']['api']//1024}K heap {med('heap')//1048576}MB dups {rs[0]['dups']} url {rs[0]['url'][22:80]}")
