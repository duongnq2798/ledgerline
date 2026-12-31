"""Can the validator reach this miner? Our site looks from outside, at the caller's own address."""

from __future__ import annotations

import ipaddress
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

SITE = "https://ledgerlinesubnet.com"
REASONS = ("refused", "timeout", "not_a_miner", "unsupported_address")


@dataclass(frozen=True)
class Reach:
    ok: bool
    ip: str = ""
    reason: str = ""  # one of REASONS, or "unknown" when the site could not say


def public_ipv4(text: str) -> str | None:
    """The address in its plain form when the validator can use it, else None."""
    try:
        ip = ipaddress.IPv4Address(text.strip())
    except ValueError:
        return None
    return str(ip) if ip.is_global and not ip.is_multicast and not ip.is_reserved else None


def look(port: int, site: str = SITE, *, transport: httpx.BaseTransport | None = None) -> Reach:
    """POST /api/reach. The body names the port only; the site takes the address from the
    connection, so the request must leave over IPv4 (rounds use the IPv4 address on chain)."""
    t = transport or httpx.HTTPTransport(local_address="0.0.0.0")
    try:
        with httpx.Client(transport=t, timeout=20) as c:
            r = c.post(f"{site}/api/reach", json={"port": port})
            got = r.json() if r.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        got = {}
    if not isinstance(got, dict) or not isinstance(got.get("ok"), bool):
        return Reach(False, "", "unknown")
    ip = public_ipv4(str(got.get("ip", "")))
    if got["ok"] and ip:
        return Reach(True, ip)
    reason = got.get("reason")
    return Reach(False, ip or "", reason if reason in REASONS else "unknown")


def is_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def firewall_commands(port: int, *, which: Callable[[str], str | None] = shutil.which,
                     run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                     ufw_conf: Path = Path("/etc/ufw/ufw.conf")) -> list[list[str]]:
    """The commands (without sudo) that open the port in this machine's own firewall, when one we
    know is switched on. Looks only."""
    if which("ufw"):
        try:
            if re.search(r"^ENABLED=yes\s*$", ufw_conf.read_text(encoding="utf-8"), re.MULTILINE):
                return [["ufw", "allow", f"{port}/tcp"]]
        except OSError:
            pass
    if which("firewall-cmd"):
        try:
            up = run(["firewall-cmd", "--state"], capture_output=True, check=False, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return []
        if up.returncode == 0:
            add = f"--add-port={port}/tcp"  # for now, and again after a restart
            return [["firewall-cmd", add], ["firewall-cmd", "--permanent", add]]
    return []


def advice(got: Reach, port: int, *, wsl: bool | None = None, mac: bool = sys.platform == "darwin"
           ) -> list[str]:
    """What to open, in the order to try it."""
    if got.reason == "unsupported_address":
        return [("Your connection has no public IPv4 address of its own that the site can see. The "
                "validator needs one: use a small Linux server, or ask your provider for one.")]
    if got.reason == "not_a_miner":
        return [(f"Something else answers on {got.ip}:{port}. If your router forwards the port, "
                "check that it forwards to this machine.")]
    out = [(f"The provider's panel (cloud server): allow inbound TCP {port} from anywhere, in the "
           "\"security group\", \"firewall\" or \"network\" section.")]
    if mac:
        out.append("This Mac: System Settings > Network > Firewall must let incoming connections "
                   "to Python through.")
    if wsl if wsl is not None else is_wsl():
        out.append(f"WSL2: forward TCP {port} from Windows to WSL2 and allow it in the Windows "
                   "firewall: https://learn.microsoft.com/windows/wsl/networking")
    out.append(f"At home: forward TCP {port} on the router to this machine. Some home providers "
               "share one address between customers, and then forwarding cannot work: use a small "
               "Linux server.")
    return out
