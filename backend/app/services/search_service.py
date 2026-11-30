"""
Search Service
~~~~~~~~~~~~~~~
Handles Qdrant similarity search and result assembly.

NOTE: The actual Qdrant query logic is a PLACEHOLDER. The real implementation
will be added once the AI pipeline (OSNet embedding extraction) is integrated.
For now, the service returns mock results to allow frontend development.
"""

import asyncio
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.models import SearchRequest, SearchResult, DetectedPerson, Video
from app.config import settings

# Ensure ai-engine is in sys.path
ROOT_DIR = Path(__file__).resolve().parents[3]
AI_ENGINE_DIR = ROOT_DIR / "ai-engine"
if str(AI_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ENGINE_DIR))

from embeddings.embedding_store import EmbeddingStore
from pipeline.query_processor import QueryProcessor

logger = logging.getLogger(__name__)


class SearchService:
    """Service for person search via OSNet query processing and Qdrant similarity search."""

    _query_processor: Optional[QueryProcessor] = None

    @classmethod
    def get_query_processor(cls) -> QueryProcessor:
        """Singleton accessor for QueryProcessor."""
        if cls._query_processor is None:
            store = EmbeddingStore(
                host=settings.QDRANT_HOST,
                port=settings.QDRANT_PORT,
                collection_name=settings.QDRANT_COLLECTION,
                url=settings.QDRANT_URL,
                api_key=settings.QDRANT_API_KEY,
            )
            cls._query_processor = QueryProcessor(embedding_store=store)
        return cls._query_processor

    @classmethod
    async def create_search_request(
        cls,
        reference_image_path: str,
        db: AsyncSession,
        user_id: Optional[uuid.UUID] = None,
        video_id: Optional[uuid.UUID] = None,
    ) -> SearchRequest:
        """
        Create a new search request, execute OSNet feature extraction and Qdrant similarity search,
        and persist ranked match rows into PostgreSQL.
        """
        search_request = SearchRequest(
            id=uuid.uuid4(),
            user_id=user_id,
            reference_image_path=reference_image_path,
            status="processing",
            created_at=datetime.utcnow(),
        )
        db.add(search_request)
        await db.flush()

        try:
            qp = cls.get_query_processor()
            video_ids = [str(video_id)] if video_id else None
            matches = await asyncio.to_thread(
                qp.search_person,
                reference_image_path=reference_image_path,
                video_ids=video_ids,
                limit=20,
                threshold=0.30,
            )

            current_rank = 1
            for match in matches:
                bbox = match.get("bbox", [0, 0, 0, 0])
                vid_raw = match.get("video_id")
                try:
                    video_uuid = uuid.UUID(str(vid_raw)) if vid_raw else None
                except (ValueError, TypeError):
                    video_uuid = None

                # Exclude orphan results whose video records do not exist in PostgreSQL
                if video_uuid is None:
                    continue

                vid_stmt = select(Video.id).where(Video.id == video_uuid)
                vid_exists = (await db.execute(vid_stmt)).scalar_one_or_none()
                if not vid_exists:
                    continue

                dp_uuid = None
                track_id = match.get("track_id")
                if track_id is not None:
                    dp_stmt = select(DetectedPerson).where(
                        DetectedPerson.video_id == video_uuid,
                        DetectedPerson.track_id == track_id,
                    )
                    dp_res = await db.execute(dp_stmt)
                    dp_obj = dp_res.scalar_one_or_none()
                    if dp_obj:
                        dp_uuid = dp_obj.id

                result_row = SearchResult(
                    id=uuid.uuid4(),
                    search_request_id=search_request.id,
                    detected_person_id=dp_uuid,
                    video_id=video_uuid,
                    similarity_score=float(match.get("similarity_score", 0.0)),
                    rank=current_rank,
                    matched_frame=int(match.get("frame_number", 0)),
                    matched_timestamp=float(match.get("timestamp", 0.0)),
                    bbox_x1=float(bbox[0]),
                    bbox_y1=float(bbox[1]),
                    bbox_x2=float(bbox[2]),
                    bbox_y2=float(bbox[3]),
                )
                db.add(result_row)
                current_rank += 1

            search_request.status = "completed"
            search_request.completed_at = datetime.utcnow()
            await db.flush()

        except Exception as e:
            logger.error("Failed to execute search for %s: %s", search_request.id, str(e), exc_info=True)
            search_request.status = "failed"
            await db.flush()
            raise e

        return search_request

    @staticmethod
    async def get_search_request(
        search_id: uuid.UUID, db: AsyncSession
    ) -> Optional[SearchRequest]:
        """Get a search request by ID."""
        result = await db.execute(
            select(SearchRequest).where(SearchRequest.id == search_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_search_results(
        search_id: uuid.UUID, db: AsyncSession
    ) -> tuple[Optional[SearchRequest], List[SearchResult]]:
        """
        Get search results for a given search request.

        Returns the SearchRequest and its associated SearchResult rows,
        each eagerly loaded with the detected_person and video relationships
        so the response can include enriched details.
        """
        # Fetch the search request
        req_result = await db.execute(
            select(SearchRequest).where(SearchRequest.id == search_id)
        )
        search_request = req_result.scalar_one_or_none()

        if search_request is None:
            return None, []

        # Fetch results with eager-loaded relationships
        results_query = (
            select(SearchResult)
            .where(SearchResult.search_request_id == search_id)
            .options(
                selectinload(SearchResult.detected_person),
                selectinload(SearchResult.video),
            )
            .order_by(SearchResult.rank)
        )
        results_result = await db.execute(results_query)
        results = list(results_result.scalars().all())

        # Exclude orphan results whose video records do not exist in PostgreSQL
        valid_results = [r for r in results if r.video is not None]

        # Populate dynamic URLs for frame, crop, and playable video
        for r in valid_results:
            bbox_parts = []
            if r.bbox_x1 is not None and r.bbox_y1 is not None and r.bbox_x2 is not None and r.bbox_y2 is not None:
                bbox_parts = [f"{r.bbox_x1:.1f}", f"{r.bbox_y1:.1f}", f"{r.bbox_x2:.1f}", f"{r.bbox_y2:.1f}"]
            bbox_param = f"&bbox={','.join(bbox_parts)}" if bbox_parts else ""

            track_id = r.detected_person.track_id if r.detected_person else None
            track_param = f"&track_id={track_id}" if track_id is not None else ""

            ts = r.matched_timestamp if r.matched_timestamp is not None else 0.0
            frame_num = r.matched_frame or 0

            r.crop_url = f"/api/videos/{r.video_id}/frame?timestamp={ts:.3f}&frame_number={frame_num}{bbox_param}&crop=true{track_param}"
            r.frame_url = f"/api/videos/{r.video_id}/frame?timestamp={ts:.3f}&frame_number={frame_num}{bbox_param}&crop=false{track_param}"

            if r.video and r.video.filename:
                r.video_url = f"/static/uploads/videos/{r.video.filename}"
                r.video.video_url = f"/static/uploads/videos/{r.video.filename}"

        return search_request, valid_results
