"""
Hugging Face Spaces (Gradio + ZeroGPU) entrypoint for TraceVision FastAPI + AI Backend.
Hooks TraceVision FastAPI routers, CORS, and static uploads into Gradio's App.create_app
before demo.launch() starts Uvicorn, so ZeroGPU's @spaces.GPU check and all /api/* routes work together.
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

import gradio as gr
import gradio.routes
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.database.init_db import init_db
from app.routes.videos import router as videos_router
from app.routes.search import router as search_router
from app.routes.jobs import router as jobs_router

try:
    import spaces

    @spaces.GPU
    def gpu_status():
        return "TraceVision ZeroGPU Ready"
except ImportError:
    def gpu_status():
        return "TraceVision CPU Ready"


async def _startup_init():
    os.makedirs(os.path.join(settings.UPLOAD_DIR, "videos"), exist_ok=True)
    os.makedirs(os.path.join(settings.UPLOAD_DIR, "references"), exist_ok=True)
    try:
        await init_db()
        print("Connected to PostgreSQL and initialized tables.")
    except Exception as e:
        print(f"Warning: Could not connect to PostgreSQL on startup ({e}).")


with gr.Blocks(title="TraceVision API") as demo:
    gr.Markdown(
        "# TraceVision AI Backend\n"
        "FastAPI + YOLOX-Nano + ByteTrack + OSNet + Qdrant is running.\n\n"
        "- Health: [`/api/health`](/api/health)\n"
        "- Swagger Docs: [`/docs`](/docs)"
    )
    status_btn = gr.Button("Check Compute Status")
    status_out = gr.Textbox(label="Status")
    status_btn.click(fn=gpu_status, outputs=status_out)


if __name__ == "__main__":
    asyncio.run(_startup_init())

    orig_create_app = gr.routes.App.create_app

    def custom_create_app(blocks, *args, **kwargs):
        fastapi_app = orig_create_app(blocks, *args, **kwargs)
        existing_len = len(fastapi_app.router.routes)

        fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        fastapi_app.include_router(videos_router, prefix="/api")
        fastapi_app.include_router(search_router, prefix="/api")
        fastapi_app.include_router(jobs_router, prefix="/api")

        if os.path.exists(settings.UPLOAD_DIR):
            fastapi_app.mount(
                "/static/uploads",
                StaticFiles(directory=settings.UPLOAD_DIR),
                name="uploads",
            )

        @fastapi_app.get("/api/health", tags=["Health"])
        async def health_check():
            return {
                "status": "healthy",
                "database": "configured",
                "qdrant": settings.QDRANT_URL or f"{settings.QDRANT_HOST}:{settings.QDRANT_PORT}",
                "upload_dir": settings.UPLOAD_DIR,
            }

        new_routes = fastapi_app.router.routes[existing_len:]
        fastapi_app.router.routes = new_routes + fastapi_app.router.routes[:existing_len]
        return fastapi_app

    gr.routes.App.create_app = custom_create_app
    demo.launch(server_name="0.0.0.0")
