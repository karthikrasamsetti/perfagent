import sqlite3, sys, json, subprocess, tempfile
from pathlib import Path
from perfagent.contracts.load_model import LoadModel
from perfagent.gitexport import build_framework, publish, GitTarget
from perfagent.gitexport.importer import scan_repo, import_test
db=sqlite3.connect(sys.argv[1]); bare=sys.argv[2]
plans=json.load(open(sys.argv[3]))['plans']
for key in ['plain','made_rows','bypass']:
    sid=plans[key]['scripts']['k6']['script_id']; pid=plans[key]['plan_id']
    lm,=db.execute("select load_model_json from script_snapshots where script_id=?",(sid,)).fetchone()
    model=LoadModel.model_validate_json(lm)
    def build(repo, model=model, key=key, sid=sid, pid=pid):
        r=build_framework(repo, framework_name='qa-g-fw', test_name=key.replace('_','-'), model=model, plan_id=pid, script_id=sid, data_file=None, include_data=False, ci=['github','azure'])
        print(key,'warnings',r.warnings,'secrets',r.required_secrets); return r.files
    t=GitTarget(repo_url='file://'+bare, branch='main', allow_local=True)
    pub=publish(t, build, f'perf: {key}'); print(key,'pushed',pub.commit,pub.changed)
# re-push identical -> unchanged
sid=plans['plain']['scripts']['k6']['script_id']; lm,=db.execute("select load_model_json from script_snapshots where script_id=?",(sid,)).fetchone()
model=LoadModel.model_validate_json(lm)
pub=publish(GitTarget(repo_url='file://'+bare, allow_local=True), lambda repo: build_framework(repo, framework_name='qa-g-fw', test_name='plain', model=model, plan_id=plans['plain']['plan_id'], script_id=sid, ci=['github','azure']).files, 'again')
print('repush changed?',pub.changed)
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['git','clone','-q',bare,tmp],check=True)
    head=subprocess.check_output(['git','-C',tmp,'rev-parse','HEAD'],text=True).strip()
    sc=scan_repo(Path(tmp),head); print('scan frameworks',[ (f.framework if hasattr(f,'framework') else f) for f in sc.frameworks][:5] if hasattr(sc,'frameworks') else sc)
    it=import_test(Path(tmp),'qa-g-fw','bypass'); print('import bypass: missing secrets',getattr(it,'missing_secrets',None),'warnings',getattr(it,'warnings',None))
    print('roundtrip equal (bypass)', it.load_model.model_dump()==LoadModel.model_validate_json(db.execute("select load_model_json from script_snapshots where script_id=?",(plans['bypass']['scripts']['k6']['script_id'],)).fetchone()[0]).model_dump() if hasattr(it,'load_model') else it)
    print(subprocess.check_output(['git','-C',tmp,'log','--format=%an <%ae> %s'],text=True))
