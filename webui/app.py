"""FastAPI application factory.

The app owns nothing domain-specific: routers get the injected
:class:`Settings` via ``app.state`` and call into the ``backtester`` package.
"""

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from webui.settings import Settings


def create_app(settings: Settings) -> FastAPI:
    from webui.api import ai, data, ingest, results, runs, strategies

    app = FastAPI(title="Backtester UI", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = settings
    settings.strategies_dir.mkdir(parents=True, exist_ok=True)
    settings.runs_dir.mkdir(parents=True, exist_ok=True)

    for module in (data, strategies, runs, results, ingest, ai):
        app.include_router(module.router, prefix="/api")

    if settings.frontend_dist.is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=settings.frontend_dist / "assets"),
            name="assets",
        )
        index = settings.frontend_dist / "index.html"

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:  # client-side routing fallback
            return FileResponse(index)

    return app
