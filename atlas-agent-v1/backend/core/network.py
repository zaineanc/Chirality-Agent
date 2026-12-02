"""How Atlas connects to the internet: over IPv4.

Found 2026-11-05: on this office network IPv6 connections to some servers never answer (Saskatchewan's map service,
gis.saskatchewan.ca, answers over IPv4 in ~0.2 s). Python tries a host's IPv6 addresses first and each failed attempt
waits ~20 s, so an update spent ~80 s per Saskatchewan page (hours for the source). Every source Atlas uses has IPv4
addresses (Petrinex, AER and the federal sites have only those), so Atlas resolves IPv4 only for `requests` / urllib3
(every download). Set ATLAS_IPV6=1 in .env to let the system choose again."""
import os
import socket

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

