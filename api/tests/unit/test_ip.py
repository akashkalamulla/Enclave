"""Who is asking? Nobody can make up an address, and an address counts in the same form everywhere (D39)."""

import pytest
from browser import Browser
from fastapi import FastAPI

from enclave.ip import THIS_PC, VisitorIp, counted_ip, ip_of

# The way from the phone: Tailscale Serve writes the address of the phone and talks to the gateway of Docker,
# the gateway talks to Caddy, and Caddy to the server
CADDY = "172.18.0.5"
GATEWAY = "172.18.0.1"
PHONE = "100.101.102.103"
STRANGER = "203.0.113.7"
MADE_UP = "198.51.100.66"


def test_a_device_behind_caddy_counts_by_itself() -> None:
    assert ip_of(CADDY, [f"{PHONE}, {GATEWAY}"]) == PHONE


def test_who_is_connected_directly_can_say_nothing_about_others() -> None:
    assert ip_of(STRANGER, [MADE_UP]) == STRANGER


def test_what_a_visitor_has_written_into_the_header_is_never_read() -> None:
    assert ip_of(CADDY, [f"{MADE_UP}, {STRANGER}, {GATEWAY}"]) == STRANGER


@pytest.mark.parametrize("lines", [[MADE_UP, f"{STRANGER}, {GATEWAY}"], [f"{MADE_UP}, {STRANGER}", GATEWAY]])
def test_two_lines_of_the_header_are_one(lines: list[str]) -> None:
    assert ip_of(CADDY, lines) == STRANGER


def test_vite_writes_our_addresses_in_the_form_of_ipv6() -> None:
    assert ip_of("::ffff:172.18.0.4", [f"{PHONE}, ::ffff:{GATEWAY}"]) == PHONE


@pytest.mark.parametrize(
    ("peer", "forwarded"),
    [
        ("127.0.0.1", []),
        ("::1", []),
        (CADDY, [GATEWAY]),
        (CADDY, []),
        (CADDY, [""]),
        (CADDY, [f", {GATEWAY}"]),
        (CADDY, [f"{MADE_UP}, rubbish, {GATEWAY}"]),
        (None, [MADE_UP]),
        ("testclient", [MADE_UP]),
    ],
)
def test_everything_else_is_this_pc(peer: str | None, forwarded: list[str]) -> None:
    """Rubbish too. Otherwise somebody here could get a new address with each request."""
    assert ip_of(peer, forwarded) == THIS_PC


@pytest.mark.parametrize("ours", ["127.255.255.255", "172.16.0.0", "172.31.255.255", "192.168.255.255"])
def test_this_pc_and_docker_may_tell_an_address(ours: str) -> None:
    assert ip_of(CADDY, [f"{STRANGER}, {ours}"]) == STRANGER


@pytest.mark.parametrize(
    "other", ["10.0.0.1", "172.15.255.255", "172.32.0.0", "192.169.0.0", PHONE, "fd7a:115c:a1e0::5"]
)
def test_nobody_else_may(other: str) -> None:
    """Also no device in Tailscale. All of them would count as one then."""
    assert ip_of(CADDY, [f"{MADE_UP}, {other}"]) == other


@pytest.mark.parametrize(
    ("text", "form"),
    [
        (STRANGER, STRANGER),
        (f"::ffff:{STRANGER}", STRANGER),
        # One visitor from the internet owns the whole network
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("2001:DB8:1:2::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::9", "2001:db8:1:3::/64"),
        # In Tailscale, each device has one address
        ("fd7a:115c:a1e0::5", "fd7a:115c:a1e0::5"),
        ("fd7a:115c:a1e0:ab12::6", "fd7a:115c:a1e0:ab12::6"),
        ("fd7a:115c:a1e1::6", "fd7a:115c:a1e1::/64"),
    ],
)
def test_the_form_that_counts(text: str, form: str) -> None:
    assert counted_ip(text) == form
    assert counted_ip(form) == form


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "abc",
        "1",
        f"{STRANGER}:80",
        f"{STRANGER}/24",
        "203.0.113.007",
        "2001:db8::/48",
        # After the % could stand anything, and it would get into the log
        "fe80::1%eth0",
        "fd7a:115c:a1e0::5%www.example.com",
    ],
)
def test_this_is_no_address(text: str) -> None:
    assert counted_ip(text) is None


async def test_a_route_asks_for_it_by_its_type() -> None:
    app = FastAPI()

    @app.get("/api/v1/who")
    async def who(ip: VisitorIp) -> str:
        return ip

    assert (await Browser(app, STRANGER).get("/who")).json() == STRANGER
    assert (await Browser(app, "2001:db8:1:2:3:4:5:6").get("/who")).json() == "2001:db8:1:2::/64"
