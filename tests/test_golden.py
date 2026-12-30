"""Golden tests: a fixed seed and noise profile must always reproduce the exact
same decoded message and the exact same capacity numbers.

Unlike the property-style tests elsewhere (monotonic degradation, reproducible
runs, value ranges), these pin down literal expected outputs computed once and
hardcoded here. If a future change to the encoder, decoder, noise model, or
capacity formula shifts any of these numbers even slightly, that's a real
behavior change the suite should catch.
"""

import random
import unittest

from channelproof import (
    ChainedNoise,
    ChannelParams,
    Decoder,
    DropoutNoise,
    Encoder,
    GaussianJitter,
    bit_error_rate,
    bits_to_bytes,
    bytes_to_bits,
    default_noise_sweep,
    measure_point,
    sweep,
)


class GoldenMessageTest(unittest.TestCase):
    """A known message, pushed through a fixed noise profile and seed, must
    decode back to that exact message with zero bit errors."""

    def setUp(self) -> None:
        self.params = ChannelParams(symbol_period=0.5, touch_offset=0.1)
        self.message = b"CP"
        self.bits = bytes_to_bits(self.message)
        self.noise = ChainedNoise([GaussianJitter(sigma=0.05), DropoutNoise(probability=0.05)])

    def _run(self):
        encoder = Encoder(self.params)
        decoder = Decoder(self.params)
        touches = encoder.encode(self.bits)
        noisy = encoder.apply_noise(touches, self.noise, random.Random(2026))
        return decoder.decode(noisy, num_bits=len(self.bits))

    def test_exact_decoded_bits(self) -> None:
        self.assertEqual(
            self._run(),
            [0, 1, 0, 0, 0, 0, 1, 1, 0, 1, 0, 1, 0, 0, 0, 0],
        )

    def test_exact_decoded_message(self) -> None:
        self.assertEqual(bits_to_bytes(self._run()), b"CP")

    def test_zero_bit_errors(self) -> None:
        self.assertEqual(bit_error_rate(self.bits, self._run()), 0.0)

    def test_stable_across_repeated_runs(self) -> None:
        self.assertEqual(self._run(), self._run())


class GoldenCapacityPointTest(unittest.TestCase):
    """A single seeded measurement at a fixed noise level must always report
    the same bit error rate and the same capacity in bits/sec."""

    def test_exact_ber_and_capacity(self) -> None:
        params = ChannelParams(symbol_period=0.5, touch_offset=0.1)
        point = measure_point("golden", params, GaussianJitter(sigma=0.1), seed=777, num_bits=128)

        self.assertAlmostEqual(point.ber, 0.15625)
        self.assertAlmostEqual(point.symbol_rate, 2.0)
        self.assertAlmostEqual(point.capacity_bps, 0.7494751895531537)


class GoldenSweepTest(unittest.TestCase):
    """A full seeded noise sweep over the default noise profile must always
    produce the same ordered list of (BER, capacity) measurements."""

    def test_exact_sweep_results(self) -> None:
        params = ChannelParams(symbol_period=0.5, touch_offset=0.1)
        points = sweep(params, default_noise_sweep(params), seed=42, num_bits=128, trials=2)

        expected = [
            ("gaussian_sigma=0.0000s", 0.0, 2.0),
            ("gaussian_sigma=0.0250s", 0.0, 2.0),
            ("gaussian_sigma=0.0750s", 0.078125, 1.2089243870870452),
            ("gaussian_sigma=0.1500s", 0.125, 0.9128711136008072),
            ("gaussian_sigma=0.2500s", 0.1640625, 0.7121192722386982),
            ("dropout_p=0.00", 0.0, 2.0),
            ("dropout_p=0.10", 0.05859375, 1.3563256950433478),
            ("dropout_p=0.25", 0.13671875, 0.8488388376451579),
            ("dropout_p=0.50", 0.22265625, 0.47002367418419055),
        ]

        self.assertEqual(len(points), len(expected))
        for point, (label, ber, capacity_bps) in zip(points, expected):
            self.assertEqual(point.label, label)
            self.assertAlmostEqual(point.ber, ber)
            self.assertAlmostEqual(point.capacity_bps, capacity_bps)


if __name__ == "__main__":
    unittest.main()
