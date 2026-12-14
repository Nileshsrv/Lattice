import logging

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from . import __version__, config, ws
from .db import engine
from .middleware import SecurityMiddleware
from .migrate import upgrade_to_head
from .routes import assistant, auth, comments, comparisons, datasets, notebooks, projects, reports, review, runs, tools

log = logging.getLogger("lattice")


def create_app() -> FastAPI:
    config.ensure_dirs()
    # Alembic owns the schema: upgrade to head at boot (stamps databases that
    # were bootstrapped by the earlier create_all path).
    upgrade_to_head()
    app = FastAPI(
        title="Lattice",
        version=__version__,
        # Interactive API docs only outside production.
        docs_url=None if config.IS_PRODUCTION else "/api/docs",
        redoc_url=None,
        openapi_url=None if config.IS_PRODUCTION else "/api/openapi.json",
    )
    app.add_middleware(SecurityMiddleware)
    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(datasets.router)
    app.include_router(tools.router)
    app.include_router(runs.router)
    app.include_router(comparisons.router)
    app.include_router(notebooks.router)
    app.include_router(reports.router)
    app.include_router(comments.router)
    app.include_router(review.router)
    app.include_router(assistant.router)

    @app.websocket("/api/ws/projects/{project_id}")
    async def project_presence(websocket: WebSocket, project_id: str):
        await ws.presence_endpoint(websocket, project_id)

    @app.get("/api/health")
    def health():
        checks = {}
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception as exc:  # pragma: no cover - reported, not raised
            checks["database"] = f"error: {type(exc).__name__}"
        checks["object_store"] = "ok" if config.OBJECTS_DIR.is_dir() else "missing"
        ok = all(v == "ok" for v in checks.values())
        return JSONResponse(
            {"ok": ok, "version": __version__, "checks": checks}, status_code=200 if ok else 503
        )

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    """Serve the built SPA from the API origin (one origin = simple cookies + CSRF)."""
    dist = config.FRONTEND_DIST.resolve()
    index = dist / "index.html"
    if not index.is_file():
        log.info("frontend build not found at %s; serving API only", dist)
        return

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "not found")
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist):
            # Hashed asset names are immutable; everything else revalidates.
            cache = (
                "public, max-age=31536000, immutable"
                if path.startswith("assets/")
                else "no-cache"
            )
            return FileResponse(candidate, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = create_app()
