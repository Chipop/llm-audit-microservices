"""Corpus loading, chunking and retrieval.

Two retrievers are combined (hybrid search):
- BM25 on Latin-script keywords. It only sees Latin letters, so a Darija question
  in Arabic script finds a document only through words like "CNIE".
- A multilingual sentence embedding (cosine similarity). It matches a Darija
  question to a French document by meaning.
Their rankings are merged with reciprocal rank fusion. Without an embedder the
retriever falls back to BM25 alone.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

STOPWORDS = frozenset(
    [
        "le",
        "la",
        "les",
        "un",
        "une",
        "des",
        "du",
        "de",
        "d",
        "l",
        "et",
        "ou",
        "a",
        "au",
        "aux",
        "en",
        "dans",
        "sur",
        "pour",
        "par",
        "avec",
        "sans",
        "est",
        "sont",
        "etre",
        "ce",
        "cet",
        "cette",
        "ces",
        "se",
        "sa",
        "son",
        "ses",
        "leur",
        "leurs",
        "qui",
        "que",
        "quoi",
        "dont",
        "il",
        "elle",
        "ils",
        "elles",
        "on",
        "nous",
        "vous",
        "je",
        "tu",
        "me",
        "te",
        "ne",
        "pas",
        "plus",
        "ca",
        "c",
        "qu",
        "s",
        "n",
        "y",
        "quel",
        "quelle",
        "quels",
        "quelles",
        "comment",
        "combien",
        "faut",
        "faire",
        "peut",
        "puis",
        "ai",
        "as",
        "mon",
        "ma",
        "mes",
        "ton",
        "ta",
        "tes",
        "votre",
        "vos",
        "notre",
        "nos",
    ]
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def tokenize(text: str) -> list[str]:
    cleaned = strip_accents(text.lower())
    return [t for t in _TOKEN_RE.findall(cleaned) if t not in STOPWORDS and len(t) > 1]


@dataclass
class Chunk:
    title: str
    section: str
    text: str
    source: str
    tokens: list[str] = field(default_factory=list, repr=False)

    def render(self) -> str:
        return f"[{self.title} - {self.section}]\n{self.text}"


def parse_document(path: Path) -> list[Chunk]:
    """One chunk per '##' section. Title comes from the '# ' line."""
    title = path.stem
    section: str | None = None
    buf: list[str] = []
    chunks: list[Chunk] = []

    def flush() -> None:
        if section is not None:
            body = " ".join(line.strip() for line in buf if line.strip()).strip()
            if body:
                chunks.append(Chunk(title, section, body, path.name))

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            flush()
            section = line[3:].strip()
            buf = []
        elif line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith(">"):
            continue
        elif section is not None:
            buf.append(line)
    flush()
    return chunks


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


class FastEmbedder:
    """Multilingual sentence embedding, run locally with ONNX (no network at run time)."""

    def __init__(self, model_name: str, cache_dir: str | None = None):
        from fastembed import TextEmbedding  # lazy: BM25-only mode does not need it

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._model.embed(texts)]


RRF_K = 60  # usual constant of reciprocal rank fusion


class Retriever:
    def __init__(self, chunks: list[Chunk], embedder: Embedder | None = None):
        self.chunks = chunks
        self.embedder = embedder
        self._vectors: list[list[float]] = []
        if embedder is not None and chunks:
            self._vectors = [_normalize(v) for v in embedder.embed([c.render() for c in chunks])]
        for c in chunks:
            # Title and section name count as searchable text.
            c.tokens = tokenize(f"{c.title} {c.section} {c.text}")
        n = len(chunks)
        df: dict[str, int] = {}
        for c in chunks:
            for t in set(c.tokens):
                df[t] = df.get(t, 0) + 1
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self._avgdl = (sum(len(c.tokens) for c in chunks) / n) if n else 1.0

    @property
    def mode(self) -> str:
        return "hybrid" if self._vectors else "bm25"

    @classmethod
    def from_dir(cls, directory: Path, embedder: Embedder | None = None) -> Retriever:
        chunks: list[Chunk] = []
        for path in sorted(Path(directory).glob("*.md")):
            chunks.extend(parse_document(path))
        return cls(chunks, embedder)

    def score(
        self, query_tokens: list[str], chunk: Chunk, k1: float = 1.5, b: float = 0.75
    ) -> float:
        if not chunk.tokens:
            return 0.0
        tf: dict[str, int] = {}
        for t in chunk.tokens:
            tf[t] = tf.get(t, 0) + 1
        dl = len(chunk.tokens)
        total = 0.0
        for q in set(query_tokens):
            f = tf.get(q, 0)
            if f:
                denom = f + k1 * (1 - b + b * dl / self._avgdl)
                total += self._idf.get(q, 0.0) * f * (k1 + 1) / denom
        return total

    def search(self, query: str, top_k: int = 2) -> list[tuple[Chunk, float]]:
        if not self._vectors:
            return self.search_bm25(query, top_k)
        pool = 20
        keyword = [c for c, _ in self.search_bm25(query, pool)]
        semantic = [c for c, _ in self.search_dense(query, pool)]
        fused: dict[int, float] = {}
        for ranking in (keyword, semantic):
            for rank, chunk in enumerate(ranking):
                fused[id(chunk)] = fused.get(id(chunk), 0.0) + 1.0 / (RRF_K + rank)
        by_id = {id(c): c for c in keyword + semantic}
        best = sorted(fused.items(), key=lambda item: item[1], reverse=True)[:top_k]
        return [(by_id[i], score) for i, score in best]

    def search_dense(self, query: str, top_k: int = 2) -> list[tuple[Chunk, float]]:
        if not self._vectors or self.embedder is None:
            return []
        q = _normalize(self.embedder.embed([query])[0])
        scored = [(c, sum(a * b for a, b in zip(q, v))) for c, v in zip(self.chunks, self._vectors)]
        scored.sort(key=lambda s: s[1], reverse=True)
        return scored[:top_k]

    def search_bm25(self, query: str, top_k: int = 2) -> list[tuple[Chunk, float]]:
        q = tokenize(query)
        if not q or not self.chunks:
            return []
        scored = [(c, self.score(q, c)) for c in self.chunks]
        scored = [s for s in scored if s[1] > 0]
        scored.sort(key=lambda s: s[1], reverse=True)
        return scored[:top_k]
