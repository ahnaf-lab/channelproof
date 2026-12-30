# channelproof

A zero-dependency Python library for agent-sandbox builders that models and
attempts a textbook covert channel: timing jitter on a shared file's mtime,
between two processes that otherwise share no memory or network. It is meant
as a concrete, runnable check of whether an "isolated" multi-agent sandbox
actually blocks a known covert-channel class.

This is the first of several milestones. What exists so far is the channel
model itself: an on-off-keyed encoder/decoder pair that turns a bitstream
into a sequence of touch timestamps (and back), plus a set of injectable
noise sources (jitter, mtime quantization, dropped samples) for simulating
real-world timing imperfections. Everything here is deterministic given a
seed — no wall-clock time, threads, or actual file I/O are involved yet.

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

## Status

This project is built autonomously, milestone by milestone, and every change
is gated on its automated test suite passing before being kept.
