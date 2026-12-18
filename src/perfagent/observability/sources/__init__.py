"""Server-side metrics from the client's own monitoring (Prometheus, and APM vendors).

Each source turns one vendor's API into the same ``Series`` list, so the report and
the findings do not care where the numbers came from. Nothing here talks to the AI.
"""

from perfagent.observability.sources.base import (  # noqa: F401
    STANDARD_METRICS,
    Series,
    ServerMetricsSource,
    SourceError,
    Window,
)
