"""Corpus loading, chunking and dependency-free retrieval (BM25-like)."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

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


class Retriever:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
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

    @classmethod
    def from_dir(cls, directory: Path) -> Retriever:
        chunks: list[Chunk] = []
        for path in sorted(Path(directory).glob("*.md")):
            chunks.extend(parse_document(path))
        return cls(chunks)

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
        q = tokenize(query)
        if not q or not self.chunks:
            return []
        scored = [(c, self.score(q, c)) for c in self.chunks]
        scored = [s for s in scored if s[1] > 0]
        scored.sort(key=lambda s: s[1], reverse=True)
        return scored[:top_k]
