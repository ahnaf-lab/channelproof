"""Oscilloscope-style terminal rendering of the sampled timing signal.

The receiver in `process.py` only ever reports a final bitstream. This module
sits on top of the same polling loop but keeps every raw sample and every
slot's decoded bit as it firms up, so a human watching a terminal can see the
same trace the receiver is actually working from: a scrolling high/low
waveform of observed mtime changes, with the decoded bits streaming in below
it in real time.

Rendering is split from polling on purpose. `TraceBuffer` is a pure,
synchronous accumulator with no I/O, so it can be unit tested directly. The
live loop in `run_scope` injects its clock, sleep, and output stream, so it
can be driven by a fake clock in tests instead of real wall-clock time and a
real terminal.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Callable, IO, List, Optional

from .channel import ChannelParams, Decoder
from .process import read_mtime

HIGH_CHAR = "#"
LOW_CHAR = "."


@dataclass(frozen=True)
class ScopeFrame:
    """One rendered frame: the scrolling waveform plus the decoded-bits row."""

    wave: str
    bits: str


class TraceBuffer:
    """Accumulates raw high/low samples and completed-slot bits, and renders
    the trailing window of both as a scrolling ASCII oscilloscope frame."""

    def __init__(self, width: int = 60):
        if width < 1:
            raise ValueError("width must be >= 1")
        self.width = width
        self._levels: List[bool] = []
        self._bits: List[int] = []

    def push_sample(self, high: bool) -> None:
        """Record one raw sample: whether a touch was observed at this tick."""
        self._levels.append(bool(high))

    def push_bit(self, bit: int) -> None:
        """Record one freshly decoded bit for a slot that just completed."""
        if bit not in (0, 1):
            raise ValueError(f"bit must be 0 or 1, got {bit!r}")
        self._bits.append(bit)

    def render(self) -> ScopeFrame:
        """Return a `ScopeFrame` for the trailing `width` samples/bits."""
        window = self._levels[-self.width :]
        wave = "".join(HIGH_CHAR if lv else LOW_CHAR for lv in window)
        wave = wave.rjust(self.width, LOW_CHAR)
        bits_str = "".join(str(b) for b in self._bits[-self.width :])
        return ScopeFrame(wave=wave, bits="bits: " + bits_str)


def _default_frame_writer(out: IO[str]) -> Callable[[ScopeFrame, bool], None]:
    def write(frame: ScopeFrame, first: bool) -> None:
        if not first:
            out.write("\x1b[2A")
        out.write("\x1b[2K" + frame.wave + "\n")
        out.write("\x1b[2K" + frame.bits + "\n")
        out.flush()

    return write


def run_scope(
    path: str,
    num_bits: int,
    params: ChannelParams,
    start_time: float,
    out: IO[str] = sys.stdout,
    poll_interval: float = 0.02,
    grace: float = 0.05,
    width: int = 60,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> List[int]:
    """Poll `path`'s mtime exactly like `process.receive`, but render a live
    oscilloscope trace of the raw samples and the decoded bitstream to `out`
    as they arrive. Returns the final decoded bitstream, same contract as
    `process.receive`.
    """
    decoder = Decoder(params)
    buffer = TraceBuffer(width=width)
    write_frame = _default_frame_writer(out)

    deadline = start_time + num_bits * params.symbol_period + grace
    observed: List[float] = []
    last_mtime = read_mtime(path)
    slot_index = 0
    first_frame = True

    while clock() < deadline:
        now = clock()
        mtime = read_mtime(path)
        touched = mtime != last_mtime
        if touched:
            observed.append(mtime)
            last_mtime = mtime
        buffer.push_sample(touched)

        while slot_index < num_bits and now >= start_time + (slot_index + 1) * params.symbol_period:
            slot_bits = decoder.decode(observed, num_bits=slot_index + 1, start_time=start_time)
            buffer.push_bit(slot_bits[slot_index])
            slot_index += 1

        write_frame(buffer.render(), first_frame)
        first_frame = False
        sleep(poll_interval)

    return decoder.decode(observed, num_bits=num_bits, start_time=start_time)
