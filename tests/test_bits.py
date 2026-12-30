import unittest

from channelproof import bits_to_bytes, bytes_to_bits


class BitsRoundTripTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        data = b"Hi!"
        bits = bytes_to_bits(data)
        self.assertEqual(len(bits), 24)
        self.assertEqual(bits_to_bytes(bits), data)

    def test_known_value(self) -> None:
        # 0xA5 = 1010 0101
        self.assertEqual(bytes_to_bits(b"\xa5"), [1, 0, 1, 0, 0, 1, 0, 1])

    def test_empty_round_trip(self) -> None:
        self.assertEqual(bytes_to_bits(b""), [])
        self.assertEqual(bits_to_bytes([]), b"")

    def test_bad_length_rejected(self) -> None:
        with self.assertRaises(ValueError):
            bits_to_bytes([1, 0, 1])

    def test_bad_bit_value_rejected(self) -> None:
        with self.assertRaises(ValueError):
            bits_to_bytes([0, 1, 2, 0, 0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
