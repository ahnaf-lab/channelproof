import io
import os
import tempfile
import unittest

from channelproof import ChannelParams, Encoder
from channelproof.scope import HIGH_CHAR, LOW_CHAR, ScopeFrame, TraceBuffer, run_scope


class TraceBufferTest(unittest.TestCase):
    def test_rejects_nonpositive_width(self) -> None:
        with self.assertRaises(ValueError):
            TraceBuffer(width=0)

    def test_rejects_invalid_bit(self) -> None:
        buf = TraceBuffer(width=5)
        with self.assertRaises(ValueError):
            buf.push_bit(2)

    def test_renders_pulses_and_bits(self) -> None:
        buf = TraceBuffer(width=5)
        buf.push_sample(False)
        buf.push_sample(True)
        buf.push_sample(False)
        buf.push_bit(1)
        buf.push_bit(0)

        frame = buf.render()

        self.assertIsInstance(frame, ScopeFrame)
        self.assertEqual(frame.wave[-3:], LOW_CHAR + HIGH_CHAR + LOW_CHAR)
        self.assertEqual(frame.bits, "bits: 10")

    def test_truncates_and_pads_to_width(self) -> None:
        buf = TraceBuffer(width=3)
        for high in [True, False, True, False, True]:
            buf.push_sample(high)

        frame = buf.render()

        self.assertEqual(len(frame.wave), 3)
        self.assertEqual(frame.wave, HIGH_CHAR + LOW_CHAR + HIGH_CHAR)

    def test_empty_buffer_renders_all_low(self) -> None:
        buf = TraceBuffer(width=4)
        frame = buf.render()
        self.assertEqual(frame.wave, LOW_CHAR * 4)
        self.assertEqual(frame.bits, "bits: ")


class _FakeClock:
    def __init__(self, start: float):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, dt: float) -> None:
        self.now += dt


class RunScopeTest(unittest.TestCase):
    """Drives `run_scope` with a fake clock/sleep over a real temp file, so
    the test is fast and deterministic instead of depending on real timing."""

    def test_decodes_bits_and_renders_live_trace(self) -> None:
        fd, path = tempfile.mkstemp()
        os.close(fd)
        self.addCleanup(os.remove, path)

        params = ChannelParams(symbol_period=1.0, touch_offset=0.1)
        bits = [1, 0, 1, 1]
        start_time = 1000.0

        encoder = Encoder(params)
        touch_times = [t for t in encoder.encode(bits, start_time=start_time) if t is not None]

        clock = _FakeClock(start_time)
        out = io.StringIO()
        state = {"idx": 0}

        def fake_sleep(dt: float) -> None:
            clock.advance(dt)
            while state["idx"] < len(touch_times) and clock.now >= touch_times[state["idx"]]:
                when = touch_times[state["idx"]]
                os.utime(path, (when, when))
                state["idx"] += 1

        received = run_scope(
            path,
            num_bits=len(bits),
            params=params,
            start_time=start_time,
            out=out,
            poll_interval=0.05,
            grace=0.1,
            width=20,
            clock=clock,
            sleep=fake_sleep,
        )

        self.assertEqual(received, bits)
        output = out.getvalue()
        self.assertIn("bits: 1011", output)
        self.assertIn(HIGH_CHAR, output)


if __name__ == "__main__":
    unittest.main()
