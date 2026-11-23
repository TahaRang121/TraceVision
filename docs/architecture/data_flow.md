# TraceVision — Data Flow

> **Project:** TraceVision — Person Search Across Video Footage  
> **Version:** 1.0  
> **Last Updated:** November 2026

---

## 1. Overview

This document maps the flow of data through TraceVision — what data moves between components, in what format, and where it is stored. TraceVision uses three distinct storage systems, each optimized for a different kind of data.

| Storage System | Purpose | Data Type |
|---|---|---|
| **Local Filesystem** | Raw media files | Video files (MP4/AVI), reference images (JPG/PNG) |
| **PostgreSQL** | Structured metadata | Video metadata, job status, track records, search history |
| **Qdrant** | Vector embeddings | 512-dim appearance vectors for similarity search |

---

## 2. End-to-End Data Flow Diagram

```mermaid
flowchart TD
    subgraph USER["👤 User"]
        IMG["Reference Image\n(JPG/PNG)"]
        VID["Video File(s)\n(MP4/AVI)"]
    end

    subgraph FRONTEND["🖥️ React Frontend"]
        UPLOAD_FORM["Video Upload Panel"]
        SEARCH_FORM["Target Search Panel"]
        RESULTS_VIEW["Results Gallery & Player"]
    end

    subgraph BACKEND["⚙️ FastAPI Backend"]
        UPLOAD_EP["POST /api/videos/upload"]
        SEARCH_EP["POST /api/search"]
        RESULTS_EP["GET /api/search/{id}/results"]
        JOB_MANAGER["Job Processing Manager"]
    end

    subgraph AI_ENGINE["🤖 AI Engine"]
        FRAME_EXT["Frame Extractor"]
        DETECTOR["Person Detector\n(YOLOX-Nano canonical)"]
        TRACKER["Person Tracker\n(ByteTrack)"]
        CROPPER["Person Cropper"]
        EMBEDDING_GEN["Embedding Generator\n(OSNet 512-dim)"]
    end

    subgraph STORAGE["🗄️ Storage"]
        FS["📂 Filesystem\nuploads/videos/\nuploads/references/"]
        PG["🐘 PostgreSQL\nvideos, processing_jobs,\ndetected_persons, search_results"]
        QD["🔷 Qdrant\nperson_embeddings\ncollection"]
    end

    %% Upload flow
    VID -->|"multipart/form-data"| UPLOAD_FORM
    UPLOAD_FORM -->|"HTTP POST\nmultipart/form-data"| UPLOAD_EP
    UPLOAD_EP -->|"Binary file write (uploads/videos/)"| FS
    UPLOAD_EP -->|"SQL INSERT\n{filename, path, size, duration}"| PG
    UPLOAD_EP -->|"Trigger async"| JOB_MANAGER

    %% Processing flow
    JOB_MANAGER -->|"video_path"| FRAME_EXT
    FRAME_EXT -->|"np.ndarray\n(H×W×3) per frame"| DETECTOR
    DETECTOR -->|"List[bbox]\n[x1,y1,x2,y2,conf]"| TRACKER
    TRACKER -->|"List[tracked_bbox]\n[x1,y1,x2,y2,track_id]"| CROPPER
    CROPPER -->|"np.ndarray\n(256×128×3)"| EMBEDDING_GEN
    EMBEDDING_GEN -->|"np.ndarray\n(512,) float32"| QD
    EMBEDDING_GEN -->|"SQL INSERT\n{video_id, track_id,\nstart_time, end_time, bboxes}"| PG

    %% Search flow
    IMG -->|"multipart/form-data"| SEARCH_FORM
    SEARCH_FORM -->|"HTTP POST\nreference photo"| SEARCH_EP
    SEARCH_EP -->|"Save photo (uploads/references/)"| FS
    SEARCH_EP -->|"SQL INSERT search_requests"| PG
    SEARCH_EP -->|"image_path"| EMBEDDING_GEN
    EMBEDDING_GEN -->|"query vector\n(512,) float32"| SEARCH_EP
    SEARCH_EP -->|"Vector search\n{query, top_k, threshold}"| QD
    QD -->|"matched point IDs +\nsimilarity scores"| SEARCH_EP
    SEARCH_EP -->|"SQL INSERT search_results\n& SELECT detected_persons"| PG
    PG -->|"track metadata\n{video_id, timestamps, bboxes}"| SEARCH_EP

    %% Results flow
    SEARCH_EP -->|"JSON response\n{crop_url, frame_url, video_url}"| RESULTS_VIEW
    RESULTS_VIEW -->|"HTTP GET\n/api/videos/{id}/frame"| BACKEND
    BACKEND -->|"OpenCV decode & crop/annotate"| FS
    BACKEND -->|"image/jpeg binary"| RESULTS_VIEW
    RESULTS_VIEW -->|"HTTP Range GET\n/static/uploads/videos/{filename}"| FS
    FS -->|"206 Partial Content"| RESULTS_VIEW

    style USER fill:#e3f2fd,stroke:#1565c0,stroke-width:2px
    style FRONTEND fill:#e3f2fd,stroke:#1565c0,stroke-width:2px
    style BACKEND fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style AI_ENGINE fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style STORAGE fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px
```

