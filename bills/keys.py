"""API keys for the bill watch's keyed channels (D-442): read, held and sent without ever being shown.

What:   get_key(service) returns the key for one of SERVICES, or None: first the macOS Keychain item glassbox-<service>
        (`security find-generic-password -s glassbox-<service> -w`), then the environment variable named in SERVICES.
        The value lives only inside a Key object, whose text forms (str, repr, format, JSON through default=str, logging)
        all read "<glassbox-<service> key: redacted>". Key.header() gives the request header for a service that takes
        one (Open States: X-API-KEY); nothing here puts a key in a URL. redact() removes every loaded key's value from
        any text before it is written, logged or raised. A failed Keychain read raises nothing and records nothing about
        the item beyond "not found".
Why:    A key must never be logged, printed, written to a file, put in a URL that gets logged, or stored in a cache, error
        message or test fixture (coordinator brief, 2026-11-26). Everything in the project runs without any key: the
        watch then uses the committed watch files (bills/watch/*.json), each labelled with its check date.
Usage:  from bills.keys import get_key; k = get_key("openstates"); headers = k.header() if k else None
"""

from __future__ import annotations

import os
import subprocess
import sys

SERVICES = {
    "openstates": {"env": "OPENSTATES_API_KEY", "header": "X-API-KEY"},
    "legiscan": {"env": "LEGISCAN_API_KEY", "header": None},  # LegiScan takes its key only in the query string
    "nysenate": {"env": "NYSENATE_API_KEY", "header": None},
    "indiana": {"env": "INDIANA_API_KEY", "header": None},
}
_LOADED: list[str] = []  # every key value read in this process, for redact(); never written anywhere


class Key:
    """A key whose value cannot be printed, logged or serialised by accident."""

    __slots__ = ("service", "_value")

    def __init__(self, service: str, value: str):
        self.service = service
        self._value = value
        _LOADED.append(value)

    def __repr__(self) -> str:
        return f"<glassbox-{self.service} key: redacted>"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return repr(self)

    def __reduce__(self):  # no pickling into any cache
        raise TypeError("a key is not stored")

    def header(self) -> dict[str, str]:
        """The request header carrying the key, for a service that takes one; refuses a service that does not."""
        name = SERVICES[self.service]["header"]
        if not name:
            raise ValueError(f"{self.service} takes its key only in a URL; the watch does not send it")
        return {name: self._value}


def _keychain(service: str) -> str | None:
    if sys.platform != "darwin":
        return None
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", f"glassbox-{service}", "-w"],
                           capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    v = (r.stdout or "").strip()
    return v if r.returncode == 0 and v else None


def get_key(service: str, *, keychain: bool = True, env: bool = True) -> Key | None:
    """The service's key (Keychain first, then the environment variable unless env is False, as for the daily run,
    which takes keys from the Keychain only), or None when neither holds one."""
    if service not in SERVICES:
        raise KeyError(f"unknown keyed service {service!r}")
    v = _keychain(service) if keychain else None
    if not v and env:
        v = (os.environ.get(SERVICES[service]["env"]) or "").strip() or None
    return Key(service, v) if v else None


def redact(text: str) -> str:
    """The text with every key value read in this process replaced (for anything written, logged or raised)."""
    for v in _LOADED:
        if v:
            text = text.replace(v, "[redacted]")
    return text


def available() -> dict[str, bool]:
    """Which services have a key, without reading any value into the output."""
    return {s: get_key(s) is not None for s in SERVICES}
