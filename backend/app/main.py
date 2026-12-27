import logging
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

_backend_root = Path(__file__).resolve().parents[1]
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import config
from app.routes.api import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("finbase.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.rag_service_factory import build_rag_service
    log.info("Initializing RAG services")
    app.state.bundle = build_rag_service(
        persistence_dir=config.vector_store_dir,
        embeddings_dir=config.embeddings_dir,
        with_llm=True,
        verbose=False,
    )
    app.state.rag_slots = threading.BoundedSemaphore(max(1, config.max_concurrent_requests))
    log.info("RAG services ready")
    yield
    app.state.bundle = None
    log.info("RAG services shutdown")


app = FastAPI(title="FinBase Customer Support API", version="1.0.0", description="Grounded financial policy support API. Prototype protections; not production authentication.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins, allow_credentials=False, allow_methods=["GET", "POST", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "X-Session-Token"])
app.include_router(router)

frontend_dist = Path(config.frontend_dist_dir)
frontend_index = frontend_dist / "index.html"
if (frontend_dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="frontend-assets")


@app.get("/", tags=["information"])
def root():
    if frontend_index.is_file():
        return FileResponse(frontend_index)
    return {"name": app.title, "version": app.version, "api": "/api/v1", "docs": "/docs"}


@app.get("/health", tags=["information"])
def health(request: Request):
    bundle = getattr(request.app.state, "bundle", None)
    vector = bundle.get("vector_store") if bundle else None
    available = vector is not None
    count = None
    if available:
        try:
            count = vector.get_collection_info().get("count")
        except Exception:
            available = False
    return JSONResponse(status_code=200 if bundle and available else 503, content={"ready": bool(bundle and available), "rag_initialized": bool(bundle), "vector_database_available": available, "vector_count": count})


@app.get("/{frontend_path:path}", include_in_schema=False)
def frontend_fallback(frontend_path: str):
    if frontend_path.startswith("api/") or not frontend_index.is_file():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(frontend_index)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.error("Unhandled API exception (%s)", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": {"error": "internal_error", "message": "An unexpected error occurred."}})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Do not echo rejected input (which could contain sensitive customer data).
    return JSONResponse(status_code=422, content={"detail": {"error": "invalid_request", "message": "Request fields are invalid or missing."}})
