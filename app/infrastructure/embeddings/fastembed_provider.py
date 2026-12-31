from pathlib import Path

from fastembed import TextEmbedding

from app.infrastructure.utils.vectors import l2_normalize

DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class FastEmbedProvider:
    model_name = DEFAULT_MODEL
    dimensions = 384

    def __init__(self, cache_dir: Path) -> None:
        self._model = TextEmbedding(self.model_name, cache_dir=str(cache_dir))
        self._model = TextEmbedding(
        self.model_name, cache_dir=str(cache_dir), lazy_load=True
)

    def embed_document(self, text: str) -> list[float]:
        vector = next(iter(self._model.passage_embed([text])))
        return l2_normalize(vector).tolist()

    def embed_query(self, text: str) -> list[float]:
        vector = next(iter(self._model.query_embed(text)))
        return l2_normalize(vector).tolist()