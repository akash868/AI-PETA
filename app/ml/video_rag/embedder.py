from __future__ import annotations

from app.ml.video_rag.config import VideoRagSettings, get_video_rag_settings


class EmbeddingError(RuntimeError):
    pass


class Embedder:
    def __init__(self, settings: VideoRagSettings | None = None) -> None:
        self.settings = settings or get_video_rag_settings()
        self._model = None

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts or any(not text or not text.strip() for text in texts):
            raise EmbeddingError("Cannot embed empty text.")

        model = self._get_model()
        try:
            output = model.encode(
                texts,
                batch_size=12,
                max_length=8192,
                return_dense=True,
                return_sparse=False,
                return_colbert_vecs=False,
            )
            dense_vectors = output["dense_vecs"]
        except Exception as exc:
            raise EmbeddingError("Embedding generation failed.") from exc

        vectors = [list(map(float, vector)) for vector in dense_vectors]
        for vector in vectors:
            if len(vector) != self.settings.embedding_dimension:
                raise EmbeddingError("Embedding dimension does not match VIDEO_RAG_EMBEDDING_DIMENSION.")
        return vectors

    def _get_model(self):
        if self._model is not None:
            return self._model
        try:
            from FlagEmbedding import BGEM3FlagModel
        except ImportError as exc:
            raise EmbeddingError("The FlagEmbedding package is required for video retrieval.") from exc
        try:
            self._model = BGEM3FlagModel(self.settings.embedding_model, use_fp16=False)
        except Exception as exc:
            raise EmbeddingError("Could not load the video embedding model.") from exc
        return self._model
