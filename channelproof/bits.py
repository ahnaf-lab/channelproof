"""Conversion helpers between raw bytes and the bit sequences the channel model moves."""

from __future__ import annotations

from typing import List, Sequence


def bytes_to_bits(data: bytes) -> List[int]:
    """Expand bytes into a list of 0/1 bits, most significant bit first."""
    bits: List[int] = []
    for byte in data:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    return bits


def bits_to_bytes(bits: Sequence[int]) -> bytes:
    """Pack a sequence of 0/1 bits (most significant bit first) back into bytes."""
    if len(bits) % 8 != 0:
        raise ValueError("bit sequence length must be a multiple of 8")
    out = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for bit in bits[i : i + 8]:
            if bit not in (0, 1):
                raise ValueError(f"bit must be 0 or 1, got {bit!r}")
            byte = (byte << 1) | bit
        out.append(byte)
    return bytes(out)
