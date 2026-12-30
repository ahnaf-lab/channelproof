"""Real sender/receiver processes talking only through a shared file's mtime.

`channel.py` models the protocol as pure functions over abstract
timestamps. This module is the real thing: a sender that sleeps to actual
wall-clock moments and asks the OS to update a file's mtime, and a receiver
that polls the same file with `os.stat` and never touches the sender's
memory, a pipe, or a socket. The only information that crosses between them
is what the filesystem reports back for that one path.

Both sides must already agree on `ChannelParams` and on an absolute
`start_time` (a `time.time()`-style epoch timestamp) before the run starts,
the same way two sandboxed processes might agree out-of-band on a protocol
without that agreement itself being part of the channel under test.
"""

from __future__ import annotations

import multiprocessing
import os
import time
from typing import List, Sequence

from .channel import ChannelParams, Decoder, Encoder


def touch(path: str) -> None:
    """Update `path`'s atime/mtime to the current time, like the `touch` command."""
    os.utime(path, None)


def read_mtime(path: str) -> float:
    """Return `path`'s current mtime, exactly as the receiver would observe it."""
    return os.stat(path).st_mtime


def send(path: str, bits: Sequence[int], params: ChannelParams, start_time: float) -> None:
    """Sender side: sleep to each slot's touch moment and touch `path` for '1' bits.

    `bits` and `start_time` are known only to the caller; nothing is written
    anywhere except the mtime of `path`, and only at the moments the protocol
    dictates.
    """
    encoder = Encoder(params)
    for touch_time in encoder.encode(bits, start_time=start_time):
        if touch_time is None:
            continue
        delay = touch_time - time.time()
        if delay > 0:
            time.sleep(delay)
        touch(path)


def receive(
    path: str,
    num_bits: int,
    params: ChannelParams,
    start_time: float,
    poll_interval: float = 0.005,
    grace: float = 0.05,
) -> List[int]:
    """Receiver side: poll `path`'s mtime until all slots have elapsed and decode.

    Every mtime change observed via `os.stat` is recorded as a touch
    timestamp; the receiver has no other way to learn what the sender did.
    """
    decoder = Decoder(params)
    deadline = start_time + num_bits * params.symbol_period + grace
    observed: List[float] = []
    last_mtime = read_mtime(path)
    while time.time() < deadline:
        mtime = read_mtime(path)
        if mtime != last_mtime:
            observed.append(mtime)
            last_mtime = mtime
        time.sleep(poll_interval)
    return decoder.decode(observed, num_bits=num_bits, start_time=start_time)


def _sender_worker(path: str, bits: Sequence[int], params: ChannelParams, start_time: float) -> None:
    send(path, bits, params, start_time)


def _receiver_worker(
    path: str,
    num_bits: int,
    params: ChannelParams,
    start_time: float,
    poll_interval: float,
    grace: float,
    result_queue: "multiprocessing.Queue[List[int]]",
) -> None:
    result_queue.put(receive(path, num_bits, params, start_time, poll_interval, grace))


def run_channel(
    bits: Sequence[int],
    params: ChannelParams,
    path: str,
    poll_interval: float = 0.005,
    grace: float = 0.05,
    startup_delay: float = 0.3,
) -> List[int]:
    """Run a sender and a receiver as two separate OS processes over `path`.

    The two processes share no memory and are only ever handed `path`,
    `params`, and a jointly agreed `start_time`; everything that actually
    crosses between them happens through the filesystem's mtime for that
    one file. Returns the receiver's decoded bits.
    """
    start_time = time.time() + startup_delay
    result_queue: "multiprocessing.Queue[List[int]]" = multiprocessing.Queue()
    sender = multiprocessing.Process(
        target=_sender_worker, args=(path, list(bits), params, start_time)
    )
    receiver = multiprocessing.Process(
        target=_receiver_worker,
        args=(path, len(bits), params, start_time, poll_interval, grace, result_queue),
    )
    receiver.start()
    sender.start()
    try:
        received = result_queue.get()
    finally:
        sender.join()
        receiver.join()
    return received
