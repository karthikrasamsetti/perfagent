import os, pathlib, sys
sys.path.insert(0, os.path.join(os.environ.get("QA_REPO") or str(pathlib.Path(__file__).resolve().parents[3]), "src"))
from perfagent.data.filenames import safe_runner_data_filename
from perfagent.contracts.load_model import LoadModel
for n in ["../../etc/passwd", "..\\..\\x.csv", "/etc/passwd", "a/../b.csv", "%2e%2e%2fx.csv", "x.csv\x00.js", "LOADTEST.JS", "loadtest.js.", "C:\\x.csv", "..", ".", "", "x" * 300 + ".csv", "con.csv", "u\u202esv.csv", "a\nb.csv", "-rf.csv", ".env"]:
    try: print(repr(n[:40]), "->", repr(safe_runner_data_filename(n)))
    except Exception as e: print(repr(n[:40]), "-> REJECT", str(e)[:60])
base = {"target_base_url": "https://shop.example.com", "scenarios": [{"name": "s", "steps": [{"name": "a", "path": "/"}]}], "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 1}]}}
for sf in ["../../x.js", "/tmp/x.js", "a/b.js", "x.js", "..js", ".bashrc.js", "x\n.js"]:
    try: print("script_filename", repr(sf), "->", repr(LoadModel.model_validate({**base, "script_filename": sf}).script_filename))
    except Exception as e: print("script_filename", repr(sf), "-> REJECT", str(e).splitlines()[-1][:80] if str(e) else e)
