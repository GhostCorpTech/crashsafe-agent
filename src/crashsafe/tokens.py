"""Token helpers without web dependencies. A worker imports them on every start."""

import hashlib


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def bearer(header: str | None) -> str:
    if header and header.startswith("Bearer ") and 0 < len(header[7:]) <= 256:
        return header[7:]
    return ""
