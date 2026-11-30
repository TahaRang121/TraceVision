"""
Hugging Face Spaces (Gradio SDK) entrypoint for TraceVision FastAPI + AI Backend.
Runs the full FastAPI REST API on port 7860 and mounts a minimal Gradio status UI at /ui.
"""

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
import uvicorn
from app.main import app as fastapi_app

try:
    import spaces

    @spaces.GPU
    def gpu_status():
        return "TraceVision GPU Ready"
except ImportError:
    pass

with gr.Blocks(title="TraceVision API") as demo:
    gr.Markdown(
        "# TraceVision AI Backend\n"
        "FastAPI + YOLOX-Nano + ByteTrack + OSNet + Qdrant is running.\n\n"
        "- Health: [`/api/health`](/api/health)\n"
        "- Swagger Docs: [`/docs`](/docs)"
    )

app = gr.mount_gradio_app(fastapi_app, demo, path="/ui")

if __name__ == "__main__":
    port = int(os.environ.get("GRADIO_SERVER_PORT") or os.environ.get("PORT") or 7860)
    uvicorn.run(app, host="0.0.0.0", port=port)
