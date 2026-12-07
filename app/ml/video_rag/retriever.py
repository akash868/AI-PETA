from __future__ import annotations

from app.ml.video_rag.config import VideoRagSettings, get_video_rag_settings
from app.ml.video_rag.embedder import Embedder
from app.ml.video_rag.qdrant_store import QdrantStore, SearchResult


class RetrievalError(RuntimeError):
    pass


class Retriever:
    def __init__(
        self,
        settings: VideoRagSettings | None = None,
        embedder: Embedder | None = None,
        store: QdrantStore | None = None,
    ) -> None:
        self.settings = settings or get_video_rag_settings()
        self.embedder = embedder or Embedder(self.settings)
        self.store = store or QdrantStore(self.settings)

    def retrieve(self, question: str, video_id: str, student_profile_id: str) -> list[SearchResult]:
        if not question or not question.strip():
            raise RetrievalError("Question is required.")
        try:
            query_vector = self.embedder.embed_text(question.strip())
            return self.store.search(
                query_vector=query_vector,
                video_id=video_id,
                student_profile_id=student_profile_id,
            )
        except Exception as exc:
            raise RetrievalError("Could not retrieve relevant video information.") from exc
