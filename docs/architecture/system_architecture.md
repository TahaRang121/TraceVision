# TraceVision — System Architecture

> **Project:** TraceVision — Person Search Across Video Footage  
> **Version:** 1.0  
> **Last Updated:** November 2026

---

## 1. System Overview

TraceVision is an AI-powered person search system that enables users to locate a target individual across multiple video recordings. A user uploads a reference photograph of the person they want to find, along with one or more video files. The system processes every video — detecting people, tracking them across frames, and extracting appearance embeddings — then performs a similarity search to identify where and when the target person appears.

### Core Workflow

1. **Upload** — The user provides a reference image and video file(s) through a web interface.
2. **Ingest** — The backend stores media files on disk and records metadata in a relational database.
3. **Process** — The AI Engine extracts frames, detects people, assigns persistent tracking IDs, and computes appearance embeddings for every detected track.
4. **Index** — Embeddings are stored in a vector database; track metadata is stored in PostgreSQL.
5. **Search** — The reference image is converted to a query embedding. A cosine similarity search over the vector database returns matching tracks.
6. **Present** — The frontend displays visual match cards with on-demand person crops, full-frame annotated inspection modals, and in-browser HTML5 video playback seeking to matched timestamps via HTTP Range streaming.

---

## 2. High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph CLIENT["🖥️ Frontend — React.js"]
        UI["Web Interface"]
        VP["Video Player Modal\n(Context Seeking)"]
        RD["Results Dashboard\n& Crop Cards"]
        FM["Annotated Frame Modal\n(BBox + Track ID)"]
    end

    subgraph BACKEND["⚙️ Backend — FastAPI"]
        API["REST API Layer"]
        UM["Upload Manager"]
        PM["Processing Manager"]
        SM["Search Manager\n(Scoped/Global)"]
        DF["Dynamic Frame\nExtractor (OpenCV)"]
        SS["Static Video Streamer\n(HTTP Range 206)"]
    end

    subgraph AI["🤖 AI Engine — Python"]
        FE["Frame Extractor\n(OpenCV)"]
        DET["Person Detector\n(YOLOX-Nano)"]
        TRK["Person Tracker\n(ByteTrack)"]
        REID["Re-ID Feature Extractor\n(OSNet)"]
    end

    subgraph STORAGE["🗄️ Storage Layer"]
        FS["Local Filesystem\n(Videos & Images)"]
        PG["PostgreSQL\n(Metadata)"]
        QD["Qdrant\n(Vector Embeddings)"]
    end

    UI -->|"Upload files"| API
    API --> UM
    UM -->|"Save media"| FS
    UM -->|"Record metadata"| PG
    PM -->|"Read video"| FS
    PM --> FE --> DET --> TRK --> REID
    REID -->|"Store embeddings"| QD
    REID -->|"Store track metadata"| PG
    SM -->|"Query embedding"| REID
    SM -->|"Similarity search"| QD
    SM -->|"Fetch track info"| PG
    API -->|"JSON response (media URLs)"| UI
    UI --> RD
    RD -->|"GET /api/videos/{id}/frame"| DF
    DF -->|"Extract & annotate"| FS
    DF -->|"image/jpeg"| RD
    RD --> FM
    RD -->|"Stream video"| SS
    SS -->|"HTTP Range bytes"| FS
    SS -->|"206 Partial Content"| VP

    style CLIENT fill:#e3f2fd,stroke:#1565c0,stroke-width:2px
    style BACKEND fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style AI fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style STORAGE fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px
