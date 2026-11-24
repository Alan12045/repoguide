"""BM25 keyword ranking over a repo's chunks: the lexical half of hybrid search.

Pure Python and dependency-free on purpose - a repo index is a few thousand chunks, so the
ranking cost is trivial, and tests need no downloads. Tokenization splits snake_case and
camelCase so a query for "url rule" matches the identifier `url_rule` and `addUrlRule`.
"""
import math
import re
from collections import Counter

_TOKEN_RE = re.compile(r"[A-Za-z]+|\d+")
_CAMEL_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")

# Question words and glue that match everywhere. The honesty gate scores the keyword half on
# content terms only, so "what is the capital of France" cannot pass on common words alone.
STOPWORDS = frozenset(
    "a an the is are was were be been being do does did doing have has had having i you he she it we they "
    "me him her us them my your his its our their this that these those there here what which who whom whose "
    "when where why how of in on at to from by for with about into through during before after above below "
    "and or but if then else so than too very can could will would shall should may might must not no nor "
    "as up down out off over under again further once".split()
)


def content_tokens(text: str) -> list[str]:
    """Query terms minus stopwords and single letters - the distinctive part of a question."""
    return [t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1]


def tokenize(text: str) -> list[str]:
    words: list[str] = []
    for raw in _TOKEN_RE.findall(text.replace("_", " ")):
        words.extend(part.lower() for part in _CAMEL_RE.findall(raw))
    return words


class BM25:
    """Classic Okapi BM25 over a fixed document set."""

    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.n_docs = len(documents)
        self._tf = [Counter(doc) for doc in documents]
        self._len = [len(doc) for doc in documents]
        self._avg_len = (sum(self._len) / self.n_docs) if self.n_docs else 0.0
        df: Counter = Counter()
        for doc in documents:
            df.update(set(doc))
        self._idf = {t: math.log(1 + (self.n_docs - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        avg = self._avg_len or 1.0
        out: list[float] = []
        for tf, doc_len in zip(self._tf, self._len):
            score = 0.0
            for term in query:
                freq = tf.get(term, 0)
                if not freq:
                    continue
                idf = self._idf.get(term, 0.0)
                score += idf * freq * (self.k1 + 1) / (freq + self.k1 * (1 - self.b + self.b * doc_len / avg))
            out.append(score)
        return out
