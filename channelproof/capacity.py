"""Capacity measurement: bits/sec and bit-error-rate across a seeded noise sweep.

This builds on the deterministic channel model in `channel.py` and the noise
sources in `noise.py`, without touching real wall-clock time or a file: for
each point in a sweep of noise conditions, a fresh random bitstream is
encoded, perturbed through that noise with a seeded `random.Random`, decoded,
and scored. Bit error rate alone doesn't say how much information actually
gets through, so each point is also converted into an estimate of channel
capacity in bits/sec using the standard binary-symmetric-channel formula:
capacity = symbol_rate * (1 - H(ber)), where H is Shannon's binary entropy.
That lets a report show capacity collapsing toward zero as a noise source
gets worse, rather than just a bit error rate climbing toward 0.5.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from .channel import ChannelParams, Decoder, Encoder, bit_error_rate
from .noise import DropoutNoise, GaussianJitter, NoiseSource


def binary_entropy(p: float) -> float:
    """Shannon binary entropy H(p), in bits. H(0) == H(1) == 0.0."""
    if not 0 <= p <= 1:
        raise ValueError("p must be between 0 and 1")
    if p in (0.0, 1.0):
        return 0.0
    return -p * math.log2(p) - (1 - p) * math.log2(1 - p)


def bsc_capacity(symbol_rate: float, ber: float) -> float:
    """Capacity in bits/sec of a binary symmetric channel with the given
    symbol rate (symbols/sec) and bit error rate.

    A BER above 0.5 is treated as a channel whose output bits are simply
    relabeled (recoverable by flipping every received bit), so capacity is
    symmetric around p = 0.5 and only p = min(ber, 1 - ber) matters.
    """
    if symbol_rate < 0:
        raise ValueError("symbol_rate must be >= 0")
    p = min(ber, 1 - ber)
    return symbol_rate * (1 - binary_entropy(p))


@dataclass(frozen=True)
class CapacityPoint:
    """One measured point in a noise sweep."""

    label: str
    ber: float
    symbol_rate: float
    capacity_bps: float


def measure_point(
    label: str,
    params: ChannelParams,
    noise: NoiseSource,
    seed: int,
    num_bits: int = 256,
) -> CapacityPoint:
    """Run one seeded trial through the channel model: a random bitstream is
    encoded, perturbed through `noise`, decoded, and scored. Deterministic
    for a given `seed`, since all randomness flows through one seeded rng.
    """
    rng = random.Random(seed)
    bits = [rng.randint(0, 1) for _ in range(num_bits)]
    encoder = Encoder(params)
    decoder = Decoder(params)

    touches = encoder.encode(bits)
    noisy_touches = encoder.apply_noise(touches, noise, rng)
    received = decoder.decode(noisy_touches, num_bits=num_bits)

    ber = bit_error_rate(bits, received)
    symbol_rate = 1.0 / params.symbol_period
    capacity = bsc_capacity(symbol_rate, ber)
    return CapacityPoint(label=label, ber=ber, symbol_rate=symbol_rate, capacity_bps=capacity)


def sweep(
    params: ChannelParams,
    noise_points: Sequence[Tuple[str, NoiseSource]],
    seed: int = 0,
    num_bits: int = 256,
    trials: int = 1,
) -> List[CapacityPoint]:
    """Measure capacity at each (label, noise) point, averaging the bit error
    rate over `trials` seeded runs per point (seeds `seed`, `seed + 1`, ...).
    """
    if trials < 1:
        raise ValueError("trials must be >= 1")
    symbol_rate = 1.0 / params.symbol_period
    results: List[CapacityPoint] = []
    for label, noise in noise_points:
        bers = [
            measure_point(label, params, noise, seed=seed + trial, num_bits=num_bits).ber
            for trial in range(trials)
        ]
        avg_ber = sum(bers) / len(bers)
        results.append(
            CapacityPoint(
                label=label,
                ber=avg_ber,
                symbol_rate=symbol_rate,
                capacity_bps=bsc_capacity(symbol_rate, avg_ber),
            )
        )
    return results


def default_noise_sweep(params: ChannelParams) -> List[Tuple[str, NoiseSource]]:
    """A reasonable default sweep: increasing Gaussian timing jitter (scaled
    to the slot width) alongside increasing sample dropout rates.
    """
    half_slot = params.symbol_period / 2
    sigma_fractions = (0.0, 0.1, 0.3, 0.6, 1.0)
    points: List[Tuple[str, NoiseSource]] = [
        (f"gaussian_sigma={frac * half_slot:.4f}s", GaussianJitter(sigma=frac * half_slot))
        for frac in sigma_fractions
    ]

    dropout_probs = (0.0, 0.1, 0.25, 0.5)
    points += [
        (f"dropout_p={prob:.2f}", DropoutNoise(probability=prob)) for prob in dropout_probs
    ]

    return points


def format_report(points: Sequence[CapacityPoint]) -> str:
    """Render a sweep's results as an aligned plain-text table."""
    header = f"{'condition':<24}{'BER':>10}{'bits/sec (raw)':>18}{'capacity (bits/sec)':>22}"
    lines = [header, "-" * len(header)]
    for point in points:
        lines.append(
            f"{point.label:<24}{point.ber:>10.4f}{point.symbol_rate:>18.4f}{point.capacity_bps:>22.4f}"
        )
    return "\n".join(lines)
