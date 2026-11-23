# TraceVision — Component Interaction

> **Project:** TraceVision — Person Search Across Video Footage  
> **Version:** 1.0  
> **Last Updated:** November 2026

---

## 1. Overview

This document describes how TraceVision's components interact during the two primary workflows: **video upload & processing** and **person search & results retrieval**. All component communication flows through the FastAPI backend, which acts as the central orchestrator.

---

## 2. Sequence Diagram — Full Workflow

The diagram below shows the complete lifecycle: upload → process → search → results.

```mermaid
sequenceDiagram
    actor User
    participant FE as React Frontend
    participant API as FastAPI Backend
    participant FS as Local Filesystem
    participant PG as PostgreSQL
    participant AI as AI Engine
    participant QD as Qdrant

    Note over User,QD: ━━━ PHASE 1: Video Upload & Ingestion ━━━

    User->>FE: Select video file(s)
    FE->>API: POST /api/videos/upload (multipart/form-data)
    API->>FS: Save video to uploads/videos/
    API->>PG: INSERT video metadata & create processing_jobs record
    API-->>FE: 201 Created {job_id, video_id, status: "pending"}
    FE-->>User: Show processing progress indicator

    Note over User,QD: ━━━ PHASE 2: AI Processing Pipeline ━━━

    API->>AI: Trigger processing (job_id, video_path)
    AI->>FS: Read video file
    
    loop For each video frame
        AI->>AI: Extract frame (OpenCV)
        AI->>AI: Detect persons (YOLOX-Nano, canonical weights)
        AI->>AI: Assign tracking IDs (ByteTrack)
    end

    loop For each tracked person
        AI->>AI: Crop person region
        AI->>AI: Extract 512-dim embedding (OSNet)
        AI->>QD: Upsert embedding vector + track payload
        AI->>PG: INSERT detected_persons (video_id, track_id, timestamps, bboxes)
    end

    AI-->>API: Processing complete
    API->>PG: UPDATE processing_jobs status = "completed"

    Note over User,QD: ━━━ PHASE 3: Person Search ━━━

    User->>FE: Submit reference photo for search
    FE->>API: POST /api/search (multipart/form-data: reference_image)
    API->>FS: Save photo to uploads/references/
    API->>PG: INSERT search_requests record
    API->>AI: Generate query embedding from reference image
    AI->>AI: Preprocess image → OSNet → 512-dim vector
    AI-->>API: Return query embedding
    API->>QD: Search person_embeddings (query_vector, top_k, score_threshold)
    QD-->>API: Matched embedding IDs + similarity scores
    API->>PG: INSERT search_results & query detected_persons metadata
    API-->>FE: 200 OK {search_id, matches: [...]}

    Note over User,QD: ━━━ PHASE 4: Results Display ━━━

    FE-->>User: Display results gallery with timestamps & similarity scores
    User->>FE: Select a match to inspect
    FE->>API: GET /api/search/{search_id}/results
    API-->>FE: Match details (video, timestamps, bboxes, score)
    FE-->>User: Play video at matched timestamp with bbox overlay
```

---

## 3. API Boundary Descriptions

### 3.1 Frontend ↔ Backend (REST API)

The React frontend communicates with FastAPI exclusively through a REST API over HTTP/HTTPS. All request/response bodies use JSON, except file uploads which use `multipart/form-data`.

| Endpoint | Method | Purpose | Request | Response |
|---|---|---|---|---|
| `/api/videos/upload` | POST | Upload video file for processing | `multipart/form-data` (`file`) | `{job_id, video_id, status}` |
| `/api/videos` | GET | List all uploaded videos | — | `{videos: [...]}` |
| `/api/videos/{video_id}` | GET | Retrieve metadata for a specific video | — | Video metadata record |
| `/api/jobs` | GET | List all processing jobs | — | `{jobs: [...]}` |
| `/api/jobs/{job_id}` | GET | Poll background processing status | — | `{job_id, status, frames_processed, persons_detected}` |
| `/api/search` | POST | Upload reference image and start search | `multipart/form-data` (`file`) | `{search_id, status}` |
| `/api/search/{search_id}` | GET | Poll search request status | — | `{search_id, status}` |
| `/api/search/{search_id}/results` | GET | Retrieve ranked match results | — | `{search_id, matches: [...]}` |
| `/api/videos/{video_id}/stream` | GET | Stream video for playback in UI | Range header (optional) | Video stream (`video/mp4`) |

