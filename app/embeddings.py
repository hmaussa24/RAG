from __future__ import annotations

from typing import Iterable

from app.config import Settings


class EmbeddingsClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider = settings.embeddings_provider
        self.model_name = settings.embeddings_model
        self._model = None

    def _ensure_model(self) -> None:
        if self.provider == "sentence_transformers":
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
            return
        raise ValueError(f"Proveedor de embeddings no soportado: {self.provider}")

    def embed_texts(self, texts: Iterable[str]) -> list[list[float]]:
        texts_list = list(texts)
        if not texts_list:
            return []
        self._ensure_model()
        vectors = self._model.encode(texts_list, normalize_embeddings=True)
        return [v.tolist() for v in vectors]

