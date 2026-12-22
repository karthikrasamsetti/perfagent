"""Addresses the client can allow-list so their bot protection lets the load through (F6).

- Hosted or managed PerfAgent: the operator lists the load machines' addresses in
  PERFAGENT_EGRESS_ADDRESSES (comma-separated addresses or ranges).
- Local: this computer's public address is looked up only when the user asks, with one request
  to the echo service named here (the UI names it before the click).
- CI runners and regions: hosted runners use wide ranges that change, so the advice is the
  bypass header, or self-hosted runners with fixed addresses.
"""

from __future__ import annotations

import ipaddress

import httpx

ECHO_SERVICE = "https://api.ipify.org"
CI_NOTE = (
    "Hosted GitHub, Azure DevOps and GitLab runners use wide address ranges that change. Ask the client "
    "for a bypass header instead, or run the test on self-hosted runners with fixed addresses."
)


def configured_addresses(value: str) -> list[str]:
    """The operator's addresses or ranges, checked; anything that does not parse is left out."""
    out = []
    for item in (value or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            out.append(
                str(ipaddress.ip_network(item, strict=False)) if "/" in item else str(ipaddress.ip_address(item))
            )
        except ValueError:
            continue
    return list(dict.fromkeys(out))


def lookup_public_address(timeout: float = 5.0) -> str:
    """This computer's public address, from one request to ECHO_SERVICE. Empty when it fails."""
    try:
        reply = httpx.get(ECHO_SERVICE, timeout=timeout, follow_redirects=False)
        address = reply.text.strip() if reply.is_success else ""
        return str(ipaddress.ip_address(address))
    except (httpx.HTTPError, ValueError):
        return ""


def load_addresses(*, hosted: bool, configured: str, lookup: bool = False) -> dict:
    addresses = configured_addresses(configured)
    looked_up = ""
    if lookup and not hosted:
        looked_up = lookup_public_address()
    if hosted:
        message = (
            "Ask the client to allow these addresses."
            if addresses
            else "Your PerfAgent operator has not listed the load machines' addresses yet."
        )
    elif looked_up:
        message = "This computer's public address. It can change on home and office networks."
    elif lookup:
        message = f"Could not reach {ECHO_SERVICE}. Check the network, or ask your IT team for the address."
    else:
        message = f"Find this computer's address with one request to {ECHO_SERVICE}."
    return {
        "mode": "hosted" if hosted else "local",
        "addresses": addresses + ([looked_up] if looked_up and looked_up not in addresses else []),
        "looked_up": bool(looked_up),
        "echo_service": ECHO_SERVICE,
        "message": message,
        "ci_note": CI_NOTE,
    }
