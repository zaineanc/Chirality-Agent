# Atlas connects over IPv4 (backend/core/network.py: IPv6 doesn't answer on some networks); .env is loaded first
# (core/config.py) so ATLAS_IPV6 there is seen
from .core import config as _config  # noqa: F401
from .core.network import prefer_ipv4 as _prefer_ipv4

_prefer_ipv4()
