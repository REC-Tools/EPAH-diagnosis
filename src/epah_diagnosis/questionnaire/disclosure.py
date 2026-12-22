"""Which cells of the published counts must be hidden, and which updates must wait.

The reader of the counts is assumed to know the total, the visible cells, this code
(it is public) and every table published before. A count below CELL_MIN must always
keep at least two possible values. Counts are tuples, in the order of the schema.
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache
from itertools import product

CELL_MIN = 5
HIDDEN = "n.d."
# Alternatives examined before giving up, and the same when checking one of them. Lower values
# are NOT safer: alternatives that give up are not published, so fewer remain for the reader
# (with MAX_NESTED = 30 the tests find recoverable counts).
MAX_STATES = 1_000
MAX_NESTED = 100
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


def one_value(counts: tuple[int, ...]) -> bool:
    """True when all the answers are the same."""
    return sum(1 for v in counts if v) == 1


def step_is_possible(old: tuple[int, ...], new: tuple[int, ...], added: int, removed: int) -> bool:
    """True when `added` new and `removed` withdrawn answers can lead from old to new."""
    gained = sum(max(0, b - a) for a, b in zip(old, new))
    lost = sum(max(0, a - b) for a, b in zip(old, new))
    return gained <= added and lost <= removed


History = tuple[tuple[int, int, tuple[int, ...]], ...]  # (added, removed, counts) of each table


def publish(history: History, published: tuple[Shown, ...], sensitive: bool) -> Shown | None:
    """What to show for the last table of one question, given the `published` ones before it.

    The reader compares the tables too: when the table alone is safe but the series is not,
    the whole question is hidden this time. None means that even this would give away a
    small count, so the update of the municipality must wait.
    """
    shown = suppress(history[-1][2])
    everything = (HIDDEN,) * len(shown)
    if len(history) == 1:
        return shown
    for choice in dict.fromkeys((shown, everything)):
        if _series_is_safe(history, (*published, choice), sensitive, MAX_STATES):
            return choice
    return None


@lru_cache(maxsize=200_000)
def _mixed_step(old: tuple[int, ...], new: tuple[int, ...], added: int, removed: int) -> bool:
    """True when old can lead to new without the added, or the withdrawn, answers all agreeing.

    An answer withdrawn and one added with the same value leave no trace: try every such split.
    """
    lost = [max(0, a - b) for a, b in zip(old, new)]
    gained = [max(0, b - a) for a, b in zip(old, new)]
    room = [min(a, b) for a, b in zip(old, new)]

    def place(i: int, left: int, extra: tuple[int, ...]) -> bool:
        if i == len(room):
            return not left and not (one_value(tuple(x + e for x, e in zip(lost, extra)))
                                     or one_value(tuple(x + e for x, e in zip(gained, extra))))
        return any(place(i + 1, left - e, (*extra, e)) for e in range(min(left, room[i]) + 1))

    return place(0, removed - sum(lost), ())


def _pinned(shown: tuple[Shown, ...], totals: list[int], links: list[tuple[int, int]]) -> bool:
    """Quick test on minimum and maximum: True when a small count can only have one value."""
    low, high = [], []
    for row, total in zip(shown, totals):
        hidden = tuple(i for i, v in enumerate(row) if v == HIDDEN)
        visible = [(v, i) for i, v in enumerate(row) if v != HIDDEN]
        low.append([0 if v == HIDDEN else v for v in row])
        high.append([total if v == HIDDEN else v for v in row])
        if hidden and visible:
            rest, ceiling = total - sum(v for v, _ in visible), min(visible)
            for n, i in enumerate(hidden):
                small = (rest <= _SMALL * len(hidden)
                         and CELL_MIN not in _possible(hidden, rest, ceiling)[n])
                high[-1][i] = _SMALL if small else ceiling[0]
    changed = True
    while changed:
        before = [row[:] for row in low + high]
        for lo, hi, total in zip(low, high, totals):
            for i in range(len(lo)):
                lo[i] = max(lo[i], total - sum(hi) + hi[i])
                hi[i] = min(hi[i], total - sum(lo) + lo[i])
        for t, (added, removed) in enumerate(links[1:], start=1):
            gained = [max(0, b - a) for a, b in zip(high[t - 1], low[t])]
            lost = [max(0, a - b) for a, b in zip(low[t - 1], high[t])]
            for i in range(len(gained)):
                more, less = added - sum(gained) + gained[i], removed - sum(lost) + lost[i]
                high[t][i] = min(high[t][i], high[t - 1][i] + more)
                low[t - 1][i] = max(low[t - 1][i], low[t][i] - more)
                low[t][i] = max(low[t][i], low[t - 1][i] - less)
                high[t - 1][i] = min(high[t - 1][i], high[t][i] + less)
        changed = before != low + high
    return any(a == b < CELL_MIN for lo, hi in zip(low, high) for a, b in zip(lo, hi))


@lru_cache(maxsize=200_000)
def _series_is_safe(history: History, shown: tuple[Shown, ...], sensitive: bool, limit: int) -> bool | None:
    """True when every small count of every table keeps two values, given what is shown.

    None when `limit` alternatives were not enough to tell.

    Starting from the real counts, answers are moved from one value to another, over any run
    of consecutive tables. Among the alternatives found, only those that would have been
    published identically count. They all reach each other, so they all lead to the same
    decision: a published update tells the reader nothing more than its tables. This does not
    cover an update that waits: who knows that answers have arrived may learn from the wait.
    """
    links = [(added, removed) for added, removed, _ in history]
    start = tuple(counts for _, _, counts in history)
    pending = {(t, i): v for t, counts in enumerate(start) for i, v in enumerate(counts) if v < CELL_MIN}
    if not pending:
        return True
    last = len(start) - 1
    everything = (HIDDEN,) * len(shown[0])
    cells = [frozenset(i for i, v in enumerate(row) if v == HIDDEN) for row in shown]
    if _pinned(shown, [sum(counts) for counts in start], links):
        return False

    def possible(tables, t: int) -> bool:
        """The answers added and withdrawn can lead from table t - 1 to table t."""
        if not 0 < t <= last:
            return True
        return (step_is_possible(tables[t - 1], tables[t], *links[t])
                and (not sensitive or _mixed_step(tables[t - 1], tables[t], *links[t])))

    def same_output(tables) -> bool:
        """Enough to look at each table: whether it is then safe is the same for all alternatives."""
        for t, counts in enumerate(tables):
            alone = suppress(counts)
            if alone != shown[t] and (t == 0 or shown[t] != everything or _series_is_safe(
                    tuple((*link, c) for link, c in zip(links[:t + 1], tables)), (*shown[:t], alone),
                    sensitive, MAX_NESTED) is not False):
                return False
        return True

    size, seen, queue = len(everything), {start}, deque([start])
    while queue:
        tables = queue.popleft()
        moves = ((source, target, first, amount)
                 for first, source, target in product(range(last + 1), range(size), range(size))
                 if source != target and {source, target} <= cells[first]
                 for amount in range(1, tables[first][source] + 1))
        for source, target, first, amount in moves:
            moved = list(tables)
            for t in range(first, last + 1):
                if not {source, target} <= cells[t] or tables[t][source] < amount:
                    break
                row = list(tables[t])
                row[source] -= amount
                row[target] += amount
                moved[t] = tuple(row)
                if (t == 0 or shown[t] != everything) and suppress(moved[t]) != shown[t]:
                    break
                other = tuple(moved)
                if other in seen or not (possible(other, first) and possible(other, t + 1)):
                    continue
                seen.add(other)
                queue.append(other)
                if any(other[u][i] != v for (u, i), v in pending.items()) and same_output(other):
                    pending = {(u, i): v for (u, i), v in pending.items() if other[u][i] == v}
                    if not pending:
                        return True
                if len(seen) >= limit:
                    return None
    return False
