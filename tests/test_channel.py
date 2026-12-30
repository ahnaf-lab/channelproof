import random
import unittest

from channelproof import (
    ChannelParams,
    Decoder,
    Encoder,
    GaussianJitter,
    bit_error_rate,
)


class ChannelParamsTest(unittest.TestCase):
    def test_rejects_nonpositive_symbol_period(self) -> None:
        with self.assertRaises(ValueError):
            ChannelParams(symbol_period=0.0)

    def test_rejects_touch_offset_outside_slot(self) -> None:
        with self.assertRaises(ValueError):
            ChannelParams(symbol_period=1.0, touch_offset=1.0)


class EncodeDecodeRoundTripTest(unittest.TestCase):
    def setUp(self) -> None:
        self.params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        self.encoder = Encoder(self.params)
        self.decoder = Decoder(self.params)

    def test_round_trip_without_noise(self) -> None:
        bits = [1, 0, 1, 1, 0, 0, 1, 0]
        touches = self.encoder.encode(bits)
        recovered = self.decoder.decode(touches, num_bits=len(bits))
        self.assertEqual(recovered, bits)

    def test_zero_bit_produces_no_touch(self) -> None:
        touches = self.encoder.encode([0, 1, 0])
        self.assertIsNone(touches[0])
        self.assertIsNone(touches[2])
        self.assertEqual(touches[1], 1.5)

    def test_rejects_invalid_bit(self) -> None:
        with self.assertRaises(ValueError):
            self.encoder.encode([0, 2, 1])


class NoisyChannelTest(unittest.TestCase):
    def test_small_jitter_survives_decoding(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        encoder = Encoder(params)
        decoder = Decoder(params)
        bits = [1, 0, 1, 1, 0, 1, 0, 0, 1, 1]

        touches = encoder.encode(bits)
        noisy = encoder.apply_noise(touches, GaussianJitter(sigma=0.02), random.Random(1234))
        recovered = decoder.decode(noisy, num_bits=len(bits))

        self.assertEqual(recovered, bits)
        self.assertEqual(bit_error_rate(bits, recovered), 0.0)

    def test_same_seed_gives_identical_run(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        encoder = Encoder(params)
        bits = [1, 1, 0, 1, 0, 0, 1, 0]
        touches = encoder.encode(bits)

        run_a = encoder.apply_noise(touches, GaussianJitter(sigma=0.3), random.Random(99))
        run_b = encoder.apply_noise(touches, GaussianJitter(sigma=0.3), random.Random(99))

        self.assertEqual(run_a, run_b)

    def test_large_jitter_can_corrupt_decoding(self) -> None:
        params = ChannelParams(symbol_period=1.0, touch_offset=0.5)
        encoder = Encoder(params)
        decoder = Decoder(params)
        bits = [1] * 20

        touches = encoder.encode(bits)
        noisy = encoder.apply_noise(touches, GaussianJitter(sigma=5.0), random.Random(5))
        recovered = decoder.decode(noisy, num_bits=len(bits))

        self.assertGreater(bit_error_rate(bits, recovered), 0.0)


class BitErrorRateTest(unittest.TestCase):
    def test_counts_mismatches(self) -> None:
        self.assertEqual(bit_error_rate([1, 0, 1, 1], [1, 0, 0, 1]), 0.25)

    def test_identical_sequences_have_zero_error(self) -> None:
        self.assertEqual(bit_error_rate([1, 1, 0], [1, 1, 0]), 0.0)

    def test_rejects_mismatched_lengths(self) -> None:
        with self.assertRaises(ValueError):
            bit_error_rate([1, 0], [1])


if __name__ == "__main__":
    unittest.main()
