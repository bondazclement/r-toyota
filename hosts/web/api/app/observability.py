"""Métriques Prometheus et journal d'accès (SPEC §10)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

log = structlog.get_logger("orphee.api")


def install_observability(app: FastAPI) -> None:
    registry = CollectorRegistry()
    requests_total = Counter(
        "orphee_http_requests_total",
        "Requêtes HTTP par méthode, route et statut",
        ["method", "route", "status"],
        registry=registry,
    )
    request_duration = Histogram(
        "orphee_http_request_duration_seconds",
        "Durée des requêtes HTTP",
        ["method", "route"],
        registry=registry,
    )

    @app.middleware("http")
    async def _observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        route = request.scope.get("route")
        route_path = getattr(route, "path", request.url.path)
        requests_total.labels(request.method, route_path, str(response.status_code)).inc()
        request_duration.labels(request.method, route_path).observe(duration)
        log.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round(duration * 1000, 2),
        )
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
