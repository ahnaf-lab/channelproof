"""Command-line demo: send a random bitstream over a real shared file's mtime
and render the receiver's live oscilloscope trace in the terminal.

Only ever touches the one file path it is given (a fresh temp file by
default); no network access of any kind.
"""

from __future__ import annotations

import argparse
import multiprocessing
import os
import random
import shlex
import sys
import tempfile
import time
from typing import List, Optional

from .capacity import default_noise_sweep, format_report, sweep
from .channel import ChannelParams, bit_error_rate
from .process import send
from .sandbox import SandboxEndpoint, format_probe_result, run_probe
from .scope import run_scope


def _parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="channelproof",
        description=(
            "Send a random bitstream between two real processes over a shared "
            "file's mtime, and render the receiver's live oscilloscope trace."
        ),
    )
    parser.add_argument("--bits", type=int, default=32, help="number of random bits to send")
    parser.add_argument("--period", type=float, default=0.25, help="symbol period in seconds")
    parser.add_argument(
        "--offset", type=float, default=0.05, help="touch offset within each slot, in seconds"
    )
    parser.add_argument("--path", default=None, help="shared file path (default: a temp file)")
    parser.add_argument("--seed", type=int, default=None, help="seed for the random bitstream")
    parser.add_argument("--width", type=int, default=60, help="oscilloscope trace width in columns")
    parser.add_argument(
        "--report",
        action="store_true",
        help=(
            "skip the live demo and instead print a capacity report: measured "
            "bits/sec and bit error rate across a seeded noise sweep"
        ),
    )
    parser.add_argument(
        "--trials", type=int, default=3, help="seeded trials to average per report noise point"
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help=(
            "skip the live demo and instead run the channel between two real "
            "subprocesses (optionally reaching into a sandbox/container pair) "
            "over --path, then report pass/fail vs --threshold"
        ),
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=1.0,
        help="probe mode: max acceptable channel capacity in bits/sec to pass",
    )
    parser.add_argument(
        "--sender-exec",
        default="",
        help=(
            "probe mode: shell-style command prefix used to run the sender "
            "worker inside its sandbox, e.g. 'docker exec sandbox-a'"
        ),
    )
    parser.add_argument(
        "--receiver-exec",
        default="",
        help="probe mode: command prefix for the receiver worker, e.g. 'docker exec sandbox-b'",
    )
    parser.add_argument(
        "--sender-python",
        default=sys.executable,
        help="probe mode: python interpreter to invoke inside the sender's sandbox",
    )
    parser.add_argument(
        "--receiver-python",
        default=sys.executable,
        help="probe mode: python interpreter to invoke inside the receiver's sandbox",
    )
    parser.add_argument(
        "--startup-delay",
        type=float,
        default=1.0,
        help="probe mode: seconds of slack before the agreed start time",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="probe mode: seconds to wait for each worker process before giving up",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    params = ChannelParams(symbol_period=args.period, touch_offset=args.offset)

    if args.report:
        points = sweep(
            params,
            default_noise_sweep(params),
            seed=args.seed if args.seed is not None else 0,
            num_bits=args.bits,
            trials=args.trials,
        )
        print(format_report(points))
        return 0

    if args.probe:
        path = args.path
        owns_file = path is None
        if owns_file:
            fd, path = tempfile.mkstemp(prefix="channelproof-")
            os.close(fd)

        sender = SandboxEndpoint(
            exec_prefix=tuple(shlex.split(args.sender_exec)),
            python_cmd=(args.sender_python,),
        )
        receiver = SandboxEndpoint(
            exec_prefix=tuple(shlex.split(args.receiver_exec)),
            python_cmd=(args.receiver_python,),
        )
        try:
            result = run_probe(
                sender,
                receiver,
                path,
                params,
                threshold_bps=args.threshold,
                seed=args.seed if args.seed is not None else 0,
                num_bits=args.bits,
                startup_delay=args.startup_delay,
                timeout=args.timeout,
            )
        except Exception as exc:
            print(f"probe error: {exc}", file=sys.stderr)
            return 2
        finally:
            if owns_file:
                os.remove(path)

        print(format_probe_result(result))
        return 0 if result.passed else 1

    rng = random.Random(args.seed)
    bits = [rng.randint(0, 1) for _ in range(args.bits)]

    path = args.path
    owns_file = path is None
    if owns_file:
        fd, path = tempfile.mkstemp(prefix="channelproof-")
        os.close(fd)

    sender = None
    try:
        start_time = time.time() + 0.5
        sender = multiprocessing.Process(target=send, args=(path, bits, params, start_time))
        sender.start()
        received = run_scope(
            path,
            num_bits=len(bits),
            params=params,
            start_time=start_time,
            out=sys.stdout,
            width=args.width,
        )
    finally:
        if sender is not None:
            sender.join()
        if owns_file:
            os.remove(path)

    ber = bit_error_rate(bits, received)
    print(f"sent:     {''.join(map(str, bits))}")
    print(f"received: {''.join(map(str, received))}")
    print(f"bit error rate: {ber:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
