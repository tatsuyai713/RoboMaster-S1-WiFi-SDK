from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from robomaster_lab_sdk.config import LabSdkConfig
from robomaster_lab_sdk.robot import Robot


class _Base:
    def __init__(self, calls) -> None:  # noqa: ANN001
        self.calls = calls
        self.robot_ip = "192.0.2.1"
        self.connected = False

    def on(self, event, callback):  # noqa: ANN001
        return callback

    def initialize(self, **kwargs) -> bool:  # noqa: ANN003
        self.calls.append("connect")
        self.connected = True
        return True

    def close(self) -> None:
        self.calls.append("close")
        self.connected = False

    def reset_control_state(self) -> None:
        self.calls.append("reset")

    def send_control_payload(self, payload) -> None:  # noqa: ANN001
        self.calls.append(("control", bytes(payload).hex()))

    def send_duss(self, sender, receiver, attr, cmdset, cmdid, payload) -> None:  # noqa: ANN001
        self.calls.append(
            (
                "duss",
                sender,
                receiver,
                attr,
                cmdset,
                cmdid,
                bytes(payload).hex(),
            )
        )


class _Bridge:
    def __init__(self, ready: bool = True) -> None:
        self.robot_ip = ""
        self.ready = ready
        self.calls = []

    def prime(self, count=1, interval=0.0) -> None:
        self.calls.append("prime")

    def send(self, **command) -> bool:  # noqa: ANN003
        self.calls.append(("send", command.get("method")))
        return True

    def wait_for_telemetry(self, timeout=None) -> bool:  # noqa: ANN001
        self.calls.append("wait")
        return self.ready

    def close(self) -> None:
        self.calls.append("close")


def zero_delay_config(**values) -> LabSdkConfig:  # noqa: ANN003
    defaults = {
        "connect_settle_sec": 0.0,
        "lab_mode_settle_sec": 0.0,
        "upload_settle_sec": 0.0,
        "program_start_settle_sec": 0.0,
        "upload_retry_timeout_sec": 0.0,
        "bridge_ready_timeout_sec": 0.0,
        "bridge_probe_interval_sec": 0.0,
    }
    defaults.update(values)
    return LabSdkConfig(**defaults)


