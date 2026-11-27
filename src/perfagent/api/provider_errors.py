"""Provider failures that keep the upstream HTTP status for the reconciler's retry policy."""

from fastapi import HTTPException


class UpstreamError(HTTPException):
    """An HTTPException raised for a GitHub or Azure response, or ``upstream=None`` when unreachable."""

    def __init__(self, status_code: int, detail: str, *, upstream: int | None, retry_after: float | None = None):
        super().__init__(status_code, detail)
        self.upstream = upstream
        self.retry_after = retry_after


def retry_after(response) -> float | None:
    """Seconds a rate-limited response asks callers to wait, if it says so."""
    value = response.headers.get("retry-after")
    try:
        return max(0.0, float(value)) if value is not None else None
    except ValueError:
        return None


def rate_limited(response) -> bool:
    # GitHub reports primary and secondary rate limits as 403 with these headers.
    return response.status_code == 429 or (
        response.status_code == 403
        and (response.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in response.headers)
    )
