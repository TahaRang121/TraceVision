"""
Video Routes
~~~~~~~~~~~~
API endpoints for video uploading, listing, metadata retrieval, and dynamic frame extraction.
"""

import asyncio
from pathlib import Path
from typing import List, Optional
import uuid
import cv2
import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.database.session import get_db
from app.models.models import Video
from app.schemas.schemas import VideoResponse, VideoListResponse
from app.services.video_service import VideoService
from app.services.processing_service import ProcessingService

router = APIRouter(prefix="/videos", tags=["Videos"])


def _extract_frame_sync(
    video_path: str,
    timestamp: Optional[float],
    frame_number: Optional[int],
    bbox: Optional[tuple],
    track_id: Optional[int],
    crop: bool,
) -> bytes:
    """
    Synchronous OpenCV frame extraction, annotation, or cropping.
    Executed in a threadpool to keep the async event loop unblocked.
    """
    cap = cv2.VideoCapture(video_path)
    try:
        if not cap.isOpened():
            raise ValueError(f"Could not open video file: {video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        # Seek to position
        target_frame = None
        if timestamp is not None and timestamp >= 0:
            target_frame = int(round(timestamp * fps))
            cap.set(cv2.CAP_PROP_POS_MSEC, float(timestamp) * 1000.0)
        elif frame_number is not None and frame_number >= 0:
            target_frame = int(frame_number)
            cap.set(cv2.CAP_PROP_POS_FRAMES, float(frame_number))

        ret, frame = cap.read()
        if not ret or frame is None:
            # Fallback to direct frame index seek if msec seek failed or was at boundary
            if target_frame is not None:
                if total_frames > 0:
                    target_frame = min(max(0, target_frame), total_frames - 1)
                cap.set(cv2.CAP_PROP_POS_FRAMES, float(target_frame))
                ret, frame = cap.read()

        if not ret or frame is None:
            raise ValueError(
                f"Could not read frame from video at timestamp {timestamp}s / frame {frame_number}"
            )

        h, w = frame.shape[:2]

        if bbox is not None:
            bx1, by1, bx2, by2 = bbox
            ix1 = max(0, min(int(round(bx1)), w - 1))
            iy1 = max(0, min(int(round(by1)), h - 1))
            ix2 = max(ix1 + 1, min(int(round(bx2)), w))
            iy2 = max(iy1 + 1, min(int(round(by2)), h))

            if crop:
                crop_img = frame[iy1:iy2, ix1:ix2]
                if crop_img.size > 0:
                    frame = crop_img
            else:
                # Draw bounding box and track label on original frame
                box_color = (16, 185, 129)  # #10b981 emerald in BGR: (129, 185, 16) -> (16, 185, 129)
                cv2.rectangle(frame, (ix1, iy1), (ix2, iy2), (129, 185, 16), 2)

                label = f"Track #{track_id}" if track_id is not None else "Matched Person"
                font = cv2.FONT_HERSHEY_SIMPLEX
                font_scale = max(0.45, min(w, h) / 1200.0)
                thickness = 1
                (tw, th), baseline = cv2.getTextSize(label, font, font_scale, thickness)

                # Label tag
                label_y1 = max(0, iy1 - th - baseline - 6)
                label_y2 = iy1
                label_x2 = min(w, ix1 + tw + 8)
                cv2.rectangle(frame, (ix1, label_y1), (label_x2, label_y2), (15, 23, 42), -1)
                cv2.putText(
                    frame,
                    label,
                    (ix1 + 4, iy1 - baseline - 3),
                    font,
                    font_scale,
                    (129, 185, 16),
                    thickness,
                    cv2.LINE_AA,
                )

        # Encode to JPEG
        encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), 90]
        success, buffer = cv2.imencode(".jpg", frame, encode_params)
        if not success:
            raise ValueError("Failed to encode frame to JPEG format")

        return buffer.tobytes()
    finally:
        cap.release()


