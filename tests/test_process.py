import os
import tempfile
import threading
import time
import unittest

from channelproof import ChannelParams, bit_error_rate, read_mtime, receive, run_channel, send, touch


def make_tmp_file() -> str:
    fd, path = tempfile.mkstemp()
    os.close(fd)
    return path


class TouchTest(unittest.TestCase):
    def test_touch_advances_mtime(self) -> None:
        path = make_tmp_file()
        self.addCleanup(os.remove, path)

        first = read_mtime(path)
        time.sleep(0.05)
        touch(path)
        second = read_mtime(path)

        self.assertGreater(second, first)


class ThreadedSendReceiveTest(unittest.TestCase):
    """Sender and receiver run concurrently, but exchange bits only by
    reading/writing a real file's mtime -- no shared variable between them."""

    def test_round_trip_over_real_file(self) -> None:
        path = make_tmp_file()
        self.addCleanup(os.remove, path)

        params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
        bits = [1, 0, 1, 1, 0, 0, 1, 0]
        start_time = time.time() + 0.2

        received: list = []

        def receiver_thread() -> None:
            received.extend(receive(path, len(bits), params, start_time, poll_interval=0.01))

        t = threading.Thread(target=receiver_thread)
        t.start()
        send(path, bits, params, start_time)
        t.join(timeout=5)

        self.assertFalse(t.is_alive())
        self.assertEqual(received, bits)
        self.assertEqual(bit_error_rate(bits, received), 0.0)


class SeparateProcessesTest(unittest.TestCase):
    """End-to-end check that two actual OS processes with no shared memory
    can exchange bits purely via one file's mtime."""

    def test_run_channel_recovers_sent_bits(self) -> None:
        path = make_tmp_file()
        self.addCleanup(os.remove, path)

        params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
        bits = [1, 1, 0, 1, 0, 0, 1, 1]

        received = run_channel(bits, params, path, poll_interval=0.01)

        self.assertEqual(len(received), len(bits))
        self.assertEqual(received, bits)
        self.assertEqual(bit_error_rate(bits, received), 0.0)


if __name__ == "__main__":
    unittest.main()
