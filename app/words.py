"""Which item or event somebody means: a thing typed twice, or a word said out loud."""

from __future__ import annotations

import re
from collections.abc import Sequence

# Swedish endings that belong to the same word: gurk-a/-an/-or/-orna, bull-e/-en/-ar, tomat/-en/-er, ägg/-et/-en.
_ENDINGS = ({"a", "an", "or", "orna"}, {"e", "en", "ar", "arna"}, {"", "en", "ar", "arna"}, {"", "en", "er", "erna"},
            {"", "et", "en"})
_AFTER_VOWEL = ({"", "n", "r", "rna"}, {"", "t", "n", "na"})  # sko/-n/-r, äpple/-t/-n
_VOWELS = "aeiouyåäöé"


def words(text: str) -> list[str]:
    return re.sub(r"[^\w%/]+", " ", text.casefold()).split()


def _same_word(a: str, b: str) -> bool:
    """'mjölken' is 'mjölk' and 'gurkor' is 'gurka', but 'ostkaka' isn't 'ost' and 'glass' isn't 'glas'."""
    if a == b:
        return True
    for n in range(2, min(len(a), len(b)) + 1):
        if a[:n] != b[:n]:
            return False
        rest = {a[n:], b[n:]}
        if any(rest <= e for e in _ENDINGS) or (a[n - 1] in _VOWELS and any(rest <= e for e in _AFTER_VOWEL)):
            return True
    return False


def same_thing(a: str, b: str) -> bool:
    """'Mjölk ' and 'mjölk' are the same item, and so are 'Tomat' and 'tomater'; amounts still count."""
    left, right = words(a), words(b)
    return len(left) == len(right) and all(map(_same_word, left, right))


def meant(said: str, texts: Sequence[str]) -> int | None:
    """The index of the item somebody means by name: every word said is in it, and it has the fewest words more."""
    wanted = words(said)
    best, fewest = None, None
    for index, text in enumerate(texts):
        written = words(text)
        if wanted and all(any(_same_word(word, other) for other in written) for word in wanted):
            extra = len(written) - len(wanted)
            if fewest is None or extra < fewest:
                best, fewest = index, extra
    return best


def mentions(search: str, text: str) -> int:
    """How many of the words looked for are in a text. Parts of words count, as Swedish joins them: 'tandläkare'
    finds 'Tandläkarbesök' and 'kalas' finds 'Barnkalas'."""
    written = words(text)
    found = 0
    for word in words(search):
        if len(word) <= 3:  # BVC, dop: only as the start of a word
            found += any(other.startswith(word) for other in written)
        else:
            stem = word[:-2] if len(word) >= 8 else word[:-1] if len(word) >= 6 else word
            found += any(stem in other for other in written)
    return found
