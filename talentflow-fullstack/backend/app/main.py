import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import router
from app.core.config import settings
if settings.environment.lower() not in {"development", "dev", "test"} and settings.jwt_secret_key == "replace-this-before-deploying":
    raise RuntimeError("Set JWT_SECRET_KEY to a long random secret (for example the output of `openssl rand -hex 32`) before running outside development")

app = FastAPI(title=settings.app_name, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Request-ID", "Retry-After"],
)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
request_logger = logging.getLogger("talentflow.requests")


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Tag every request with an ID and log its outcome and duration, so failures can be traced."""
    request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        request_logger.exception("request_id=%s %s %s failed", request_id, request.method, request.url.path)
        response = JSONResponse({"detail": "Something went wrong. Please try again.", "request_id": request_id}, status_code=500)
    response.headers["X-Request-ID"] = request_id
    if request.url.path not in ("/health", "/health/ready"):
        request_logger.info("request_id=%s %s %s %s %.0fms", request_id, request.method, request.url.path,
                            response.status_code, (time.perf_counter() - started) * 1000)
    return response
app.include_router(router, prefix=settings.api_prefix)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready() -> JSONResponse:
    """Readiness: the database and the job queue are reachable."""
    from app.core.database import engine
    checks: dict[str, str] = {}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
    if settings.redis_url:
        try:
            from redis import Redis
            Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1).ping()
            checks["queue"] = "ok"
        except Exception:
            checks["queue"] = "unavailable"
    healthy = all(value == "ok" for value in checks.values())
    return JSONResponse({"status": "ok" if healthy else "degraded", "checks": checks}, status_code=200 if healthy else 503)
