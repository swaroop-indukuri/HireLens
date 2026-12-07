"""Check that evidence quotes really appear in the resume text."""

import re
import unicodedata

_TOKEN = re.compile(r"[^\W_]+")
_ELLIPSIS = re.compile(r"\u2026|\.{3,}")
MIN_QUOTE_CHARS = 2


def _tokens(s: str) -> list[str]:
    s = unicodedata.normalize("NFKC", s).replace("\u00ad", "").casefold()
    return _TOKEN.findall(s)


class QuoteVerifier:
    """Word-level matching, ignoring case, punctuation, bullets, line breaks and hyphens.

    A quote is verified only if its words appear contiguously, in order, in the text. A
    paraphrase therefore fails. Hyphenation at line ends ("exper-\\nience") is tolerated by
    also indexing a variant of the text with those breaks joined.
    """

    def __init__(self, text: str):
        joined = re.sub(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)", "", text)
        self._variants = [_tokens(text)]
        if joined != text:
            self._variants.append(_tokens(joined))
        self._index = [self._build_index(v) for v in self._variants]

    @staticmethod
    def _build_index(tokens: list[str]) -> dict[str, list[int]]:
        idx: dict[str, list[int]] = {}
        for i, t in enumerate(tokens):
            idx.setdefault(t, []).append(i)
        return idx

    @staticmethod
    def _find(tokens: list[str], index: dict[str, list[int]], seg: list[str], start: int) -> int:
        """Return the end position of the first match at or after `start`, else -1."""
        for pos in index.get(seg[0], []):
            if pos < start:
                continue
            if tokens[pos : pos + len(seg)] == seg:
                return pos + len(seg)
        return -1

    def verify(self, quote: str) -> bool:
        segments = [_tokens(s) for s in _ELLIPSIS.split(quote)]
        segments = [s for s in segments if s]
        if not segments or sum(len(t) for s in segments for t in s) < MIN_QUOTE_CHARS:
            return False
        for tokens, index in zip(self._variants, self._index, strict=True):
            pos = 0
            for seg in segments:
                pos = self._find(tokens, index, seg, pos)
                if pos == -1:
                    break
            else:
                return True
        return False


def find_spans(text: str, quote: str) -> list[tuple[int, int]]:
    """Character ranges in `text` where the quote's words appear (one range per ellipsis
    segment), for highlighting. Same word-level matching as QuoteVerifier, but on the visible
    text only; returns [] if the quote cannot be located."""
    norm = unicodedata.normalize("NFKC", text)
    if len(norm) != len(text):  # offsets would not line up with the original
        norm = text
    toks = [(m.group(0).casefold(), m.start(), m.end()) for m in _TOKEN.finditer(norm)]
    words = [t[0] for t in toks]
    spans: list[tuple[int, int]] = []
    pos = 0
    for seg in _ELLIPSIS.split(quote):
        seg_tokens = _tokens(seg)
        if not seg_tokens:
            continue
        n = len(seg_tokens)
        hit = next(
            (i for i in range(pos, len(words) - n + 1) if words[i : i + n] == seg_tokens), -1
        )
        if hit == -1:
            return []
        spans.append((toks[hit][1], toks[hit + n - 1][2]))
        pos = hit + n
    return spans
