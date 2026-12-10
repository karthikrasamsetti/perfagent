"""Every server log line carries a time, including the web server's own lines."""

import json
import logging

from perfagent import logging_config


def test_web_server_lines_get_the_same_timestamped_format(tmp_path, monkeypatch):
    access = logging.getLogger("uvicorn.access")
    access.addHandler(logging.StreamHandler())  # what uvicorn installs before the app loads
    access.propagate = False
    # Earlier tests may leave this logger disabled or quiet; start from what a server has.
    monkeypatch.setattr(access, "disabled", False)
    monkeypatch.setattr(access, "level", logging.NOTSET)
    logging.disable(logging.NOTSET)
    monkeypatch.setattr(logging_config, "_configured", False)
    logging_config.configure(log_dir=str(tmp_path))

    assert access.handlers == [] and access.propagate
    access.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:5000", "GET", "/api/health", "1.1", 200)
    for handler in logging.getLogger().handlers:
        handler.flush()
    line = json.loads((tmp_path / "perfagent.log").read_text().strip().splitlines()[-1])
    assert line["timestamp"].endswith("Z") and "GET /api/health" in line["event"]