### 3.2 Backend ↔ AI Engine (Python Module Calls)

The AI Engine is invoked as Python modules within the same process or via background task workers. No network boundary — direct function calls.

| Interface | Input | Output |
|---|---|---|
| `process_video(video_path)` | Path to video file on disk | List of tracks with embeddings |
| `generate_embedding(image_path)` | Path to reference image | 512-dim numpy array |

### 3.3 Backend ↔ PostgreSQL (SQL via ORM)

SQLAlchemy ORM is used for all database operations. The backend connects via an async connection pool.

| Operation | SQL | Purpose |
|---|---|---|
| Record upload | `INSERT INTO videos (...)` | Store video metadata on upload |
| Create job | `INSERT INTO processing_jobs (...)` | Track processing status |
| Store tracks | `INSERT INTO detected_persons (...)` | Save detected person track metadata |
| Record search | `INSERT INTO search_requests (...)` | Log reference image & search query |
| Save matches | `INSERT INTO search_results (...)` | Store ranked match appearances & bounding boxes |
| Fetch matches | `SELECT FROM search_results JOIN detected_persons ...` | Retrieve track info for search results |

### 3.4 Backend ↔ Qdrant (Vector DB Client)

The Qdrant Python client communicates with Qdrant over HTTP (REST) or gRPC.

| Operation | Method | Purpose |
|---|---|---|
| Store embedding | `qdrant.upsert(collection, points)` | Index a person track's embedding vector |
| Search | `qdrant.search(collection, query_vector, limit)` | Find similar embeddings by cosine similarity |
| Create collection | `qdrant.create_collection(...)` | Initialize collection with vector config (size=512, distance=Cosine) |

---

## 4. Inter-Component Communication Patterns

```mermaid
flowchart LR
    FE["React Frontend\n:3000 / :5173"]
    BE["FastAPI Backend\n:8000"]
    AI["AI Engine"]
    PG["PostgreSQL\n:5433 (host) / :5432 (container)"]
    QD["Qdrant\n:6333"]
    FS["Filesystem\nuploads/ & outputs/"]

    FE <-->|"REST API\n(JSON/HTTP)"| BE
    BE -->|"Python module call\n(direct invocation)"| AI
    BE <-->|"SQLAlchemy ORM\n(asyncpg :5433)"| PG
    BE <-->|"Qdrant Client\n(HTTP :6333)"| QD
    AI -->|"File I/O\n(read video frames)"| FS
    BE -->|"File I/O\n(save uploads)"| FS
    AI <-->|"Qdrant Client\n(HTTP :6333)"| QD
    AI <-->|"SQLAlchemy\n(asyncpg :5433)"| PG

    style FE fill:#e3f2fd,stroke:#1565c0
    style BE fill:#fff3e0,stroke:#e65100
    style AI fill:#e8f5e9,stroke:#2e7d32
    style PG fill:#f3e5f5,stroke:#6a1b9a
    style QD fill:#fce4ec,stroke:#c62828
    style FS fill:#f5f5f5,stroke:#616161
```

### Communication Protocols Summary

| From | To | Protocol | Format | Sync/Async |
|---|---|---|---|---|
| Frontend | Backend | HTTP REST | JSON / multipart | Async (fetch) |
| Backend | AI Engine | Python call | Python objects | Async (background task) |
| Backend | PostgreSQL | TCP (asyncpg / psycopg2) | SQL via ORM | Async |
| Backend | Qdrant | HTTP / gRPC | JSON / Protobuf | Sync / Async |
| Backend | Filesystem | OS file I/O | Binary files | Async / Sync |
| AI Engine | Filesystem | OS file I/O | Binary frames | Sync |
| AI Engine | Qdrant | HTTP / gRPC | JSON / Protobuf | Sync |
| AI Engine | PostgreSQL | TCP (asyncpg / psycopg2) | SQL via ORM | Async / Sync |

### Key Design Patterns

1. **Request-Response** — Frontend ↔ Backend follows standard REST request-response.
2. **Async Job Queue** — Video processing is triggered asynchronously. The upload endpoint returns immediately with a `job_id`; the frontend polls for completion.
3. **Pipeline Pattern** — The AI Engine processes data through a sequential pipeline: Extraction → Detection → Tracking → Re-ID → Storage.
4. **Separation of Storage Concerns** — Structured data in PostgreSQL, vector data in Qdrant, binary media on the filesystem.
