"""PerfAgent's own JSON reading must not use orjson while its advisories are unfixed."""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "perfagent"


def test_no_perfagent_module_imports_orjson():
    offenders = []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(name.split(".")[0] == "orjson" for name in names):
                offenders.append(str(path.relative_to(SRC)))
    assert offenders == []


def test_loads_reads_what_older_versions_wrote():
    from perfagent import fastjson

    assert fastjson.loads(b'{"a": [1, 2.5, null]}') == {"a": [1, 2.5, None]}
    assert str(fastjson.loads('{"x": NaN}')["x"]) == "nan"
