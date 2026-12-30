import os
import sys
import tempfile
import unittest

from channelproof import ChannelParams
from channelproof.sandbox import (
    ProbeResult,
    SandboxEndpoint,
    _build_worker_command,
    format_probe_result,
    run_probe,
)


def make_tmp_file() -> str:
    fd, path = tempfile.mkstemp()
    os.close(fd)
    return path


class BuildWorkerCommandTest(unittest.TestCase):
    def test_includes_exec_prefix_and_args_in_order(self) -> None:
        endpoint = SandboxEndpoint(exec_prefix=("docker", "exec", "sandbox-a"))
        params = ChannelParams(symbol_period=0.25, touch_offset=0.05)

        cmd = _build_worker_command(
            endpoint,
            "send",
            "/shared/demo",
            params,
            seed=7,
            num_bits=16,
            start_time=1000.0,
            poll_interval=0.005,
            grace=0.1,
        )

        self.assertEqual(cmd[:3], ["docker", "exec", "sandbox-a"])
        self.assertIn(sys.executable, cmd)
        self.assertIn("-m", cmd)
        self.assertIn("channelproof.sandbox", cmd)
        self.assertEqual(cmd[-9], "send")
        self.assertEqual(cmd[-8], "/shared/demo")

    def test_rejects_unknown_role(self) -> None:
        endpoint = SandboxEndpoint()
        params = ChannelParams()
        with self.assertRaises(ValueError):
            _build_worker_command(endpoint, "bogus", "/tmp/x", params, 0, 8, 0.0, 0.005, 0.1)


class RunProbeLocalBaselineTest(unittest.TestCase):
    """No sandbox/container wrapper at all -- both workers are bare local
    subprocesses sharing one real file, which should behave like an
    unobstructed channel: near-zero bit error rate, capacity close to the
    raw symbol rate."""

    def test_unisolated_pair_exceeds_a_strict_threshold(self) -> None:
        path = make_tmp_file()
        self.addCleanup(os.remove, path)
        params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
        endpoint = SandboxEndpoint()

        result = run_probe(
            endpoint,
            endpoint,
            path,
            params,
            threshold_bps=0.01,
            num_bits=12,
            startup_delay=0.3,
        )

        self.assertIsInstance(result, ProbeResult)
        self.assertLess(result.ber, 0.5)
        self.assertFalse(result.passed)
        self.assertIn("FAIL", format_probe_result(result))

    def test_unisolated_pair_passes_a_lenient_threshold(self) -> None:
        path = make_tmp_file()
        self.addCleanup(os.remove, path)
        params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
        endpoint = SandboxEndpoint()

        result = run_probe(
            endpoint,
            endpoint,
            path,
            params,
            threshold_bps=result_capacity_upper_bound(params),
            num_bits=12,
            startup_delay=0.3,
        )

        self.assertTrue(result.passed)
        self.assertIn("PASS", format_probe_result(result))


def result_capacity_upper_bound(params: ChannelParams) -> float:
    return 1.0 / params.symbol_period


class RunProbeErrorHandlingTest(unittest.TestCase):
    def test_nonexistent_exec_prefix_raises(self) -> None:
        path = make_tmp_file()
        self.addCleanup(os.remove, path)
        params = ChannelParams(symbol_period=0.2, touch_offset=0.05)
        broken = SandboxEndpoint(exec_prefix=("definitely-not-a-real-command-xyz",))
        working = SandboxEndpoint()

        with self.assertRaises(Exception):
            run_probe(broken, working, path, params, threshold_bps=1.0, num_bits=4)


if __name__ == "__main__":
    unittest.main()
