import random
import unittest

from channelproof import (
    ChainedNoise,
    DropoutNoise,
    GaussianJitter,
    MtimeQuantizer,
    UniformJitter,
)


class GaussianJitterTest(unittest.TestCase):
    def test_zero_sigma_is_identity(self) -> None:
        noise = GaussianJitter(sigma=0.0)
        self.assertEqual(noise.apply(10.0, random.Random(1)), 10.0)

    def test_same_seed_is_reproducible(self) -> None:
        noise = GaussianJitter(sigma=0.5)
        a = noise.apply(10.0, random.Random(42))
        b = noise.apply(10.0, random.Random(42))
        self.assertEqual(a, b)

    def test_rejects_negative_sigma(self) -> None:
        with self.assertRaises(ValueError):
            GaussianJitter(sigma=-1.0)


class UniformJitterTest(unittest.TestCase):
    def test_bounded_within_spread(self) -> None:
        noise = UniformJitter(spread=0.25)
        rng = random.Random(7)
        for _ in range(100):
            perturbed = noise.apply(5.0, rng)
            assert perturbed is not None
            self.assertTrue(4.75 <= perturbed <= 5.25)

    def test_rejects_negative_spread(self) -> None:
        with self.assertRaises(ValueError):
            UniformJitter(spread=-0.1)


class MtimeQuantizerTest(unittest.TestCase):
    def test_floors_to_resolution(self) -> None:
        noise = MtimeQuantizer(resolution=2.0)
        self.assertEqual(noise.apply(5.9, random.Random(0)), 4.0)
        self.assertEqual(noise.apply(6.0, random.Random(0)), 6.0)

    def test_rejects_nonpositive_resolution(self) -> None:
        with self.assertRaises(ValueError):
            MtimeQuantizer(resolution=0.0)


class DropoutNoiseTest(unittest.TestCase):
    def test_probability_zero_never_drops(self) -> None:
        noise = DropoutNoise(probability=0.0)
        rng = random.Random(3)
        for _ in range(20):
            self.assertIsNotNone(noise.apply(1.0, rng))

    def test_probability_one_always_drops(self) -> None:
        noise = DropoutNoise(probability=1.0)
        rng = random.Random(3)
        for _ in range(20):
            self.assertIsNone(noise.apply(1.0, rng))

    def test_rejects_out_of_range_probability(self) -> None:
        with self.assertRaises(ValueError):
            DropoutNoise(probability=1.5)


class ChainedNoiseTest(unittest.TestCase):
    def test_applies_sources_in_order(self) -> None:
        chain = ChainedNoise([MtimeQuantizer(resolution=1.0), GaussianJitter(sigma=0.0)])
        self.assertEqual(chain.apply(5.9, random.Random(0)), 5.0)

    def test_short_circuits_on_drop(self) -> None:
        chain = ChainedNoise([DropoutNoise(probability=1.0), GaussianJitter(sigma=1.0)])
        self.assertIsNone(chain.apply(5.0, random.Random(0)))


if __name__ == "__main__":
    unittest.main()
