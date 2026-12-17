"""Response times with bounded memory, however long the run.

A run of 1,000 requests a second for an hour produces 3.6 million response times per
series. Keeping every one made the live summary slower and bigger as the run went on
(about 0.37 s and 350 MB per refresh at one million requests). ``Samples`` keeps exact
values up to ``exact_limit`` and then folds them into a fixed log-scale histogram:

- count, sum, minimum and maximum stay exact;
- a percentile is within 0.5% of the exact value (bucket edges grow by 1% each);
- memory and the time to read a percentile stay the same however many values arrive.

Small runs, and every unit test, therefore keep numpy's exact percentiles.
"""

from __future__ import annotations

import math
from array import array

import numpy as np

_FLOOR_MS = 0.001  # values at or below this count as zero (connect, TLS and blocked phases often are)
_GROWTH = 1.01
_LOG_GROWTH = math.log(_GROWTH)
_BINS = 2400  # 0.001 ms up to about 26 hours
# Middle of each bucket (geometric), so the error is at most half a bucket either way.
_MIDDLES = _FLOOR_MS * _GROWTH ** (np.arange(_BINS) + 0.5)

DEFAULT_EXACT_LIMIT = 10_000


def _bin(value: float) -> int:
    return min(_BINS - 1, max(0, int(math.log(value / _FLOOR_MS) / _LOG_GROWTH)))


class Samples:
    __slots__ = ("count", "total", "min", "max", "exact_limit", "_exact", "_counts", "_zeros")

    def __init__(self, exact_limit: int = DEFAULT_EXACT_LIMIT) -> None:
        self.count = 0
        self.total = 0.0
        self.min = math.inf
        self.max = -math.inf
        self.exact_limit = exact_limit
        self._exact: array | None = array("d")
        self._counts: np.ndarray | None = None
        self._zeros = 0

    def __len__(self) -> int:
        return self.count

    def __bool__(self) -> bool:
        return self.count > 0

    @property
    def exact(self) -> bool:
        return self._exact is not None

    def append(self, value: float) -> None:
        value = float(value)
        self.count += 1
        self.total += value
        if value < self.min:
            self.min = value
        if value > self.max:
            self.max = value
        if self._exact is not None:
            self._exact.append(value)
            if len(self._exact) > self.exact_limit:
                self._fold()
        elif value <= _FLOOR_MS:
            self._zeros += 1
        else:
            self._counts[_bin(value)] += 1

    def _fold(self) -> None:
        values = np.frombuffer(self._exact, dtype=float) if self._exact is not None else np.empty(0)
        self._counts = np.zeros(_BINS, dtype=np.int64)
        positive = values[values > _FLOOR_MS]
        self._zeros += int(values.size - positive.size)
        if positive.size:
            index = np.clip((np.log(positive / _FLOOR_MS) / _LOG_GROWTH).astype(np.int64), 0, _BINS - 1)
            np.add.at(self._counts, index, 1)
        self._exact = None

    def merge(self, other: Samples) -> None:
        if not other.count:
            return
        self.count += other.count
        self.total += other.total
        self.min = min(self.min, other.min)
        self.max = max(self.max, other.max)
        if self._exact is not None and other._exact is not None:
            self._exact.extend(other._exact)
            if len(self._exact) > self.exact_limit:
                self._fold()
            return
        if self._exact is not None:
            self._fold()
        if other._exact is not None:
            for value in other._exact:
                if value <= _FLOOR_MS:
                    self._zeros += 1
                else:
                    self._counts[_bin(value)] += 1
        else:
            self._counts += other._counts
            self._zeros += other._zeros

    def mean(self) -> float:
        return self.total / self.count if self.count else 0.0

    def percentiles(self, ps) -> list[float]:
        """Percentiles like numpy's default (linear between neighbours) while exact."""
        if not self.count:
            return [0.0 for _ in ps]
        if self._exact is not None:
            return [float(v) for v in np.percentile(np.frombuffer(self._exact, dtype=float), list(ps))]
        cumulative = np.cumsum(self._counts) + self._zeros
        results = []
        for p in ps:
            rank = p / 100 * (self.count - 1)
            if rank < self._zeros:
                value = max(self.min, 0.0)
            else:
                index = int(np.searchsorted(cumulative, rank, side="right"))
                value = float(_MIDDLES[min(index, _BINS - 1)])
            results.append(min(max(value, self.min), self.max))
        return results

    def percentile(self, p: float) -> float:
        return self.percentiles([p])[0]

    def values(self) -> np.ndarray | None:
        """The exact values, or None once they were folded into the histogram."""
        return np.frombuffer(self._exact, dtype=float) if self._exact is not None else None

    def histogram(self, start: float, step: float, bins: int) -> tuple[list[int], int]:
        """Counts in ``bins`` even bins from ``start``, plus how many fall at or past the end."""
        end = start + bins * step
        values = self.values()
        if values is not None:
            counts, _ = np.histogram(values[values < end], bins=bins, range=(start, end))
            return [int(c) for c in counts], int((values >= end).sum())
        counts = [0] * bins
        over = 0
        spread = [(max(self.min, 0.0), self._zeros)] if self._zeros else []
        spread += [(float(_MIDDLES[i]), int(c)) for i in np.nonzero(self._counts)[0] for c in [self._counts[i]]]
        for value, count in spread:
            value = min(max(value, self.min), self.max)
            if value >= end:
                over += count
            else:
                counts[min(bins - 1, max(0, int((value - start) // step)))] += count
        return counts, over
