"""
BM25 keyword retriever for the chatbot.

It indexes every stored chunk in memory and returns the chunks that best match a
question, together with their document title and page number (used for citations).
The index rebuilds itself automatically when chunks are added, removed or replaced.

The tokenizer is tuned for this project:
  - Hindi (Devanagari) and English text are both supported.
  - Common English, Hinglish and Hindi filler words are ignored.
  - Semester numbers are normalised, so "7th semester", "seventh semester" and
    "SEMESTER- VII" all produce the token "7".

A dense (embedding) retriever can be added later next to this class and merged
with these results using Reciprocal Rank Fusion.
"""
import re
import threading
from dataclasses import dataclass, replace

from rank_bm25 import BM25Okapi
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models

# \w plus the whole Devanagari block: Hindi vowel signs are combining marks that
# \w alone does not match, which would split Hindi words into pieces.
TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+")
ORDINAL_RE = re.compile(r"^(\d+)(?:st|nd|rd|th)$")

ORDINAL_WORDS = {"first": "1", "second": "2", "third": "3", "fourth": "4",
                 "fifth": "5", "sixth": "6", "seventh": "7", "eighth": "8"}
# "i" is left out on purpose because it is far more often the pronoun "I".
ROMAN_NUMERALS = {"ii": "2", "iii": "3", "iv": "4", "v": "5",
                  "vi": "6", "vii": "7", "viii": "8"}

STOPWORDS = {
    # English
    "a", "an", "the", "is", "are", "was", "were", "be", "of", "in", "on", "at", "to",
    "for", "and", "or", "what", "which", "who", "how", "when", "where", "do", "does",
    "did", "me", "my", "i", "tell", "please", "about", "this", "that", "with", "from",
    "by", "it", "there",
    # Hinglish
    "kya", "hai", "hain", "ka", "ki", "ke", "ko", "mein", "se", "par", "pe", "kab",
    "kaun", "kaunsa", "kaise", "kitna", "kitne", "kitni", "mera", "meri", "mere",
    "batao", "bataiye", "btao", "aur", "ya", "tha", "hoga", "hogi", "h", "ho", "kr",
    "kar", "karna", "wala", "wali", "wale", "kuch",
    # Hindi
    "का", "की", "के", "को", "में", "से", "पर", "है", "हैं", "क्या", "कब", "कौन",
    "कैसे", "कितना", "कितने", "कितनी", "मेरा", "मेरी", "और", "या", "था", "थे", "होगा",
}


def stem(token: str) -> str:
    """Very light plural handling so "credits" matches "credit"."""
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    tokens = []
    for raw in TOKEN_RE.findall(text.lower()):
        raw = ORDINAL_WORDS.get(raw) or ROMAN_NUMERALS.get(raw) or raw
        match = ORDINAL_RE.match(raw)
        if match:
            raw = match.group(1)
        if raw in STOPWORDS:
            continue
        tokens.append(stem(raw))
    return tokens


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: int
    document_id: int
    title: str
    doc_type: str
    page_number: int
    text: str
    score: float = 0.0


class BM25Retriever:
    def __init__(self, chunks: list[RetrievedChunk]):
        self._chunks = chunks
        # The title is indexed too, so a question that names the document still matches.
        corpus = [tokenize(f"{c.title} {c.text}") for c in chunks]
        self._token_sets = [set(tokens) for tokens in corpus]
        self._bm25 = BM25Okapi(corpus) if chunks else None

    def __len__(self) -> int:
        return len(self._chunks)

    def search(self, query: str, k: int = 4, doc_type: str | None = None) -> list[RetrievedChunk]:
        """
        Return up to k chunks ordered by relevance. A chunk is only returned if it
        shares at least one word with the question. (The BM25 score alone cannot
        decide this: in a very small collection it can be zero or negative even
        for a chunk that matches.)
        """
        tokens = tokenize(query)
        if not tokens or self._bm25 is None:
            return []

        wanted = set(tokens)
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)

        results = []
        for i in ranked:
            if not (wanted & self._token_sets[i]):
                continue
            chunk = self._chunks[i]
            if doc_type and chunk.doc_type != doc_type:
                continue
            results.append(replace(chunk, score=round(float(scores[i]), 3)))
            if len(results) == k:
                break
        return results


# ---------- Cache that rebuilds itself when the chunks change ----------
_lock = threading.Lock()
_cache: dict = {"signature": None, "retriever": None}


def _signature(db: Session) -> tuple:
    C = models.DocumentChunk
    row = db.execute(select(func.count(C.id),
                            func.coalesce(func.max(C.id), 0),
                            func.coalesce(func.sum(func.length(C.text)), 0))).one()
    return tuple(row)


def get_retriever(db: Session) -> BM25Retriever:
    """Return the shared retriever, rebuilding it first if any chunk has changed."""
    signature = _signature(db)
    with _lock:
        if _cache["signature"] != signature:
            C, D = models.DocumentChunk, models.Document
            rows = db.execute(
                select(C.id, C.document_id, D.title, D.doc_type, C.page_number, C.text)
                .join(D, D.id == C.document_id)
                .order_by(C.id)
            ).all()
            _cache["retriever"] = BM25Retriever([RetrievedChunk(*row) for row in rows])
            _cache["signature"] = signature
        return _cache["retriever"]