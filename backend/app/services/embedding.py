"""One shared local embedding model for the whole app.

The indexer, the similar-repos ranker and future features all embed with the same
MiniLM. Loading it once (lazily, on first use) instead of per service keeps startup
fast and avoids holding duplicate model copies in memory. Tests keep injecting their
own fakes, so this is only the production default."""


class LazyDefaultEmbedding:
    """Chroma-compatible embedding function that loads the default model on first call."""

    def __init__(self) -> None:
        self._inner = None

    def _load(self):
        if self._inner is None:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            self._inner = DefaultEmbeddingFunction()
        return self._inner

    def __call__(self, input):
        return self._load()(input)

    embed_documents = __call__

    def embed_query(self, input):
        return self._load()(input)

    def name(self):
        return "default"
