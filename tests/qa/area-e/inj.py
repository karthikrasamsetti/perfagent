import sys, os, json, re, pathlib
_out = os.path.join(os.environ.get("QA_OUT", "/tmp/perfagent-qa/out"), "area-e")
os.makedirs(_out, exist_ok=True)
os.chdir(_out)  # outputs go outside the repo
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.abspath("inj.db")
sys.path.insert(0, os.path.join(os.environ.get("QA_REPO") or str(pathlib.Path(__file__).resolve().parents[3]), "src"))
from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render, supported_tools
MARK = "PWNED_QA_E"
js = f'"+(globalThis.{MARK}=1)+"'
pays = {
 "dq": f'a"+{MARK}+"b', "sq": f"a'+{MARK}+'b", "bt": f"a`+${{{MARK}}}+`b", "nl": f"a\n{MARK}()\n//", "tpl": "${" + MARK + "}",
 "jm_groovy": "${__groovy(" + MARK + ")}", "jm_fn": "${__javaScript(" + MARK + ")}", "scala": f'a"); {MARK}(); ("b', "scala_tq": f'a"""; {MARK}; """b',
 "rf": "${randomFrom(a\"+" + MARK + "+\"b,c)}", "xml": f"</stringProp><{MARK}/>", "close": f"*/ {MARK} /*", "dollar_brace": "#{" + MARK + "}",
}
base = {"target_base_url": "https://shop.example.com", "environment": "staging",
        "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 3}]},
        "thresholds": [{"metric": "p95_ms", "op": "<", "value": 500}]}
tools = supported_tools(); print("tools", tools)
report = {}
for key, p in pays.items():
    m = {**base, "test_name": p, "scenarios": [{"name": p, "steps": [
        {"name": p, "method": "POST", "path": "/x/" + p, "headers": {"X-A": p, p[:20].replace("\n"," ") or "h": "v"},
         "query_params": {"q": p}, "body": {"k": p, p: "v"}},
        {"name": "raw", "method": "POST", "path": "/r", "body_format": "raw", "raw_body": p, "content_type": "text/plain"}]}]}
    try:
        model = LoadModel.model_validate(m)
    except Exception as e:
        report[key] = "model rejected: " + str(e)[:100]; continue
    for t in tools:
        try:
            fname, script = render(model, t)
        except Exception as e:
            report[f"{key}/{t}"] = "render error " + type(e).__name__ + str(e)[:80]; continue
        open(f"gen_{key}_{t}.txt", "w").write(script)
        # Find lines with the marker that are not obviously inside a string literal
        lines = [l.strip()[:160] for l in script.splitlines() if MARK in l]
        report[f"{key}/{t}"] = lines[:4]
json.dump(report, open("inj_out.json", "w"), indent=1)
for k, v in report.items(): print(k, "=>", v)

# ---- analysis ----
import io, tokenize, subprocess, glob
def py_code_marks(src):
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.NAME and MARK in tok.string: out.append(tok.start)
            if tok.type == tokenize.FSTRING_MIDDLE if hasattr(tokenize, "FSTRING_MIDDLE") else False: pass
    except Exception as e:
        return ["TOKENIZE ERROR " + str(e)[:60]]
    try: compile(src, "x", "exec")
    except SyntaxError as e: out.append("SYNTAX " + str(e)[:80])
    return out
def js_code_marks(src):
    # minimal JS lexer: strings, template literals (with ${} code), comments, regex not handled
    out = []; i = 0; n = len(src); stack = []
    def scan_code(i, end_on_brace=False):
        depth = 0
        while i < n:
            ch = src[i]
            if src.startswith("//", i): i = src.find("\n", i); i = n if i < 0 else i; continue
            if src.startswith("/*", i): j = src.find("*/", i + 2); i = n if j < 0 else j + 2; continue
            if ch in "'\"":
                j = i + 1
                while j < n and src[j] != ch:
                    if src[j] == "\\": j += 1
                    if src[j] == "\n": out.append("UNTERMINATED STRING @%d" % i); break
                    j += 1
                i = j + 1; continue
            if ch == "`":
                j = i + 1
                while j < n and src[j] != "`":
                    if src[j] == "\\": j += 2; continue
                    if src.startswith("${", j): j = scan_code(j + 2, True); continue
                    j += 1
                i = j + 1; continue
            if ch == "{": depth += 1
            if ch == "}":
                if end_on_brace and depth == 0: return i + 1
                depth -= 1
            if src.startswith(MARK, i): out.append("CODE @%d: %s" % (i, src[max(0,i-40):i+30].replace("\n"," ")))
            i += 1
        return i
    scan_code(0)
    return out
def scala_code_marks(src):
    out = []; i = 0; n = len(src)
    while i < n:
        if src.startswith('"""', i):
            interp = i > 0 and src[i-1].isalpha()
            j = src.find('"""', i + 3); seg = src[i+3:j]
            if interp and ("$" + MARK in seg or "${" in seg and MARK in seg): out.append("INTERP " + seg[:60])
            i = j + 3; continue
        if src[i] == '"':
            interp = i > 0 and src[i-1].isalpha()
            j = i + 1
            while j < n and src[j] != '"':
                if src[j] == "\\": j += 1
                if src[j] == "\n": out.append("UNTERMINATED @%d" % i); break
                j += 1
            seg = src[i+1:j]
            if interp and ("$" + MARK in seg or ("${" in seg and MARK in seg)): out.append("INTERP " + seg[:60])
            i = j + 1; continue
        if src.startswith("//", i): i = src.find("\n", i); i = n if i < 0 else i; continue
        if src.startswith("/*", i): i = src.find("*/", i) + 2; continue
        if src.startswith(MARK, i): out.append("CODE: " + src[max(0,i-40):i+30].replace("\n", " "))
        i += 1
    return out
def jmx_marks(src):
    out = []
    import xml.dom.minidom
    try: xml.dom.minidom.parseString(src)
    except Exception as e: out.append("XML PARSE ERROR " + str(e)[:60])
    for fn in ("__groovy", "__javaScript", "__jexl", "__BeanShell", "__jexl3"):
        for mm in re.finditer(r"\$\{" + fn + r"\(", src): out.append("JMETER FUNC " + src[mm.start():mm.start()+50])
    if "<" + MARK in src: out.append("XML ELEMENT INJECTED")
    return out
summary = {}
for f in sorted(glob.glob("gen_*_*.txt")):
    key, tool = f[4:-4].rsplit("_", 1)
    src = open(f).read()
    if tool == "k6":
        r = js_code_marks(src)
        chk = subprocess.run(["node", "--check", "--input-type=module"], input=src, capture_output=True, text=True)
        if chk.returncode: r.append("NODE SYNTAX: " + chk.stderr.strip().splitlines()[-1][:100] if chk.stderr.strip() else "NODE ERR")
    elif tool == "locust": r = py_code_marks(src)
    elif tool == "gatling": r = scala_code_marks(src)
    else: r = jmx_marks(src)
    if r: summary[f] = r[:3]
print("=== INJECTION FINDINGS ===")
for k, v in summary.items(): print(k, v)
