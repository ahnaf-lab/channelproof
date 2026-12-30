import unittest

from channelproof import (
    ChannelParams,
    DropoutNoise,
    GaussianJitter,
    binary_entropy,
    bsc_capacity,
    default_noise_sweep,
    format_report,
    measure_point,
    sweep,
)


class BinaryEntropyTest(unittest.TestCase):
    def test_zero_and_one_have_no_entropy(self) -> None:
        self.assertEqual(binary_entropy(0.0), 0.0)
        self.assertEqual(binary_entropy(1.0), 0.0)

    def test_half_has_max_entropy(self) -> None:
        self.assertAlmostEqual(binary_entropy(0.5), 1.0)

    def test_rejects_out_of_range_probability(self) -> None:
        with self.assertRaises(ValueError):
            binary_entropy(1.5)


class BscCapacityTest(unittest.TestCase):
    def test_no_errors_gives_full_symbol_rate(self) -> None:
        self.assertAlmostEqual(bsc_capacity(symbol_rate=4.0, ber=0.0), 4.0)

    def test_half_ber_gives_zero_capacity(self) -> None:
        self.assertAlmostEqual(bsc_capacity(symbol_rate=4.0, ber=0.5), 0.0)

    def test_symmetric_around_half(self) -> None:
        low = bsc_capacity(symbol_rate=4.0, ber=0.1)
        high = bsc_capacity(symbol_rate=4.0, ber=0.9)
        self.assertAlmostEqual(low, high)

    def test_rejects_negative_symbol_rate(self) -> None:
        with self.assertRaises(ValueError):
            bsc_capacity(symbol_rate=-1.0, ber=0.0)


class MeasurePointTest(unittest.TestCase):
    def test_zero_noise_has_zero_ber_and_full_capacity(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        point = measure_point("none", params, GaussianJitter(sigma=0.0), seed=1, num_bits=64)

        self.assertEqual(point.ber, 0.0)
        self.assertAlmostEqual(point.symbol_rate, 1.0)
        self.assertAlmostEqual(point.capacity_bps, 1.0)

    def test_heavy_dropout_degrades_capacity(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        clean = measure_point("clean", params, DropoutNoise(probability=0.0), seed=1, num_bits=128)
        noisy = measure_point("lossy", params, DropoutNoise(probability=0.5), seed=1, num_bits=128)

        self.assertGreater(noisy.ber, clean.ber)
        self.assertLess(noisy.capacity_bps, clean.capacity_bps)

    def test_same_seed_is_reproducible(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        noise = DropoutNoise(probability=0.3)
        a = measure_point("x", params, noise, seed=42, num_bits=64)
        b = measure_point("x", params, noise, seed=42, num_bits=64)
        self.assertEqual(a, b)


class SweepTest(unittest.TestCase):
    def test_returns_one_point_per_noise_source(self) -> None:
        params = ChannelParams(symbol_period=0.5, touch_offset=0.1)
        points = sweep(
            params,
            [("a", GaussianJitter(sigma=0.0)), ("b", DropoutNoise(probability=0.2))],
            seed=0,
            num_bits=64,
            trials=2,
        )
        self.assertEqual(len(points), 2)
        self.assertEqual([p.label for p in points], ["a", "b"])

    def test_rejects_zero_trials(self) -> None:
        params = ChannelParams()
        with self.assertRaises(ValueError):
            sweep(params, [("a", GaussianJitter(sigma=0.0))], trials=0)

    def test_default_noise_sweep_is_nonempty_and_runnable(self) -> None:
        params = ChannelParams(symbol_period=0.25, touch_offset=0.05)
        points = sweep(params, default_noise_sweep(params), seed=0, num_bits=64, trials=1)
        self.assertGreater(len(points), 0)
        for point in points:
            self.assertGreaterEqual(point.ber, 0.0)
            self.assertLessEqual(point.ber, 1.0)
            self.assertGreaterEqual(point.capacity_bps, 0.0)


class FormatReportTest(unittest.TestCase):
    def test_includes_header_and_each_label(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        points = sweep(
            params,
            [("quiet", GaussianJitter(sigma=0.0))],
            seed=0,
            num_bits=32,
            trials=1,
        )
        report = format_report(points)

        self.assertIn("condition", report)
        self.assertIn("capacity (bits/sec)", report)
        self.assertIn("quiet", report)


if __name__ == "__main__":
    unittest.main()
