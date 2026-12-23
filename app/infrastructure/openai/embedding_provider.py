from openai import OpenAI


class OpenAIEmbeddingProvider:
    model_name = "text-embedding-3-small"
    dimensions = 1536

    def __init__(self, api_key: str) -> None:
        self._client = OpenAI(api_key=api_key)

    def embed_document(self, text: str) -> list[float]:
        return self._embed(text)

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        response = self._client.embeddings.create(model=self.model_name, input=text)
        return response.data[0].embedding