```

---

## 3. Component Descriptions

### 3.1 Frontend — React.js ✅ *IMPLEMENTED*

| Aspect | Detail |
|---|---|
| **Role** | Web-based user interface for uploading media, initiating searches, and viewing results |
| **Key Features** | Drag-and-drop file upload, search progress indicator, video player with timestamp navigation, results gallery with similarity scores |
| **Communication** | REST API calls to FastAPI backend (JSON over HTTP) |

### 3.2 Backend — FastAPI ✅ *IMPLEMENTED*

| Aspect | Detail |
|---|---|
| **Role** | Central orchestrator handling API requests, file management, job scheduling, and result aggregation |
| **Key Features** | File upload endpoint (multipart), async processing pipeline trigger, search endpoint, results endpoint |
| **Communication** | Receives HTTP from frontend; invokes AI Engine as Python modules; queries PostgreSQL & Qdrant |

### 3.3 AI Engine — Python ✅ *IMPLEMENTED*

The AI Engine is a multi-stage processing pipeline:

| Stage | Model / Library | Status | Description |
|---|---|---|---|
| **Frame Extraction** | OpenCV (`cv2.VideoCapture`) | ✅ Implemented | Decodes video files and extracts frames at a configurable FPS |
| **Person Detection** | YOLOX-Nano (416×416) | ✅ Implemented | Detects bounding boxes of people in each frame (`person-detection/models/yolox_nano.pth` canonical weights) |
| **Person Tracking** | ByteTrack | ✅ Implemented | Assigns persistent tracking IDs across consecutive frames (`person-tracking/` POC) |
| **Re-Identification** | OSNet (`osnet_x1_0`) | ✅ Implemented | Extracts 512-dim appearance embeddings for each tracked person crop (`ai-engine/person_reid/`) |

### 3.4 PostgreSQL Database ✅ *IMPLEMENTED*

| Aspect | Detail |
|---|---|
| **Role** | Persistent relational storage for structured metadata |
| **Stores** | Video metadata (`videos`), processing job status (`processing_jobs`), track metadata (`detected_persons`), search queries (`search_requests`), and matched results (`search_results`) |
| **Access** | SQLAlchemy ORM via FastAPI backend (port 5433 host / 5432 container) |

### 3.5 Qdrant Vector Database ✅ *IMPLEMENTED*

| Aspect | Detail |
|---|---|
| **Role** | High-performance vector similarity search engine |
| **Stores** | 512-dimensional OSNet appearance embeddings, indexed by track ID (`person_embeddings` collection) |
| **Search** | Cosine similarity between query embedding and stored embeddings |
| **Access** | Qdrant Python client via FastAPI backend (port 6333) |

### 3.6 Local Filesystem

| Aspect | Detail |
|---|---|
| **Role** | Stores uploaded video files and reference images |
| **Structure** | `uploads/videos/`, `uploads/references/`, `outputs/` |

---

## 4. Technology Justification

| Technology | Category | Why It Was Chosen |
|---|---|---|
| **React.js** | Frontend | Component-based architecture ideal for interactive UIs; rich ecosystem for video players and dashboards |
| **FastAPI** | Backend | High-performance async Python framework; automatic OpenAPI docs; native support for file uploads and background tasks |
| **OpenCV** | Frame Extraction | Industry-standard computer vision library; fast video decoding; works on CPU and GPU |
| **YOLOX-Nano** | Person Detection | Lightweight anchor-free detector; 0.91M params; real-time inference on CPU; strong accuracy for its size |
| **ByteTrack** | Multi-Object Tracking | State-of-the-art MOT using every detection box (not just high-confidence); Kalman filter + IoU association for robust tracking |
| **OSNet** | Person Re-ID | Omni-Scale Network designed specifically for person re-identification; compact 512-dim embeddings; ImageNet pretrained |
| **PostgreSQL** | Relational DB | Robust, open-source RDBMS; excellent for structured metadata; ACID compliance; rich query capabilities |
| **Qdrant** | Vector DB | Purpose-built for vector similarity search; supports cosine similarity; filtering; built-in REST & gRPC APIs; lightweight deployment |

---

## 5. Implementation Status

| Component | Status | Evidence |
|---|---|---|
| YOLOX-Nano Person Detection | ✅ **Implemented** | `person-detection/detect.py`, `person-detection/detect_video.py` — canonical weights at `person-detection/models/yolox_nano.pth` |
| ByteTrack Person Tracking | ✅ **Implemented** | `person-tracking/demo_track.py` — persistent ID assignment with Kalman filter + IoU |
| OpenCV Frame Extraction | ✅ **Implemented** | Used within detection & tracking POCs and backend video service |
| OSNet Re-ID / Embeddings | ✅ **Implemented** | `ai-engine/person_reid/feature_extractor.py` — `osnet_x1_0`, 512-dim L2-normalized vectors |
| FastAPI Backend & REST API | ✅ **Implemented** | `backend/app/main.py`, routers `/api/videos`, `/api/search`, `/api/jobs` |
| React.js Frontend | ✅ **Implemented** | `frontend/src/` — React 18 SPA with Vite, dark forensic dashboard |
| PostgreSQL Database | ✅ **Implemented** | `database/postgres/schema.sql` — 6 relational tables, Docker Compose port 5433:5432 |
| Qdrant Vector Database | ✅ **Implemented** | `ai-engine/embeddings/embedding_store.py` — `person_embeddings` collection, port 6333 |
| Full Integrated Pipeline | ✅ **Implemented** | `ai-engine/pipeline/video_processor.py`, `query_processor.py` — verified end-to-end |

---

## 6. Deployment Architecture

```mermaid
flowchart LR
    subgraph DEPLOY["Development & Docker Compose Environment"]
        R["React Frontend\n:3000 / :5173"]
        F["FastAPI Backend\n:8000"]
        P["PostgreSQL\n:5433 (host) / :5432 (container)"]
        Q["Qdrant Vector DB\n:6333"]
    end

    R -->|"REST API / Proxy"| F
    F --> P
    F --> Q

    style DEPLOY fill:#fafafa,stroke:#424242,stroke-width:2px
```

Services can run locally or via multi-container Docker Compose (`docker-compose.yml`).

---

## 7. Key Design Decisions

1. **Modular Pipeline** — Each AI stage (detection, tracking, re-id) is a separate module, enabling independent testing and POC validation before integration.
2. **Dual Database Strategy** — PostgreSQL for structured relational data (metadata, jobs, tracks) and Qdrant for high-dimensional vector search (embeddings). This separates concerns and leverages each database's strengths.
3. **CPU-First Design** — YOLOX-Nano and OSNet are lightweight models chosen to run efficiently on CPU, making the system accessible without GPU hardware.
4. **Offline Batch Processing** — Videos are processed asynchronously after upload; search is performed against pre-computed embeddings for fast query response.
