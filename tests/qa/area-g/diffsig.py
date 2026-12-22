import sqlite3, sys, difflib, json
from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
db=sqlite3.connect(sys.argv[1]); sid=sys.argv[2]
content,=db.execute("select content from scripts where id=?",(sid,)).fetchone()
lm,=db.execute("select load_model_json from script_snapshots where script_id=?",(sid,)).fetchone()
new=render(LoadModel.model_validate_json(lm),'k6')[1]
print('equal',new==content)
for l in list(difflib.unified_diff(content.splitlines(),new.splitlines(),lineterm=''))[:40]: print(l)
