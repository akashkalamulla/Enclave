"""Who is asking? Who may tell us the address of a visitor, and the form in which an address counts (D39)."""

from collections.abc import Sequence
from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address, ip_network
from typing import Annotated

from fastapi import Depends
from fastapi.requests import HTTPConnection

# The PC where Enclave runs
THIS_PC = "127.0.0.1"

# This PC, and the networks that Docker makes. Nobody else can come from there, so these may say for whom
# they ask. The same list is in the Caddyfile. It holds as long as only Tailscale Serve stands in front of
# Caddy. With something else there, both lists must change, or everybody can make up an address
_OURS = [ip_network(net) for net in ("127.0.0.0/8", "::1/128", "172.16.0.0/12", "192.168.0.0/16")]

# From the internet, one visitor owns a whole network of this size. In Tailscale, each device has one address
_OF_ONE_VISITOR = "/64"
_TAILSCALE = IPv6Network("fd7a:115c:a1e0::/48")


def ip_of(peer: str | None, forwarded: Sequence[str]) -> str:
    """The address of the visitor, in the form that counts.

    `peer` is who is really connected, `forwarded` are the lines of X-Forwarded-For. Each part on the way
    adds who talked to it, at the right end. So we go back from there, as long as we stand at one of ours.
    The first address that is not ours is the visitor. What is left of it, they can have written themselves.
    """
    said = ",".join(forwarded).split(",")
    address = _read(peer or "")
    while address is not None and _is_ours(address) and said:
        address = _read(said.pop())
    return THIS_PC if address is None or _is_ours(address) else _form(address)


def counted_ip(text: str) -> str | None:
    """The form in which this address counts, or None when it is none. It also takes what it gives back."""
    address = _read(text.removesuffix(_OF_ONE_VISITOR) if ":" in text else text)
    return None if address is None else _form(address)


def _read(text: str) -> IPv4Address | IPv6Address | None:
    try:
        address = ip_address(text.strip())
    except ValueError:
        return None
    if isinstance(address, IPv6Address):
        # Behind a % could stand any text, and it would get into the log
        return None if address.scope_id else address.ipv4_mapped or address
    return address


def _is_ours(address: IPv4Address | IPv6Address) -> bool:
    return any(address in network for network in _OURS)


def _form(address: IPv4Address | IPv6Address) -> str:
    if isinstance(address, IPv4Address) or address in _TAILSCALE:
        return str(address)
    return str(ip_network(f"{address}{_OF_ONE_VISITOR}", strict=False))


async def _visitor_ip(connection: HTTPConnection) -> str:
    peer = connection.client.host if connection.client else None
    return ip_of(peer, connection.headers.getlist("x-forwarded-for"))


VisitorIp = Annotated[str, Depends(_visitor_ip)]