@router.post("/upload", response_model=VideoResponse, status_code=status.HTTP_201_CREATED)
async def upload_video(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a video file to TraceVision.

    - Stores the video in `uploads/videos/`
    - Extracts metadata via OpenCV (fps, resolution, duration, total frames)
    - Records video metadata in PostgreSQL
    - Automatically queues a processing job for the video and starts AI pipeline
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected")

    valid_extensions = (".mp4", ".avi", ".mov", ".mkv", ".webm")
    if not file.filename.lower().endswith(valid_extensions):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format. Supported: {', '.join(valid_extensions)}"
        )

    try:
        video = await VideoService.save_upload(file=file, db=db)
        # Automatically create processing job
        job = await ProcessingService.create_job(video_id=video.id, db=db)
        await db.commit()

        # Trigger AI pipeline in background
        if background_tasks is not None:
            background_tasks.add_task(
                ProcessingService.execute_pipeline_task,
                video.id,
                video.file_path,
                job.id,
            )

        return video
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to process video upload: {str(e)}")


@router.get("", response_model=VideoListResponse)
async def list_videos(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """List all registered videos in the system."""
    query = select(Video).offset(skip).limit(limit).order_by(Video.uploaded_at.desc())
    result = await db.execute(query)
    videos = list(result.scalars().all())

    # Count total
    count_query = select(Video)
    total_result = await db.execute(count_query)
    total = len(list(total_result.scalars().all()))

    return VideoListResponse(videos=videos, total=total)


@router.get("/{video_id}", response_model=VideoResponse)
async def get_video(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Retrieve details and metadata for a specific video by UUID."""
    video = await VideoService.get_by_id(video_id=video_id, db=db)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


@router.get("/{video_id}/frame")
async def get_video_frame(
    video_id: uuid.UUID,
    timestamp: Optional[float] = Query(None, description="Video timestamp in seconds"),
    frame_number: Optional[int] = Query(None, description="0-based video frame number"),
    bbox: Optional[str] = Query(None, description="Bounding box coords as 'x1,y1,x2,y2'"),
    bbox_x1: Optional[float] = Query(None, description="BBox x1 coordinate"),
    bbox_y1: Optional[float] = Query(None, description="BBox y1 coordinate"),
    bbox_x2: Optional[float] = Query(None, description="BBox x2 coordinate"),
    bbox_y2: Optional[float] = Query(None, description="BBox y2 coordinate"),
    track_id: Optional[int] = Query(None, description="ByteTrack trajectory ID"),
    crop: bool = Query(False, description="Whether to crop the bounding box (True) or annotate the frame (False)"),
    db: AsyncSession = Depends(get_db),
):
    """
    On-Demand Dynamic Frame Extraction & Person Crop Endpoint.

    Extracts a frame from the original stored video at the given timestamp or frame_number,
    and returns either a cropped JPEG of the detected person or the full video frame
    annotated with the detection bounding box and track ID.
    """
    video = await VideoService.get_by_id(video_id=video_id, db=db)
    if not video:
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found in database")

    file_path = Path(video.file_path).resolve()
    upload_dir = Path(settings.UPLOAD_DIR).resolve()

    # Prevent directory traversal and arbitrary filesystem access
    try:
        file_path.relative_to(upload_dir)
    except ValueError:
        raise HTTPException(status_code=403, detail="Access denied: video file is outside allowed directory")

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Video file missing on disk: {file_path.name}")

    # Parse bounding box
    bbox_coords = None
    if bbox:
        try:
            parts = [float(p.strip()) for p in bbox.split(",")]
            if len(parts) == 4:
                bbox_coords = (parts[0], parts[1], parts[2], parts[3])
        except (ValueError, IndexError):
            pass
    elif all(v is not None for v in (bbox_x1, bbox_y1, bbox_x2, bbox_y2)):
        bbox_coords = (bbox_x1, bbox_y1, bbox_x2, bbox_y2)

    if crop and bbox_coords is None:
        raise HTTPException(
            status_code=400,
            detail="Bounding box parameters (bbox='x1,y1,x2,y2') are required when crop=true",
        )

    try:
        jpeg_bytes = await asyncio.to_thread(
            _extract_frame_sync,
            str(file_path),
            timestamp,
            frame_number,
            bbox_coords,
            track_id,
            crop,
        )

        filename_tag = f"{video.id}_{'crop' if crop else 'frame'}_{timestamp or frame_number or 0}.jpg"
        return Response(
            content=jpeg_bytes,
            media_type="image/jpeg",
            headers={
                "Cache-Control": "public, max-age=86400",
                "Content-Disposition": f'inline; filename="{filename_tag}"',
            },
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal frame extraction error: {str(e)}")
