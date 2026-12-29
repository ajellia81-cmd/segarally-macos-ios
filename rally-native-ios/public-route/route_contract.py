"""Check exact one-object access and integrity before any private game transfer.

Transport is supplied by the approved storage adapter. Requests must not log
URLs, credentials or bodies. Tests provide a synthetic transport only.
"""
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urlsplit


class RouteError(RuntimeError):
    pass


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes
    redirected: bool = False


def validate_target(url, *, host, path):
    try:
        parts = urlsplit(url)
        valid = (
            parts.scheme == "https" and parts.netloc == host and parts.path == path
            and not parts.query and not parts.fragment
        )
    except ValueError:
        valid = False
    if not valid:
        raise RouteError("Unexpected object destination")


def validate_private_input(fetch, *, size, digest):
    anonymous = fetch(False)
    if anonymous.redirected or anonymous.status not in (401, 403, 404):
        raise RouteError("Anonymous denial was not established")
    authorized = fetch(True)
    if authorized.redirected or authorized.status != 200:
        raise RouteError("Authorized input could not be read")
    if len(authorized.body) != size or sha256(authorized.body).hexdigest() != digest:
        raise RouteError("Input integrity mismatch")
    return authorized.body


def check_private_receipt(fetch, expected):
    received = validate_private_input(fetch, size=len(expected), digest=sha256(expected).hexdigest())
    if received != expected:
        raise RouteError("Receipt differs")
