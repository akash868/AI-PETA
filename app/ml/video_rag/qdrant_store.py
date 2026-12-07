from __future__ import annotations

import hashlib
from dataclasses import dataclass

from app.ml.video_rag.config import VideoRagSettings, get_video_rag_settings
from app.ml.video_rag.transcript_chunker import TranscriptChunk


class QdrantStoreError(RuntimeError):
    pass


@dataclass
class SearchResult:
    text: str
    video_name: str
    chunk_id: str
    start_time: float
    end_time: float
    score: float


class QdrantStore:
    def __init__(self, settings: VideoRagSettings | None = None) -> None:
        self.settings = settings or get_video_rag_settings()
        self._client = None

    def ensure_collection(self) -> None:
        from qdrant_client.http import models as qmodels

        client = self._get_client()
        try:
            existing = client.get_collections()
            names = {collection.name for collection in existing.collections}
            if self.settings.collection_name in names:
                info = client.get_collection(self.settings.collection_name)
                if info.config.params.vectors.size != self.settings.embedding_dimension:
                    raise QdrantStoreError("Existing video Qdrant collection has an incompatible vector size.")
                return

            client.create_collection(
                collection_name=self.settings.collection_name,
                vectors_config=qmodels.VectorParams(
                    size=self.settings.embedding_dimension,
                    distance=qmodels.Distance.COSINE,
                ),
            )
        except QdrantStoreError:
            raise
        except Exception as exc:
            raise QdrantStoreError("Could not prepare local video retrieval index.") from exc

    def upsert_chunks(self, chunks: list[TranscriptChunk], vectors: list[list[float]]) -> int:
        from qdrant_client.http import models as qmodels

        if len(chunks) != len(vectors):
            raise QdrantStoreError("Chunk/vector count mismatch.")
        if not chunks:
            return 0

        points = []
        for chunk, vector in zip(chunks, vectors):
            if len(vector) != self.settings.embedding_dimension:
                raise QdrantStoreError("Vector dimension mismatch.")
            points.append(
                qmodels.PointStruct(
                    id=self._point_id_for(chunk.chunk_id),
                    vector=vector,
                    payload={
                        "text": chunk.text,
                        "video_name": chunk.video_name,
                        "source_type": chunk.source_type,
                        "chunk_id": chunk.chunk_id,
                        "start_time": chunk.start_time,
                        "end_time": chunk.end_time,
                        "video_id": chunk.video_id,
                        "student_profile_id": chunk.student_profile_id,
                    },
                )
            )

        try:
            self._get_client().upsert(collection_name=self.settings.collection_name, points=points)
        except Exception as exc:
            raise QdrantStoreError("Could not store video transcript chunks.") from exc
        return len(points)

    def search(
        self,
        query_vector: list[float],
        video_id: str,
        student_profile_id: str,
        limit: int | None = None,
    ) -> list[SearchResult]:
        from qdrant_client.http import models as qmodels

        if len(query_vector) != self.settings.embedding_dimension:
            raise QdrantStoreError("Query vector dimension mismatch.")

        query_filter = qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="video_id",
                    match=qmodels.MatchValue(value=video_id),
                ),
                qmodels.FieldCondition(
                    key="student_profile_id",
                    match=qmodels.MatchValue(value=student_profile_id),
                ),
            ]
        )
        try:
            response = self._get_client().query_points(
                collection_name=self.settings.collection_name,
                query=query_vector,
                limit=limit or self.settings.retrieval_limit,
                score_threshold=self.settings.retrieval_score_threshold,
                query_filter=query_filter,
            )
        except Exception as exc:
            raise QdrantStoreError("Video retrieval search failed.") from exc

        results = []
        for hit in response.points:
            payload = hit.payload or {}
            results.append(
                SearchResult(
                    text=payload.get("text", ""),
                    video_name=payload.get("video_name", "uploaded video"),
                    chunk_id=payload.get("chunk_id", ""),
                    start_time=float(payload.get("start_time", 0.0) or 0.0),
                    end_time=float(payload.get("end_time", 0.0) or 0.0),
                    score=float(hit.score),
                )
            )
        return results

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:
            raise QdrantStoreError("The qdrant-client package is required for video retrieval.") from exc
        self._client = QdrantClient(path=str(self.settings.qdrant_path))
        return self._client

    @staticmethod
    def _point_id_for(chunk_id: str) -> int:
        digest = hashlib.sha256(chunk_id.encode("utf-8")).hexdigest()
        return int(digest[:15], 16)
