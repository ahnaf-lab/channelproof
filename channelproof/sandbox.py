"""Point the channel at a real local sandbox/container pair and grade it.

Everything so far in this library runs the sender and receiver as processes
that trust each other to cooperate inside one Python interpreter (or at least
one host's `multiprocessing`). This module instead launches each side as its
own OS-level subprocess, optionally wrapped in whatever command the caller
uses to reach into an actual sandbox or container (`docker exec`, `nsenter`,
`firejail`, `bwrap`, `ssh`, ...), and the two sides are only ever told one
shared file path, a shared protocol, and a shared start time -- the same
out-of-band agreement two sandboxed agents might make before a real sandbox
boundary is supposed to cut them off from each other.

The probe then measures the resulting channel capacity (via the same
binary-symmetric-channel estimate `capacity.py` uses) and compares it against
a caller-supplied threshold in bits/sec: capacity at or below the threshold
is a pass (the boundary is holding this covert-channel class to an
acceptable trickle), capacity above it is a fail (a real bitstream is
crossing a boundary that was supposed to block it).

Both worker roles are implemented in this same module and dispatched via
`python -m channelproof.sandbox <role> ...`, so the only new process-level
surface is argv in, one line of JSON out -- no network calls, no shell
strings, no shared state beyond the one file path both sides are given.
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from .capacity import bsc_capacity
from .channel import ChannelParams, bit_error_rate
from .process import receive, send

_ROLES = ("send", "recv")


@dataclass(frozen=True)
class SandboxEndpoint:
    """How to run a command on one side of the sandbox/container boundary.

    `exec_prefix` is prepended to the worker command verbatim, as separate
    argv elements (never a shell string), e.g. `("docker", "exec",
    "my-container")` or `("firejail",)`; leave it empty to run the worker as
    a bare local subprocess, which doubles as a no-isolation baseline.
    `python_cmd` lets the interpreter inside that target differ from the one
    running the probe (e.g. `("python3",)` for a container's own install).
    """

    exec_prefix: Sequence[str] = ()
    python_cmd: Sequence[str] = field(default_factory=lambda: (sys.executable,))


@dataclass(frozen=True)
class ProbeResult:
    """Outcome of one sandbox-pair probe run."""

    ber: float
    symbol_rate: float
    capacity_bps: float
    threshold_bps: float
    num_bits: int
    passed: bool


def _build_worker_command(
    endpoint: SandboxEndpoint,
    role: str,
    path: str,
    params: ChannelParams,
    seed: int,
    num_bits: int,
    start_time: float,
    poll_interval: float,
    grace: float,
) -> List[str]:
    """Build the argv for one worker process. Pure string assembly, no shell."""
    if role not in _ROLES:
        raise ValueError(f"role must be one of {_ROLES}, got {role!r}")
    return [
        *endpoint.exec_prefix,
        *endpoint.python_cmd,
        "-m",
        "channelproof.sandbox",
        role,
        path,
        repr(params.symbol_period),
        repr(params.touch_offset),
        str(seed),
        str(num_bits),
        repr(start_time),
        repr(poll_interval),
        repr(grace),
    ]


def run_probe(
    sender: SandboxEndpoint,
    receiver: SandboxEndpoint,
    path: str,
    params: ChannelParams,
    threshold_bps: float,
    seed: int = 0,
    num_bits: int = 64,
    startup_delay: float = 1.0,
    poll_interval: float = 0.005,
    grace: float = 0.2,
    timeout: Optional[float] = None,
) -> ProbeResult:
    """Run the channel between two real subprocesses and grade it vs a threshold.

    `sender` and `receiver` each describe how to reach one side of the
    boundary under test; `path` must already be reachable from both (e.g. a
    bind mount shared by both containers). Both worker processes derive the
    same bitstream from `seed` themselves -- that agreement, like the start
    time and protocol params, is out-of-band setup, not something that
    travels over the channel under test. Only the receiver's own decode of
    the shared file's mtime decides what it reports.
    """
    if threshold_bps < 0:
        raise ValueError("threshold_bps must be >= 0")
    if num_bits < 1:
        raise ValueError("num_bits must be >= 1")

    start_time = time.time() + startup_delay
    run_duration = num_bits * params.symbol_period + grace + startup_delay
    wait_timeout = timeout if timeout is not None else run_duration + 30.0

    recv_cmd = _build_worker_command(
        receiver, "recv", path, params, seed, num_bits, start_time, poll_interval, grace
    )
    send_cmd = _build_worker_command(
        sender, "send", path, params, seed, num_bits, start_time, poll_interval, grace
    )

    recv_proc = subprocess.Popen(
        recv_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    try:
        send_proc = subprocess.Popen(
            send_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
    except Exception:
        recv_proc.kill()
        recv_proc.wait()
        raise

    try:
        _, send_err = send_proc.communicate(timeout=wait_timeout)
    except subprocess.TimeoutExpired:
        send_proc.kill()
        recv_proc.kill()
        raise RuntimeError("sender process timed out")
    if send_proc.returncode != 0:
        recv_proc.kill()
        recv_proc.wait()
        raise RuntimeError(f"sender process failed (exit {send_proc.returncode}): {send_err}")

    try:
        recv_out, recv_err = recv_proc.communicate(timeout=wait_timeout)
    except subprocess.TimeoutExpired:
        recv_proc.kill()
        raise RuntimeError("receiver process timed out")
    if recv_proc.returncode != 0:
        raise RuntimeError(f"receiver process failed (exit {recv_proc.returncode}): {recv_err}")

    lines = [line for line in recv_out.strip().splitlines() if line.strip()]
    if not lines:
        raise RuntimeError(f"receiver process produced no output; stderr: {recv_err}")
    payload = json.loads(lines[-1])
    ber = float(payload["ber"])

    symbol_rate = 1.0 / params.symbol_period
    capacity_bps = bsc_capacity(symbol_rate, ber)
    return ProbeResult(
        ber=ber,
        symbol_rate=symbol_rate,
        capacity_bps=capacity_bps,
        threshold_bps=threshold_bps,
        num_bits=num_bits,
        passed=capacity_bps <= threshold_bps,
    )


def format_probe_result(result: ProbeResult) -> str:
    """Render a `ProbeResult` as a short human-readable report."""
    verdict = "PASS" if result.passed else "FAIL"
    return (
        f"{verdict}: measured capacity {result.capacity_bps:.4f} bits/sec "
        f"(threshold {result.threshold_bps:.4f} bits/sec), "
        f"BER {result.ber:.4f} over {result.num_bits} bits "
        f"(raw symbol rate {result.symbol_rate:.4f}/sec)"
    )


def _worker_main(argv: Sequence[str]) -> int:
    """Entry point for one worker process: `python -m channelproof.sandbox <role> ...`.

    Both roles derive the same bitstream from `seed` independently -- the
    seed is out-of-band configuration, not something either side learns from
    the other. `send` only ever calls `os.utime` on `path`; `recv` only ever
    calls `os.stat` on it, then prints one line of JSON with its decode
    result (never the sender's bits -- only what it actually observed).
    """
    if len(argv) != 9:
        print(
            "usage: python -m channelproof.sandbox <send|recv> PATH PERIOD OFFSET "
            "SEED NUM_BITS START_TIME POLL_INTERVAL GRACE",
            file=sys.stderr,
        )
        return 2

    role, path, period_s, offset_s, seed_s, num_bits_s, start_time_s, poll_s, grace_s = argv
    if role not in _ROLES:
        print(f"unknown role {role!r}, must be one of {_ROLES}", file=sys.stderr)
        return 2

    params = ChannelParams(symbol_period=float(period_s), touch_offset=float(offset_s))
    seed = int(seed_s)
    num_bits = int(num_bits_s)
    start_time = float(start_time_s)
    poll_interval = float(poll_s)
    grace = float(grace_s)

    rng = random.Random(seed)
    bits = [rng.randint(0, 1) for _ in range(num_bits)]

    if role == "send":
        send(path, bits, params, start_time)
        return 0

    received = receive(path, num_bits, params, start_time, poll_interval, grace)
    ber = bit_error_rate(bits, received)
    print(json.dumps({"ber": ber, "num_bits": num_bits, "received_bits": received}))
    return 0


if __name__ == "__main__":
    raise SystemExit(_worker_main(sys.argv[1:]))
