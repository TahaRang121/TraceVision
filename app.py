"""
Hugging Face Spaces (Gradio 6 Server + ZeroGPU) entrypoint for TraceVision FastAPI + AI Backend.
gradio.Server inherits directly from FastAPI and natively integrates with ZeroGPU's @spaces.GPU
and Hugging Face Spaces port routing.
"""

import asyncio
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
for p in (
    ROOT_DIR,
    ROOT_DIR / "backend",
    ROOT_DIR / "ai-engine",
    ROOT_DIR / "person-tracking" / "third_party" / "ByteTrack",
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from gradio import Server
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.database.init_db import init_db
from app.routes.videos import router as videos_router
from app.routes.search import router as search_router
from app.routes.jobs import router as jobs_router

try:
    import spaces
    gpu_decorator = spaces.GPU()
except ImportError:
    def gpu_decorator(fn):
        return fn

app = Server(title=settings.APP_TITLE, version=settings.APP_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(videos_router, prefix="/api")
app.include_router(search_router, prefix="/api")
app.include_router(jobs_router, prefix="/api")

os.makedirs(os.path.join(settings.UPLOAD_DIR, "videos"), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "references"), exist_ok=True)
app.mount("/static/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


@app.get("/", tags=["Health"])
async def root():
    return {
        "status": "online",
        "app": settings.APP_TITLE,
        "version": settings.APP_VERSION,
        "docs_url": "/docs",
    }


@app.get("/api/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "database": "configured",
        "qdrant": settings.QDRANT_URL or f"{settings.QDRANT_HOST}:{settings.QDRANT_PORT}",
        "upload_dir": settings.UPLOAD_DIR,
    }


@app.api(name="gpu_status")
@gpu_decorator
def gpu_status() -> str:
    return "TraceVision ZeroGPU Ready"


async def _startup_init():
    try:
        await init_db()
        print("Connected to PostgreSQL and initialized tables.")
    except Exception as e:
        print(f"Warning: Could not connect to PostgreSQL on startup ({e}).")


if __name__ == "__main__":
    asyncio.run(_startup_init())
    app.launch()
