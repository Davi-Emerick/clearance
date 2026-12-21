import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("clearance")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches X-Request-ID and X-Process-Time-Ms headers and emits structured JSON logs."""

    async def dispatch(self, request: Request, call_next) -> Response:
        incoming = (request.headers.get("x-request-id") or "").strip()
        request_id = incoming if incoming and len(incoming) <= 64 else uuid4().hex[:16]
        request.state.request_id = request_id
        started = perf_counter()
        response = await call_next(request)
        elapsed_ms = max(0, int((perf_counter() - started) * 1000))
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        if logger.isEnabledFor(logging.INFO):
            logger.info(
                json.dumps({
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "latency_ms": elapsed_ms,
                })
            )
        return response
