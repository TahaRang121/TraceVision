"""
Hugging Face Spaces (Gradio + ZeroGPU) entrypoint for TraceVision FastAPI + AI Backend.
Uses an ASGI dispatch middleware on Gradio's FastAPI app so /api/*, /static/uploads/*,
and /docs go directly to TraceVision's FastAPI app while Gradio + ZeroGPU run natively.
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
from starlette.types import ASGIApp, Receive, Scope, Send
from app.config import settings
from app.database.init_db import init_db
from app.main import app as tracevision_api

try:
    import spaces

    @spaces.GPU
    def gpu_status():
        return "TraceVision ZeroGPU Ready"
except ImportError:
    def gpu_status():
        return "TraceVision CPU Ready"


class TraceVisionDispatchMiddleware:
    """Route TraceVision API & static upload requests to FastAPI before Gradio handles /."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            if (
                path.startswith("/api")
                or path.startswith("/static/uploads")
                or path in ("/docs", "/openapi.json", "/redoc")
            ):
                await tracevision_api(scope, receive, send)
                return
        await self.app(scope, receive, send)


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
        gradio_app = orig_create_app(blocks, *args, **kwargs)
        gradio_app.add_middleware(TraceVisionDispatchMiddleware)
        return gradio_app

    gr.routes.App.create_app = custom_create_app
    demo.launch(server_name="0.0.0.0")
