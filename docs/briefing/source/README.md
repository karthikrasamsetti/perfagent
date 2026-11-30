# Briefing source

`build.py` renders `../PerfAgent-Briefing.html` (self-contained, screenshots embedded) and `../PerfAgent-Briefing.pdf` (A4, via headless Chrome). Content lives in `data.py`, `codemap.md` and `template.html`. The cleanup section is read from `docs/status/cleanup-audit.md`.

```bash
# 1. Refresh screenshots (writes PNGs to the folder you choose)
PERFAGENT_SCREENSHOT_DIR=/tmp/shots PERFAGENT_EDGE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tests/ui_smoke.cjs
# 2. Build (macOS: uses sips and Google Chrome)
sed -n '/^\*\*Status/,$p' docs/status/cleanup-audit.md > /tmp/cleanup.md
.venv/bin/python -I docs/briefing/source/build.py . /tmp/shots docs/briefing /tmp/cleanup.md
```