---

## 3. Data Format Between Components

### 3.1 User → Frontend

| Data | Format | Description |
|---|---|---|
| Video file(s) | MP4, AVI, MOV | Raw video footage to search through |
| Reference image | JPG, PNG | Photo of the target person |

### 3.2 Frontend → Backend

| Endpoint | Direction | Format | Payload |
|---|---|---|---|
| `POST /api/videos/upload` | Request | `multipart/form-data` | `file: UploadFile` |
| `POST /api/videos/upload` | Response | `application/json` | `{"video_id": "uuid", "job_id": "uuid", "status": "pending"}` |
| `GET /api/jobs/{id}` | Response | `application/json` | `{"id": "uuid", "status": "completed", "total_frames_processed": 500, "persons_detected": 12}` |
| `POST /api/search` | Request | `multipart/form-data` | `reference_image: UploadFile`, `video_id: Optional[UUID]` |
| `POST /api/search` | Response | `application/json` | `{"search_id": "uuid", "status": "pending"}` |
| `GET /api/search/{id}/results` | Response | `application/json` | `{"search_request": {...}, "results": [{"crop_url": "...", "frame_url": "...", "video_url": "..."}, ...]}` |
| `GET /api/videos/{id}/frame` | Response | `image/jpeg` | On-demand cropped person JPEG or annotated CCTV frame |
| `GET /static/uploads/videos/{filename}` | Response | `video/mp4` | 206 Partial Content video stream for browser playback |

### 3.3 Backend → Filesystem

| Operation | Data Written | Location |
|---|---|---|
| Save uploaded video | Raw video bytes | `uploads/videos/{uuid}.mp4` |
| Save reference photo | Raw image bytes | `uploads/references/{uuid}.jpg` |

### 3.4 Backend ↔ PostgreSQL

**Tables and their fields:**

```mermaid
erDiagram
    users {
        uuid id PK
        string username UK
        string email UK
        timestamp created_at
    }

    videos {
        uuid id PK
        uuid user_id FK
        string filename
        string file_path
        int file_size_bytes
        float duration_seconds
        int width
        int height
        float fps
        timestamp uploaded_at
    }

    processing_jobs {
        uuid id PK
        uuid video_id FK
        string status
        int total_frames_processed
        int persons_detected
        timestamp created_at
        timestamp completed_at
    }

    detected_persons {
        uuid id PK
        uuid processing_job_id FK
        uuid video_id FK
        int track_id
        int first_frame
        int last_frame
        float first_timestamp
        float last_timestamp
        float avg_confidence
        timestamp created_at
    }

    search_requests {
        uuid id PK
        uuid user_id FK
        string reference_image_path
        string status
        timestamp created_at
        timestamp completed_at
    }

    search_results {
        uuid id PK
        uuid search_request_id FK
        uuid detected_person_id FK
        uuid video_id FK
        float similarity_score
        int rank
        int matched_frame
        float matched_timestamp
        int bbox_x1
        int bbox_y1
        int bbox_x2
        int bbox_y2
        timestamp created_at
    }

    users ||--o{ videos : "uploads"
    users ||--o{ search_requests : "initiates"
    videos ||--o{ processing_jobs : "processed by"
    videos ||--o{ detected_persons : "contains"
    processing_jobs ||--o{ detected_persons : "produces"
    search_requests ||--o{ search_results : "returns"
    detected_persons ||--o{ search_results : "matched in"
    videos ||--o{ search_results : "referenced by"
```

### 3.5 AI Engine Internal Data Flow

