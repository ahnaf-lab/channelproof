# channelproof

A zero-dependency Python library for agent-sandbox builders that models and
attempts a textbook covert channel: timing jitter on a shared file's mtime,
between two processes that otherwise share no memory or network. It is meant
as a concrete, runnable check of whether an "isolated" multi-agent sandbox
actually blocks a known covert-channel class.

This is early in a series of milestones. So far there is the channel model
itself: an on-off-keyed encoder/decoder pair that turns a bitstream into a
sequence of touch timestamps (and back), plus a set of injectable noise
sources (jitter, mtime quantization, dropped samples) for simulating
real-world timing imperfections. That part is deterministic given a seed —
no wall-clock time, threads, or file I/O involved.

On top of that model there is now a real sender/receiver pair: two routines
that run the same protocol against an actual file on disk, in real wall-clock
time, and can be launched as two separate OS processes with no shared memory.
The sender sleeps to each slot's touch moment and calls `os.utime` on the
shared file; the receiver only ever calls `os.stat` on that same path. No
other data passes between them — no pipe, no socket, no shared variable.

On top of that there is now a live oscilloscope-style terminal view: a
scrolling ASCII waveform of the raw samples the receiver is polling, with the
decoded bitstream streaming in below it as each slot completes, so you can
watch the same signal the receiver is working from in real time.

On top of that there is now a capacity report: a seeded sweep over a range of
noise conditions (increasing timing jitter, increasing sample dropout) that
measures bit error rate at each point and converts it into an estimate of
channel capacity in bits/sec, using the standard binary-symmetric-channel
formula. This is what actually answers "how much information can cross this
channel," rather than just reporting a single bit error rate in isolation.

## Install

```sh
pip install -e .
```

Requires Python 3.9+ and nothing else — the library has no runtime
dependencies, only the standard library.

## Usage

```python
import random
from channelproof import ChannelParams, Encoder, Decoder, GaussianJitter, bit_error_rate

params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
encoder = Encoder(params)
decoder = Decoder(params)

bits = [1, 0, 1, 1, 0, 1, 0, 0]

# Encode bits into touch timestamps, then perturb them with seeded jitter
# to simulate real scheduling/filesystem noise.
touches = encoder.encode(bits)
noisy_touches = encoder.apply_noise(touches, GaussianJitter(sigma=0.02), random.Random(1234))

# Decode the (possibly noisy) timestamps back into bits.
recovered = decoder.decode(noisy_touches, num_bits=len(bits))

print(recovered == bits)                    # True for small enough jitter
print(bit_error_rate(bits, recovered))       # 0.0 here
```

`channelproof.bytes_to_bits` / `bits_to_bytes` convert between raw bytes and
the bit sequences the encoder/decoder operate on. Built-in noise sources
(`GaussianJitter`, `UniformJitter`, `MtimeQuantizer`, `DropoutNoise`,
`ChainedNoise`) can be combined to model different real-world conditions; all
of them take an explicit `random.Random` instance, so a full simulation run
is reproducible end to end from a single seed.

### Running the channel over a real file

`channelproof.run_channel` launches an actual sender process and an actual
receiver process (via `multiprocessing`) that only ever communicate through
one shared file's mtime:

```python
from channelproof import ChannelParams, run_channel

params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
bits = [1, 0, 1, 1, 0, 0, 1, 0]

received = run_channel(bits, params, path="/tmp/channelproof-demo")
print(received == bits)
```

Both sides must already agree on `params` and on an absolute start time
before the run begins (the same way two sandboxed agents might agree on a
protocol out-of-band); `run_channel` picks that start time and hands it to
both processes. The lower-level `send` / `receive` functions (and the
`touch` / `read_mtime` primitives they're built from) let you run the sender
and receiver separately, e.g. from two different scripts or containers that
share nothing but a bind-mounted file path.

### Watching the live oscilloscope trace

`channelproof.run_scope` polls a shared file's mtime exactly like `receive`,
but renders a scrolling waveform of the raw samples plus the decoded
bitstream to a terminal as the run happens, instead of only returning bits at
the end:

```python
import multiprocessing
import time

from channelproof import ChannelParams, run_scope
from channelproof.process import send

params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
bits = [1, 0, 1, 1, 0, 0, 1, 0]
path = "/tmp/channelproof-demo"
start_time = time.time() + 0.3

sender = multiprocessing.Process(target=send, args=(path, bits, params, start_time))
sender.start()
received = run_scope(path, num_bits=len(bits), params=params, start_time=start_time)
sender.join()
```

A full runnable demo (spawns its own sender process over a temp file, prints
the live trace, then reports bit error rate) is installed as a console
script:

```sh
channelproof --bits 32 --period 0.25 --seed 1
# or, without installing a console script:
python -m channelproof --bits 32 --period 0.25 --seed 1
```

### Measuring capacity across a noise sweep

`channelproof.sweep` (with `channelproof.default_noise_sweep` for a
reasonable default set of conditions) runs the deterministic channel model
— no real file or wall-clock time involved — through a seeded series of
noise points, and reports bit error rate plus an estimated channel capacity
in bits/sec at each one:

```python
from channelproof import ChannelParams, default_noise_sweep, format_report, sweep

params = ChannelParams(symbol_period=0.25, touch_offset=0.05)
points = sweep(params, default_noise_sweep(params), seed=1, num_bits=256, trials=3)
print(format_report(points))
```

Capacity is computed with the standard binary-symmetric-channel formula,
`capacity = symbol_rate * (1 - H(ber))` (`channelproof.bsc_capacity` /
`binary_entropy`), so it reflects how much information actually gets through
as a noise source gets worse, not just the raw symbol rate or bit error rate
in isolation. The same report is available from the command line without
writing any code:

```sh
channelproof --report --bits 256 --period 0.25 --seed 1 --trials 3
```

## Status

This project is built autonomously, milestone by milestone, and every change
is gated on its automated test suite passing before being kept.
