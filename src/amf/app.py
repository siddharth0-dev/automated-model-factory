import asyncio
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

import redis.asyncio as redis
import structlog
from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text
from starlette.middleware.base import BaseHTTPMiddleware
from swagger_ui_bundle import swagger_ui_path

from amf.api.v1 import router as v1_router
from amf.broker import publish_one_pending_event
from amf.config import get_settings
from amf.database import SessionFactory, engine
from amf.logging import configure_logging
from amf.models import OutboxEvent, Run, RunAttempt


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid4()))
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if request.url.path == "/docs" or request.url.path.startswith("/docs-assets/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; "
                "script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; "
                "connect-src 'self'; "
                "font-src 'self' data:; "
                "frame-ancestors 'none'"
            )
        else:
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        return response


class InProcessRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, limit: int) -> None:
        super().__init__(app)
        self.limit = limit
        self.window_started = time.monotonic()
        self.request_count = 0

    async def dispatch(self, request: Request, call_next):
        now = time.monotonic()
        if now - self.window_started >= 60:
            self.window_started = now
            self.request_count = 0
        self.request_count += 1
        if self.request_count > self.limit:
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={"Retry-After": "60"},
            )
        return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = structlog.get_logger()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def publish_loop() -> None:
            while True:
                try:
                    async with SessionFactory() as session:
                        await publish_one_pending_event(session)
                except Exception as exc:
                    logger.warning("outbox_publish_failed", error=str(exc))
                await asyncio.sleep(1)

        publisher_task = asyncio.create_task(publish_loop())
        try:
            yield
        finally:
            publisher_task.cancel()
            await asyncio.gather(publisher_task, return_exceptions=True)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.mount(
        "/docs-assets",
        StaticFiles(directory=str(swagger_ui_path)),
        name="swagger-ui",
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    if settings.environment.casefold() != "development":
        app.add_middleware(InProcessRateLimitMiddleware, limit=settings.rate_limit_per_minute)
    app.include_router(v1_router)

    @app.get("/docs", include_in_schema=False)
    async def local_api_docs(request: Request):
        prefix = request.headers.get("X-Forwarded-Prefix", "").rstrip("/")
        return get_swagger_ui_html(
            openapi_url=f"{prefix}{app.openapi_url}",
            title=f"{settings.app_name} - Swagger UI",
            swagger_js_url=f"{prefix}/docs-assets/swagger-ui-bundle.js",
            swagger_css_url=f"{prefix}/docs-assets/swagger-ui.css",
            swagger_favicon_url=f"{prefix}/docs-assets/favicon-32x32.png",
            oauth2_redirect_url=f"{prefix}/docs-assets/oauth2-redirect.html",
        )

    @app.get("/health/live", tags=["health"])
    async def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def readiness() -> JSONResponse:
        dependencies: dict[str, str] = {}
        overall_status = "ok"

        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            dependencies["postgres"] = "ok"
        except Exception as exc:
            logger.warning("readiness_postgres_failed", error=str(exc))
            dependencies["postgres"] = "unavailable"
            overall_status = "degraded"

        try:
            redis_client = redis.from_url(settings.redis_url)
            await redis_client.ping()
            await redis_client.aclose()
            dependencies["redis"] = "ok"
        except Exception as exc:
            logger.warning("readiness_redis_failed", error=str(exc))
            dependencies["redis"] = "unavailable"
            overall_status = "degraded"

        status_code = 200 if overall_status == "ok" else 503
        return JSONResponse(
            status_code=status_code,
            content={"status": overall_status, "dependencies": dependencies},
        )

    @app.get("/health/scale", tags=["health"])
    async def scale_metrics() -> dict:
        queue_depth = 0
        try:
            redis_client = redis.from_url(settings.redis_url)
            queue_depth = await redis_client.llen("amf:run-events")
            await redis_client.aclose()
        except Exception as exc:
            logger.warning("scale_queue_metrics_failed", error=str(exc))

        async with SessionFactory() as session:
            run_counts = (
                await session.execute(
                    select(Run.status, func.count(Run.id)).group_by(Run.status)
                )
            ).all()
            stale_attempts = await session.scalar(
                select(func.count(RunAttempt.id)).where(
                    RunAttempt.status == "running",
                    RunAttempt.lease_until.is_not(None),
                    RunAttempt.lease_until <= datetime.now(UTC),
                )
            )
            pending_outbox = await session.scalar(
                select(func.count(OutboxEvent.id)).where(
                    OutboxEvent.status == "pending"
                )
            )

        return {
            "queue_depth": queue_depth,
            "run_status_counts": {str(status): count for status, count in run_counts},
            "stale_lease_count": stale_attempts or 0,
            "pending_outbox_count": pending_outbox or 0,
        }

    return app


app = create_app()