| From | To | Data Format | Shape / Type |
|---|---|---|---|
| Frame Extractor | Detector | NumPy array (BGR→RGB) | `(H, W, 3)` uint8 |
| Detector | Tracker | Detection list | `List[[x1, y1, x2, y2, confidence]]` float32 |
| Tracker | Cropper | Tracked detection list | `List[[x1, y1, x2, y2, track_id]]` |
| Cropper | OSNet | Normalized person crop | `(256, 128, 3)` float32, ImageNet normalized |
| OSNet | Aggregator | Embedding vector | `(512,)` float32, L2-normalized |
| Aggregator | Qdrant | Mean embedding + metadata | `(512,)` float32 + payload dict |
| Aggregator | PostgreSQL | Track record | Dict: `{video_id, track_id, first_timestamp, last_timestamp, avg_confidence}` |

### 3.6 Backend ↔ Qdrant

| Operation | Data Sent | Data Received |
|---|---|---|
| **Upsert** (indexing) | `point_id`, `vector` (512 floats), `payload` (video_id, track_id, timestamps) | Ack |
| **Search** (querying) | `query_vector` (512 floats), `limit`, `score_threshold` | `List[{id, score, payload}]` |

---

## 4. Data Storage Locations Summary

```mermaid
flowchart LR
    subgraph FS["📂 Local Filesystem"]
        V["uploads/videos/\n*.mp4, *.avi"]
        I["uploads/references/\n*.jpg, *.png"]
    end

    subgraph PG["🐘 PostgreSQL"]
        T1["videos table\n(metadata)"]
        T2["processing_jobs table\n(processing status)"]
        T3["detected_persons table\n(detections & tracks)"]
        T4["search_requests table\n(search queries)"]
        T5["search_results table\n(ranked matches)"]
    end

    subgraph QD["🔷 Qdrant"]
        C1["person_embeddings\ncollection"]
        C1_D["512-dim vectors\n+ payload metadata"]
    end

    C1 --- C1_D

    style FS fill:#f5f5f5,stroke:#616161,stroke-width:2px
    style PG fill:#e8eaf6,stroke:#283593,stroke-width:2px
    style QD fill:#fce4ec,stroke:#c62828,stroke-width:2px
```

| Storage | What It Holds | Why This Storage |
|---|---|---|
| **Filesystem** | Raw video files (`uploads/videos/`), reference images (`uploads/references/`) | Large binary blobs; direct read access needed by OpenCV AI Engine |
| **PostgreSQL** | Video metadata, job status, track records with timestamps and bounding boxes, search history | Structured relational data requiring ACID transactions, complex queries, and joins |
| **Qdrant** | 512-dim appearance embedding vectors with track/video metadata payload | Purpose-built for high-dimensional vector similarity search; efficient cosine distance computation |

---

## 5. Data Lifecycle

```mermaid
flowchart TD
    A["1. User uploads video + image"] --> B["2. Files saved to disk"]
    B --> C["3. Metadata written to PostgreSQL"]
    C --> D["4. AI Engine reads video from disk"]
    D --> E["5. Frames extracted, persons detected & tracked"]
    E --> F["6. Person crops → OSNet → 512-dim embeddings"]
    F --> G["7. Embeddings stored in Qdrant"]
    F --> H["8. Track metadata stored in PostgreSQL"]
    
    I["9. User initiates search"] --> J["10. Reference image → OSNet → query embedding"]
    J --> K["11. Qdrant cosine similarity search"]
    K --> L["12. Matching track IDs returned"]
    L --> M["13. PostgreSQL lookup for track details"]
    M --> N["14. Results sent to frontend"]
    N --> O["15. Frontend streams matched video from disk"]

    style A fill:#e3f2fd,stroke:#1565c0
    style I fill:#e3f2fd,stroke:#1565c0
    style G fill:#fce4ec,stroke:#c62828
    style H fill:#e8eaf6,stroke:#283593
    style K fill:#fce4ec,stroke:#c62828
    style M fill:#e8eaf6,stroke:#283593
    style O fill:#f5f5f5,stroke:#616161
```

---

## 6. Data Volume Estimates

| Data Point | Estimate | Notes |
|---|---|---|
| Uploaded video size | 50–500 MB per file | Typical surveillance / smartphone video |
| Frames per minute (at 5 FPS sampling) | 300 frames | From 30 FPS source video |
| Detections per frame | 0–20 persons | Depends on scene |
| Tracks per video | 10–100+ | Depends on duration and crowd density |
| Embedding size per track | 512 × 4 bytes = 2 KB | Single float32 vector |
| PostgreSQL row per track | ~500 bytes | Metadata + serialized bbox list |
| Qdrant storage per 10K tracks | ~20 MB vectors + payload | Grows linearly with tracks |
