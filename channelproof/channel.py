"""Deterministic model of an on-off-keyed mtime-jitter covert channel.

The sender and receiver agree in advance on a slot period: time is divided
into fixed-width slots, and a '1' bit is signaled by touching the shared file
once near the start of its slot while a '0' bit is signaled by leaving the
slot untouched. This mirrors the real channel: the sender toggles the file's
mtime, the receiver only ever observes that timestamp.

Encoding and decoding here are pure functions of their inputs, and the only
randomness in the model lives in `noise.py`, taking an explicit
random.Random. That makes a full send/perturb/receive run reproducible from
a single seed, which is what the test suite and later capacity measurements
depend on.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

from .noise import NoiseSource
import random


@dataclass(frozen=True)
class ChannelParams:
    """Shared timing protocol that both encoder and decoder must agree on."""

    symbol_period: float = 1.0
    touch_offset: float = 0.0

    def __post_init__(self) -> None:
        if self.symbol_period <= 0:
            raise ValueError("symbol_period must be > 0")
        if not 0 <= self.touch_offset < self.symbol_period:
            raise ValueError("touch_offset must be in [0, symbol_period)")


class Encoder:
    """Turns a bitstream into a sequence of touch timestamps (or None for '0')."""

    def __init__(self, params: ChannelParams):
        self.params = params

    def encode(self, bits: Iterable[int], start_time: float = 0.0) -> List[Optional[float]]:
        """Return one entry per bit: the touch timestamp for a '1', None for a '0'."""
        touches: List[Optional[float]] = []
        for i, bit in enumerate(bits):
            if bit not in (0, 1):
                raise ValueError(f"bit must be 0 or 1, got {bit!r}")
            if bit == 1:
                slot_start = start_time + i * self.params.symbol_period
                touches.append(slot_start + self.params.touch_offset)
            else:
                touches.append(None)
        return touches

    def apply_noise(
        self,
        touches: Iterable[Optional[float]],
        noise: NoiseSource,
        rng: random.Random,
    ) -> List[Optional[float]]:
        """Perturb each non-None touch through `noise`, using the given seeded rng."""
        return [noise.apply(t, rng) if t is not None else None for t in touches]


class Decoder:
    """Recovers a bitstream from observed touch timestamps and known slot boundaries."""

    def __init__(self, params: ChannelParams):
        self.params = params

    def decode(
        self,
        touches: Iterable[Optional[float]],
        num_bits: int,
        start_time: float = 0.0,
    ) -> List[int]:
        """Decode `num_bits` slots: a '1' if some observed timestamp falls in the
        slot, else a '0'. Touch order doesn't matter; None entries are ignored."""
        timestamps = sorted(t for t in touches if t is not None)
        bits: List[int] = []
        idx = 0
        for i in range(num_bits):
            slot_start = start_time + i * self.params.symbol_period
            slot_end = slot_start + self.params.symbol_period
            while idx < len(timestamps) and timestamps[idx] < slot_start:
                idx += 1
            if idx < len(timestamps) and timestamps[idx] < slot_end:
                bits.append(1)
                idx += 1
            else:
                bits.append(0)
        return bits


def bit_error_rate(sent: Sequence[int], received: Sequence[int]) -> float:
    """Fraction of bits that differ between `sent` and `received`."""
    if len(sent) != len(received):
        raise ValueError("sent and received must be the same length")
    if not sent:
        return 0.0
    errors = sum(1 for s, r in zip(sent, received) if s != r)
    return errors / len(sent)