class LabLifecycleTests(unittest.TestCase):
    def test_robot_requires_matching_session_telemetry(self) -> None:
        robot = Robot(config=zero_delay_config())
        self.assertTrue(robot.bridge.require_session_id)

    def test_initialize_only_connects(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot.bridge = SimpleNamespace(robot_ip="")
        robot.enter_lab = lambda: calls.append("lab")
        robot.upload_lab_bridge = lambda: calls.append("upload")
        robot.start_lab_program = lambda: calls.append("program")
        robot.start_lab_bridge = lambda: calls.append("bridge")

        with patch("robomaster_lab_sdk.robot.time.sleep") as sleep:
            self.assertTrue(robot.initialize(auto_lab=True))
        self.assertEqual(calls, ["connect"])
        sleep.assert_not_called()

    def test_bridge_readiness_probe_primes_before_requesting_telemetry(self) -> None:
        robot = object.__new__(Robot)
        robot.config = zero_delay_config(bridge_ready_timeout_sec=0.1)
        robot.bridge = _Bridge(ready=True)

        robot._wait_for_lab_bridge()

        self.assertEqual(
            robot.bridge.calls,
            ["prime", ("send", "set_telemetry"), "wait"],
        )

    def test_bridge_start_timeout_closes_transport(self) -> None:
        robot = object.__new__(Robot)
        robot.config = zero_delay_config()
        robot.bridge = _Bridge(ready=False)

        with self.assertRaises(TimeoutError):
            robot._wait_for_lab_bridge()
        self.assertEqual(robot.bridge.calls[-1], "close")

    def test_enter_lab_uses_mode_setup_and_query_sequence(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot._stop_lab_keepalive = lambda: calls.append("keepalive-stop")
        robot._start_lab_keepalive = lambda: calls.append("keepalive-start")

        with patch("robomaster_lab_sdk.robot.time.sleep"):
            robot.enter_lab()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(
            duss_commands,
            [
                (0x3F, 0x04, "020302"),
                (
                    0x3F,
                    0x09,
                    "05000000ea03000000000000ef0300000a000000"
                    "f003000000000000f1030000b80b0000f2030000"
                    "dc0500000000000000000000",
                ),
                (0x3F, 0x57, ""),
            ],
        )
        self.assertEqual(calls[0], "keepalive-stop")
        self.assertEqual(calls[1], "reset")
        self.assertEqual(calls[3], "keepalive-start")
        self.assertEqual(robot.base._next_mode_keepalive, float("inf"))

    def test_upload_always_sends_prepare_metadata_and_size(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        identity = SimpleNamespace(
            guid="1" * 32,
            sign="2" * 16,
            full_marker=0x51,
            guid_marker=0x9D,
        )

        with (
            patch(
                "robomaster_lab_sdk.robot.build_lab_bridge_dsp",
                return_value=("abc", identity),
            ),
            patch(
                "robomaster_lab_sdk.robot.upload_lab_dsp",
                return_value="3" * 32,
            ),
            patch("robomaster_lab_sdk.robot.time.sleep"),
        ):
            digest = robot.upload_lab_bridge()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(
            duss_commands,
            [
                (0x3F, 0x4C, "00"),
                (0x3F, 0xA3, "51" + ("31" * 32) + ("32" * 16)),
                (0x3F, 0xA3, "9d" + ("31" * 32) + "0000"),
                (0x3F, 0xA1, "0100040003000000"),
            ],
        )
        self.assertEqual(digest, "3" * 32)
        self.assertFalse(robot._lab_program_registered)

    def test_stop_lab_program_uses_restartable_duss_sequence(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot._last_guid = "1" * 32
        robot._last_sign = "2" * 16
        robot._last_full_marker = 0x21
        robot._stop_lab_keepalive = lambda: calls.append("keepalive-stop")
        robot._start_lab_keepalive = lambda: calls.append("keepalive-start")

        with patch("robomaster_lab_sdk.robot.time.sleep"):
            robot.stop_lab_program()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(
            duss_commands,
            [
                (0x3F, 0xA3, "55" + ("31" * 32) + ("32" * 16)),
                (0x3F, 0xBA, "00"),
            ],
        )
        self.assertFalse(robot._lab_program_registered)
        self.assertEqual(calls[-1], "keepalive-start")

    def test_start_after_stop_sends_only_runtime_start(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot._last_dsp_md5 = "3" * 32
        robot._lab_program_registered = True
        robot._stop_lab_keepalive = lambda: calls.append("keepalive-stop")

        with patch("robomaster_lab_sdk.robot.time.sleep"):
            robot.start_lab_program()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(duss_commands, [(0x3F, 0xAB, "01")])
        self.assertTrue(robot._lab_program_registered)

    def test_start_after_exit_sends_only_runtime_start(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot._last_dsp_md5 = "3" * 32
        robot._lab_program_registered = True
        robot._stop_lab_keepalive = lambda: calls.append("keepalive-stop")

        with patch("robomaster_lab_sdk.robot.time.sleep"):
            robot.start_lab_program()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(duss_commands, [(0x3F, 0xAB, "01")])

    def test_exit_lab_uses_captured_windows_app_exit_sequence(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot.base._solo = True
        robot.base._next_mode_keepalive = float("inf")
        robot._last_guid = "1" * 32
        robot._last_sign = "2" * 16
        robot._lab_program_registered = True
        robot._stop_lab_keepalive = lambda: calls.append("keepalive-stop")

        with patch("robomaster_lab_sdk.robot.time.sleep"):
            robot.exit_lab()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(
            duss_commands,
            [
                (0x3F, 0x04, "000300"),
                (0x3F, 0x77, "010300"),
                (0x3F, 0x04, "000300"),
            ],
        )
        controls = [
            item
            for item in calls
            if isinstance(item, tuple) and item[0] == "control"
        ]
        self.assertEqual(
            controls,
            [("control", "0000042000010840000210")],
        )
        self.assertFalse(robot.base._solo)
        self.assertEqual(robot.base._next_mode_keepalive, 0.0)
        self.assertTrue(robot._lab_program_registered)
        self.assertEqual(calls[-1], "reset")

    def test_exit_then_start_does_not_register_program_again(self) -> None:
        calls = []
        robot = Robot(config=zero_delay_config())
        robot.base = _Base(calls)
        robot._last_dsp_md5 = "3" * 32
        robot._lab_program_registered = True
        robot._stop_lab_keepalive = lambda: calls.append("keepalive-stop")

        with patch("robomaster_lab_sdk.robot.time.sleep"):
            robot.exit_lab()
            robot.start_lab_program()

        duss_commands = [
            (item[4], item[5], item[6])
            for item in calls
            if isinstance(item, tuple) and item[0] == "duss"
        ]
        self.assertEqual(duss_commands[-1], (0x3F, 0xAB, "01"))
        self.assertFalse(any(command[1] == 0xA2 for command in duss_commands))


if __name__ == "__main__":
    unittest.main()
