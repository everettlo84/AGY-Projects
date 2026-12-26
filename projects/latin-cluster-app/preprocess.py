"""Classical Latin text normalization, proper-noun masking, and chunking.

Fixes three accuracy-degrading bugs found in the legacy CLTK/K-Means pipeline:
1. Strips Unicode macrons/diacritics (NFKD) so macronized and plain Latin match.
2. Normalizes classical/modern orthography (v -> u, j -> i) to prevent models
   from memorizing publisher/edition conventions instead of authorial style.
3. Preserves function words (stopwords) and surface inflections, which carry
   the strongest topic-independent stylometric signal in inflected Latin.
"""

from __future__ import annotations

import re
import unicodedata
from typing import List


_NON_WORD_RE = re.compile(r"[^\w\s]+")
_DIGIT_RE = re.compile(r"\d+")
_WS_RE = re.compile(r"\s+")
_TOKEN_SCAN_RE = re.compile(r"[A-Za-z]+|[^A-Za-z\s]+|\s+")
_SENTENCE_END_CHARS = set(".!?;:")


def strip_diacritics(text: str) -> str:
    """Remove macrons and combining diacritical marks via Unicode NFKD."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_latin(text: str) -> str:
    """Normalize Latin text for surface + character n-gram stylometry.

    - Strips macrons/diacritics
    - Lowercases
    - Unifies v -> u and j -> i (classical orthography)
    - Removes digits and collapses whitespace (keeps function words intact)
    """
    if not text:
        return ""
    cleaned = strip_diacritics(text).lower()
    cleaned = cleaned.replace("v", "u").replace("j", "i")
    cleaned = _DIGIT_RE.sub(" ", cleaned)
    cleaned = _NON_WORD_RE.sub(" ", cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def normalize_latin_masked(text: str) -> str:
    """Normalize Latin text while masking mid-sentence capitalized proper nouns.

    Replaces capitalized tokens that do not begin a sentence with `__proper__`
    so the model learns syntax, function-word habits, and morphological cadence
    rather than memorizing character or place names (e.g., Aeneas, Gallia, Otho).
    """
    if not text:
        return ""
    stripped = strip_diacritics(text)
    tokens = _TOKEN_SCAN_RE.findall(stripped)
    out: List[str] = []
    at_sentence_start = True

    for tok in tokens:
        if tok.isspace():
            out.append(" ")
            continue
        if tok.isalpha():
            if not at_sentence_start and tok[0].isupper():
                out.append("__proper__")
            else:
                out.append(tok.lower().replace("v", "u").replace("j", "i"))
            at_sentence_start = False
        else:
            if any(ch in _SENTENCE_END_CHARS for ch in tok):
                at_sentence_start = True
            out.append(" ")

    joined = _DIGIT_RE.sub(" ", "".join(out))
    return _WS_RE.sub(" ", joined).strip()


def chunk_text(text: str, window_words: int = 50, stride_words: int = 25) -> List[str]:
    """Split longer passages into overlapping windows matching training length.

    Passages <= window_words * 1.4 are returned as a single chunk so short
    snippets are not fragmented unnecessarily.
    """
    words = text.strip().split()
    if not words:
        return []
    if len(words) <= int(window_words * 1.4):
        return [" ".join(words)]

    chunks: List[str] = []
    start = 0
    while start < len(words):
        end = min(start + window_words, len(words))
        chunk = words[start:end]
        if len(chunk) >= 15 or not chunks:
            chunks.append(" ".join(chunk))
        if end == len(words):
            break
        start += stride_words
    return chunks
