import hashlib
from secrets import compare_digest

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def bearer(header: str | None) -> str:
    if header and header.startswith("Bearer ") and 0 < len(header[7:]) <= 256:
        return header[7:]
    return ""


def require_token(header: str | None, expected: str) -> None:
    if not expected or not compare_digest(digest(bearer(header)), digest(expected)):
        raise HTTPException(401, "unauthorized")


def storage_errors(app: FastAPI) -> None:
    async def unavailable(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "storage_unavailable"}, status_code=503)

    app.add_exception_handler(psycopg.OperationalError, unavailable)
    app.add_exception_handler(psycopg.errors.LockNotAvailable, unavailable)
    app.add_exception_handler(PoolTimeout, unavailable)
