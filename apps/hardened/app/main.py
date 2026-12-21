"""Expense Claims API, HARDENED version. Each planted flaw of the vulnerable app is fixed; see Chapter 5."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import auth, claims, imports

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("claims")

# F07 fix (A02:2025 Security Misconfiguration): debug mode is off.
app = FastAPI(title="Expense Claims API (hardened)", version="1.0.0", debug=False)
app.include_router(auth.router)
app.include_router(imports.router)
app.include_router(claims.router)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """F07 fix: the details of an unexpected error go to the server log, never to the caller."""
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check: answers 'ok' while the process is running."""
    return {"status": "ok"}
