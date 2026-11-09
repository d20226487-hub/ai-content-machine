import traceback

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import (
    auth,
    autotool as autotool_router,
    autotool_config as autotool_config_router,
    backup as backup_router,
    brain as brain_router,
    categories,
    dashboard as dashboard_router,
    domain_cache as domain_cache_router,
    domain_folders as domain_folders_router,
    domains as domains_router,
    errors as errors_router,
    generate,
    generations as generations_router,
    health,
    ingest as ingest_router,
    library,
    prompts,
    publish as publish_router,
    publish_bulk as publish_bulk_router,
    publish_languages as publish_languages_router,
    settings as settings_router,
    share as share_router,
    projects as projects_router,
    stats as stats_router,
    tags,
    users as users_module,
)
from app.core.config import get_settings
from app.core.logging import RequestIdMiddleware, configure_logging
from app.core.sentry import init_sentry
from app.services.error_log import log_error_standalone

settings = get_settings()

# Configure logging FIRST, before FastAPI / routers import-time logging would
# otherwise default-format. Idempotent.
configure_logging(level=settings.LOG_LEVEL, fmt=settings.LOG_FORMAT)

# Sentry — no-op when SENTRY_DSN is unset.
init_sentry("api")

app = FastAPI(title="Content Beast", version="0.1.0")

# Bind request_id and emit one structured access-log line per request.
# Added BEFORE other middlewares so the id covers their work too.
app.add_middleware(RequestIdMiddleware)

# gzip larger responses; ~85% reduction on HTML/JSON-heavy payloads.
# Threshold of 1024 bytes skips the overhead for tiny replies.
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, StarletteHTTPException):
        # Intentional 4xx/redirects — re-raise so FastAPI's default handler runs.
        raise exc

    user_id = None
    user = getattr(request.state, "user", None)
    if user is not None:
        user_id = getattr(user, "id", None)

    await log_error_standalone(
        source="api",
        category="unhandled",
        message=f"{type(exc).__name__}: {exc}",
        user_id=user_id,
        status_code=500,
        context={
            "path": str(request.url.path),
            "method": request.method,
            "query": str(request.url.query) or None,
        },
        stack_trace="".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
    )
    return JSONResponse(
        status_code=500, content={"detail": "Internal server error"}
    )

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(dashboard_router.router)
# Public, unauthenticated CSV proxy for the Autotool publishing mode.
app.include_router(autotool_router.router)
app.include_router(settings_router.router)
app.include_router(users_module.users_router)
app.include_router(users_module.roles_router)
app.include_router(categories.router)
app.include_router(tags.router)
app.include_router(prompts.router)
app.include_router(generate.router)
app.include_router(generations_router.router)
app.include_router(library.router)
app.include_router(ingest_router.router)
# Public + unauthenticated on purpose — see app/api/share.py.
app.include_router(share_router.router)
# Autotool connection config (admin + manager) — backs the /publish Autotool tab.
app.include_router(autotool_config_router.router)
app.include_router(errors_router.router)
app.include_router(domains_router.router)
# Mounted after domains_router; /domains/cache/* is 3+ segments so it never
# shadows the /domains/{domain_id} routes.
app.include_router(domain_cache_router.router)
app.include_router(domain_folders_router.router)
app.include_router(publish_router.router)
app.include_router(publish_bulk_router.router)
app.include_router(publish_languages_router.router)
app.include_router(backup_router.router)
app.include_router(brain_router.router)
app.include_router(stats_router.router)
app.include_router(projects_router.router)


@app.get("/")
def root() -> dict[str, str]:
    return {"app": "Content Beast", "version": "0.1.0"}
