"""Which cells of the published counts must be hidden.

The reader of the counts is assumed to know the total, the visible cells and this code,
which is public. A count below CELL_MIN must always keep at least two possible values.
Counts are tuples, in the order of the schema.
"""
from __future__ import annotations

from functools import lru_cache

CELL_MIN = 5
HIDDEN = "n.d."
_SMALL = CELL_MIN - 1
Shown = tuple[int | str, ...]  # one row of published cells: a count or HIDDEN


@lru_cache(maxsize=None)
def _possible(cells: tuple[int, ...], total: int, ceiling: tuple[int, int]) -> tuple[frozenset[int], ...]:
    """Values each hidden cell may have, given their sum and the smallest visible (count, position).

    CELL_MIN stands for "CELL_MIN or more". Either every hidden cell is small, or the last
    one hidden was a larger one, and hiding only the others was not safe.
    """
    found: list[set[int]] = [set() for _ in cells]
    others = len(cells) - 1
    if total <= _SMALL * len(cells):
        for values in found:
            values.update(range(max(0, total - _SMALL * others), min(_SMALL, total) + 1))
    for value in range(min(total, ceiling[0]), _SMALL, -1):
        for i, cell in enumerate(cells):
            rest = cells[:i] + cells[i + 1:]
            if not rest or (value, cell) >= ceiling or _is_safe(rest, total - value, (value, cell)):
                continue
            before = _possible(rest, total - value, (value, cell))
            if before[0]:
                found[i].add(CELL_MIN)
                for values, more in zip(found[:i] + found[i + 1:], before):
                    values |= more
    return tuple(map(frozenset, found))


@lru_cache(maxsize=None)
def _is_safe(cells: tuple[int, ...], total: int, ceiling: tuple[int, int]) -> bool:
    if total < CELL_MIN:  # a small group, whatever its split
        return False
    return all(len(values) > 1 or CELL_MIN in values for values in _possible(cells, total, ceiling))


@lru_cache(maxsize=200_000)
def suppress(counts: tuple[int, ...]) -> Shown:
    """Hide the cells below CELL_MIN, then the smallest visible ones until the result is safe.

    The decision depends only on what is shown, so that it gives nothing away.
    """
    visible = sorted((v, i) for i, v in enumerate(counts) if v >= CELL_MIN)
    hidden = [i for i, v in enumerate(counts) if v < CELL_MIN]
    while hidden and visible and not _is_safe(
            tuple(sorted(hidden)), sum(counts[i] for i in hidden), visible[0]):
        hidden.append(visible.pop(0)[1])
    return tuple(HIDDEN if i in hidden else v for i, v in enumerate(counts))


def suppress_multiple(counts: tuple[int, ...], total: int, none: int) -> Shown:
    """Hide the answers of a multiple choice; ``none`` is the position of "none of these".

    Every answer is a table of its own: who chose it and who did not, both known from the total.
    Every family chose something, so the cells add up at least to the total. When this leaves the
    hidden ones little room below CELL_MIN, one more cell is hidden: "none" or, if it is already
    hidden, the smallest visible one. The margin of one keeps two possible values also for a reader
    who knows why that cell was hidden.
    """
    shown = [suppress((count, total - count))[0] for count in counts]
    visible = [i for i, cell in enumerate(shown) if cell != HIDDEN]
    hidden = len(shown) - len(visible)
    if hidden and visible and total - sum(counts[i] for i in visible) >= _SMALL * hidden - 1:
        shown[none if none in visible else min(visible, key=lambda i: (counts[i], i))] = HIDDEN
    return tuple(shown)
