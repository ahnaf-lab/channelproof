"""channelproof: model and measure a timing covert channel over a shared file's mtime."""

from .bits import bits_to_bytes, bytes_to_bits
from .capacity import (
    CapacityPoint,
    binary_entropy,
    bsc_capacity,
    default_noise_sweep,
    format_report,
    measure_point,
    sweep,
)
from .channel import ChannelParams, Decoder, Encoder, bit_error_rate
from .noise import (
    ChainedNoise,
    DropoutNoise,
    GaussianJitter,
    MtimeQuantizer,
    NoiseSource,
    UniformJitter,
)
from .process import read_mtime, receive, run_channel, send, touch
from .sandbox import ProbeResult, SandboxEndpoint, format_probe_result, run_probe
from .scope import ScopeFrame, TraceBuffer, run_scope

__version__ = "0.1.0"

__all__ = [
    "bits_to_bytes",
    "bytes_to_bits",
    "CapacityPoint",
    "binary_entropy",
    "bsc_capacity",
    "default_noise_sweep",
    "format_report",
    "measure_point",
    "sweep",
    "ChannelParams",
    "Decoder",
    "Encoder",
    "bit_error_rate",
    "ChainedNoise",
    "DropoutNoise",
    "GaussianJitter",
    "MtimeQuantizer",
    "NoiseSource",
    "UniformJitter",
    "read_mtime",
    "receive",
    "run_channel",
    "send",
    "touch",
    "ProbeResult",
    "SandboxEndpoint",
    "format_probe_result",
    "run_probe",
    "ScopeFrame",
    "TraceBuffer",
    "run_scope",
]
