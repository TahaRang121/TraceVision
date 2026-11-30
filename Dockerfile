FROM python:3.10-slim

WORKDIR /workspace

# Install system dependencies for OpenCV and networking
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install PyTorch CPU first for speed and compactness
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Copy requirements and install
COPY backend/requirements.txt /workspace/backend/requirements.txt
RUN pip install --no-cache-dir -r /workspace/backend/requirements.txt
RUN pip install --no-cache-dir yacs gdown loguru thop scipy

# Copy codebase
COPY . /workspace/

# Ensure writable upload/output dirs for non-root HF Spaces user (uid 1000)
RUN mkdir -p /workspace/uploads/videos /workspace/uploads/references /workspace/outputs && \
    chmod -R 777 /workspace/uploads /workspace/outputs

ENV PYTHONPATH="/workspace:/workspace/backend:/workspace/ai-engine:/workspace/person-tracking/third_party/ByteTrack"
ENV UPLOAD_DIR="/workspace/uploads"
ENV PORT=7860

EXPOSE 7860

CMD uvicorn app.main:app --app-dir /workspace/backend --host 0.0.0.0 --port ${PORT:-7860}
