"""FastAPI backend for Branch Impact Preview web app.

Binds to 127.0.0.1 only when run directly. Reads REPO_PATH from server
configuration (environment or webapp/.env), never from API requests.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import WEBAPP_ROOT, Settings, load_settings
from .llm import LLMError, call_openai_compatible
from .service import build_explain_context, run_impact_analysis

DIST_DIR = WEBAPP_ROOT / "frontend" / "dist"


class ExplainRequest(BaseModel):
    function_id: str = Field(..., min_length=1, max_length=64)
    confirm_send: bool = Field(
        default=False,
        description="Must be true to confirm sending this function and its direct callers to the LLM provider.",
    )
    force_refresh: bool = Field(
        default=False,
        description="Set true to bypass the in-memory explanation cache.",
    )


def _error_response(status_code: int, error: str, detail: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": error, "detail": detail or error},
    )


def _require_repo(settings: Settings) -> Path:
    repo = settings.resolved_repo_path
    if repo is None:
        raise HTTPException(
            status_code=503,
            detail="REPO_PATH is not configured. Set REPO_PATH in webapp/.env or the environment.",
        )
    if not repo.exists() or not repo.is_dir():
        raise HTTPException(
            status_code=503,
            detail=f"Configured REPO_PATH does not exist or is not a directory: {repo}",
        )
    return repo


def create_app(settings_override: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="Branch Impact Preview API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    # Allow local Vite dev server only.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
        ],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    def get_settings() -> Settings:
        return settings_override if settings_override is not None else load_settings()

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        return _error_response(exc.status_code, f"HTTP {exc.status_code}", exc.detail)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(422, "Invalid request", exc.errors())

    @app.exception_handler(RuntimeError)
    async def runtime_exception_handler(_request: Request, exc: RuntimeError) -> JSONResponse:
        return _error_response(500, "Analysis failed", str(exc))

    @app.exception_handler(OSError)
    async def os_exception_handler(_request: Request, exc: OSError) -> JSONResponse:
        return _error_response(500, "Filesystem error", str(exc))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        settings = get_settings()
        repo = settings.resolved_repo_path
        return {
            "status": "ok",
            "prototype": True,
            "repo_configured": repo is not None,
            "repo_exists": bool(repo and repo.is_dir()),
            "base": settings.base_ref,
            "llm_configured": settings.llm_configured,
            "llm_model": settings.llm_model if settings.llm_configured else None,
        }

    @app.get("/api/impact")
    def get_impact(request: Request, refresh: bool = False) -> dict[str, Any]:
        # Explicitly reject any attempt to supply a repository path via query params.
        if "repo" in request.query_params or "repo_path" in request.query_params:
            raise HTTPException(
                status_code=400,
                detail="Repository path cannot be supplied in a request; configure REPO_PATH on the server.",
            )
        settings = get_settings()
        repo = _require_repo(settings)
        payload, _raw = run_impact_analysis(repo, settings.base_ref, force_refresh=refresh)
        return payload

    @app.post("/api/explain")
    def explain(body: ExplainRequest) -> dict[str, Any]:
        fn_id = body.function_id.strip()
        if not fn_id:
            raise HTTPException(status_code=400, detail="function_id cannot be empty.")
        if not body.confirm_send:
            raise HTTPException(
                status_code=400,
                detail="Confirmation required before sending code to the LLM provider (set confirm_send: true).",
            )
        settings = get_settings()
        if not settings.llm_configured:
            raise HTTPException(
                status_code=503,
                detail="LLM is not configured. Set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL in webapp/.env.",
            )
        repo = _require_repo(settings)
        context = build_explain_context(repo, settings.base_ref, fn_id)
        if context is None:
            raise HTTPException(
                status_code=404,
                detail=f"Changed function ID '{fn_id}' was not found in the current analysis.",
            )
        try:
            return call_openai_compatible(settings, context, force_refresh=body.force_refresh)
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    # Serve built Vite frontend if present so one localhost server can host everything.
    if (DIST_DIR / "index.html").is_file():
        assets_dir = DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (DIST_DIR / full_path).resolve()
            if full_path and candidate.is_file() and DIST_DIR.resolve() in candidate.parents:
                return FileResponse(str(candidate))
            return FileResponse(str(DIST_DIR / "index.html"))

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
