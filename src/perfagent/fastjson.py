"""One place to read stored JSON (saved reports, plans, k6 output lines).

This used orjson for speed. orjson 3.13.0 has four advisories with no fixed release
(PYSEC-2026-4403 to 4406). One of them (4403) lets a crafted key poison the decoder's
key cache, so a later document in the same process can get a wrong field. In hosted mode
that would let one organization's imported result corrupt another's reports. Until a
fixed orjson ships, this reads with the standard library. It costs about 0.1 ms per
45 KB report (measured 17 Dec 2026). Every caller goes through ``loads``, so switching
back is a one-line change once a fix is released and audited.
"""

from __future__ import annotations

import json
from typing import Any


def loads(text: str | bytes) -> Any:
    return json.loads(text)


__all__ = ["loads"]
