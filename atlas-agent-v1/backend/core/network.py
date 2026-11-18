"""How Atlas connects to the internet: over IPv4.

Found 2026-11-05: on this office network IPv6 connections to some servers never answer (Saskatchewan's map service,
gis.saskatchewan.ca, and openrouter.ai: both answer over IPv4 in ~0.2 s). Python tries a host's IPv6 addresses first
and each failed attempt waits ~20 s, so an update spent ~80 s per Saskatchewan page (hours for the source) and the
status page waited 30 s on the free-requests check. Every source Atlas uses has IPv4 addresses (Petrinex, AER and the
federal sites have only those), so Atlas resolves IPv4 only: for `requests` / urllib3 (every download, the quota check)
and for the LLM client (httpx). Set ATLAS_IPV6=1 in .env to let the system choose again."""
import os
import socket

IPV4_ANY = "0.0.0.0"  # binding to it makes httpx connect over IPv4


def _ipv6_allowed(env):
    return str(env.get("ATLAS_IPV6", "")).strip().lower() in ("1", "yes", "true", "on")


def prefer_ipv4(env=None):
    """Make every `requests` / urllib3 connection resolve IPv4 addresses only. Returns True if applied (False when
    ATLAS_IPV6 is set)."""
    if env is None:
        env = os.environ
    if _ipv6_allowed(env):
        return False
    import urllib3.util.connection as connection
    connection.allowed_gai_family = lambda: socket.AF_INET
    return True


def http_client(timeout, env=None):
    """An httpx client (for the LLM's OpenAI-compatible client) that connects over IPv4, unless ATLAS_IPV6 is set."""
    import httpx
    if env is None:
        env = os.environ
    local = IPV4_ANY
    if _ipv6_allowed(env):
        local = None  # let the system choose
    return httpx.Client(timeout=timeout, transport=httpx.HTTPTransport(local_address=local))
