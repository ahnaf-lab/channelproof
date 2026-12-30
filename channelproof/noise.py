"""Injectable noise sources for the mtime-jitter channel model.

Every source takes an explicit random.Random instance rather than touching the
global `random` module, so a seeded simulation is fully reproducible end to end.
"""

from __future__ import annotations

import math
import random
from typing import List, Optional, Sequence


class NoiseSource:
    """Base class for something that perturbs a single touch timestamp.

    `apply` returns the perturbed timestamp, or None if the touch is lost
    entirely (e.g. a dropped sample the receiver never observes).
    """

    def apply(self, timestamp: float, rng: random.Random) -> Optional[float]:
        raise NotImplementedError


class GaussianJitter(NoiseSource):
    """Adds zero-mean Gaussian timing jitter, as from scheduler/OS noise."""

    def __init__(self, sigma: float):
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        self.sigma = sigma

    def apply(self, timestamp: float, rng: random.Random) -> Optional[float]:
        if self.sigma == 0:
            return timestamp
        return timestamp + rng.gauss(0.0, self.sigma)


class UniformJitter(NoiseSource):
    """Adds timing jitter uniformly distributed in [-spread, +spread]."""

    def __init__(self, spread: float):
        if spread < 0:
            raise ValueError("spread must be >= 0")
        self.spread = spread

    def apply(self, timestamp: float, rng: random.Random) -> Optional[float]:
        if self.spread == 0:
            return timestamp
        return timestamp + rng.uniform(-self.spread, self.spread)


class MtimeQuantizer(NoiseSource):
    """Rounds a timestamp down to a filesystem's mtime resolution.

    Many filesystems only store mtime to some granularity (whole seconds on
    older FAT volumes, nanoseconds on modern ext4/APFS); this models the
    quantization a receiver actually observes.
    """

    def __init__(self, resolution: float):
        if resolution <= 0:
            raise ValueError("resolution must be > 0")
        self.resolution = resolution

    def apply(self, timestamp: float, rng: random.Random) -> Optional[float]:
        return math.floor(timestamp / self.resolution) * self.resolution


class DropoutNoise(NoiseSource):
    """Randomly discards a touch, modeling a receiver that polls too slowly
    to ever observe it (a missed sample, not a timing error)."""

    def __init__(self, probability: float):
        if not 0 <= probability <= 1:
            raise ValueError("probability must be between 0 and 1")
        self.probability = probability

    def apply(self, timestamp: float, rng: random.Random) -> Optional[float]:
        if rng.random() < self.probability:
            return None
        return timestamp


class ChainedNoise(NoiseSource):
    """Applies a sequence of noise sources in order, short-circuiting on drop."""

    def __init__(self, sources: Sequence[NoiseSource]):
        self.sources: List[NoiseSource] = list(sources)

    def apply(self, timestamp: float, rng: random.Random) -> Optional[float]:
        current: Optional[float] = timestamp
        for source in self.sources:
            if current is None:
                return None
            current = source.apply(current, rng)
        return current
