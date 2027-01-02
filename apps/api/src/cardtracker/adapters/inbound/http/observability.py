import json
import logging
import re
import threading
import time
from collections import defaultdict
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request, Response
from starlette.middleware.base import RequestResponseEndpoint

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_HTTP_SERVER_ERROR = 500
_HISTOGRAM_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

log = logging.getLogger("cardtracker.http")


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None) or request_id_var.get()
        if request_id is not None:
            payload["request_id"] = request_id
        for field in ("method", "path", "status_code", "duration_ms"):
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class MetricsRegistry:
    """Thread-safe Prometheus text-format metrics for HTTP requests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._in_progress = 0
        self._requests_total: dict[tuple[str, str, int], int] = defaultdict(int)
        self._duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._duration_count: dict[tuple[str, str], int] = defaultdict(int)
        self._duration_buckets: dict[tuple[str, str, float], int] = defaultdict(int)

    def inc_in_progress(self) -> None:
        with self._lock:
            self._in_progress += 1

    def dec_in_progress(self) -> None:
        with self._lock:
            self._in_progress = max(0, self._in_progress - 1)

    def observe(self, method: str, path: str, status_code: int, duration_seconds: float) -> None:
        with self._lock:
            self._requests_total[(method, path, status_code)] += 1
            self._duration_sum[(method, path)] += duration_seconds
            self._duration_count[(method, path)] += 1
            for bound in _HISTOGRAM_BUCKETS:
                if duration_seconds <= bound:
                    self._duration_buckets[(method, path, bound)] += 1

    def render_prometheus(self) -> str:
        lines: list[str] = [
            "# HELP http_requests_in_progress Current number of active HTTP requests.",
            "# TYPE http_requests_in_progress gauge",
        ]
        with self._lock:
            lines.append(f"http_requests_in_progress {self._in_progress}")
            lines.extend(
                [
                    "# HELP http_requests_total Total HTTP requests handled.",
                    "# TYPE http_requests_total counter",
                ]
            )
            for (method, path, status), count in sorted(self._requests_total.items()):
                labels = f'method="{method}",path="{path}",status="{status}"'
                lines.append(f"http_requests_total{{{labels}}} {count}")
            lines.extend(
                [
                    "# HELP http_request_duration_seconds HTTP request latency in seconds.",
                    "# TYPE http_request_duration_seconds histogram",
                ]
            )
            for (method, path), total_count in sorted(self._duration_count.items()):
                base_labels = f'method="{method}",path="{path}"'
                for bound in _HISTOGRAM_BUCKETS:
                    bucket_count = self._duration_buckets.get((method, path, bound), 0)
                    lines.append(
                        f'http_request_duration_seconds_bucket{{{base_labels},le="{bound}"}} '
                        f"{bucket_count}"
                    )
                lines.append(
                    f'http_request_duration_seconds_bucket{{{base_labels},le="+Inf"}} {total_count}'
                )
                total_sum = self._duration_sum[(method, path)]
                lines.append(f"http_request_duration_seconds_sum{{{base_labels}}} {total_sum:.6f}")
                lines.append(f"http_request_duration_seconds_count{{{base_labels}}} {total_count}")
        return "\n".join(lines) + "\n"


def configure_logging() -> None:
    """Attach a JSON stream handler to the app logger if none is configured."""
    logger = logging.getLogger("cardtracker")
    if logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def resolve_request_id(raw: str | None) -> str:
    if raw and _SAFE_REQUEST_ID_RE.fullmatch(raw):
        return raw
    return str(uuid4())


def report_unhandled_error(
    webhook_url: str,
    *,
    request_id: str | None,
    method: str,
    path: str,
    exc: BaseException,
) -> None:
    """Log unhandled exceptions and optionally forward to an error-reporting webhook."""
    log.exception(
        "unhandled_exception",
        extra={"request_id": request_id, "method": method, "path": path},
        exc_info=exc,
    )
    if not webhook_url or not webhook_url.startswith(("https://", "http://")):
        return
    payload = {
        "timestamp": datetime.now(UTC).isoformat(),
        "request_id": request_id,
        "method": method,
        "path": path,
        "error_type": type(exc).__name__,
        "error": str(exc),
    }
    try:
        httpx.post(webhook_url, json=payload, timeout=2.0)
    except Exception:
        log.warning("error_report_delivery_failed", extra={"request_id": request_id})


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else request.url.path


def install_request_logging(app: FastAPI, metrics: MetricsRegistry | None = None) -> None:
    @app.middleware("http")
    async def log_requests(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = _HTTP_SERVER_ERROR
        if metrics is not None:
            metrics.inc_in_progress()
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            duration_s = time.perf_counter() - started
            duration_ms = round(duration_s * 1000, 2)
            if metrics is not None:
                metrics.dec_in_progress()
                metrics.observe(request.method, _route_label(request), status_code, duration_s)
            log.info(
                "http_request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_var.reset(token)
