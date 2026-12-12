"""Deterministic, bounded interleaving over chronologically ordered content."""

from itertools import islice
from typing import Iterable, Iterator


FEED_LOOKAHEAD = 12


def diversified_content_ids(rows: Iterable[tuple[int, int]]) -> Iterator[int]:
    """Prefer a different creator within the next twelve chronological items."""
    remaining = iter(rows)
    window = list(islice(remaining, FEED_LOOKAHEAD))
    last_creator = None
    while window:
        index = next((i for i, (_, creator_id) in enumerate(window) if creator_id != last_creator), 0)
        content_id, last_creator = window.pop(index)
        window.extend(islice(remaining, 1))
        yield content_id
