from __future__ import annotations

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import unittest
from unittest.mock import Mock, patch

from robomaster_lab_sdk.config import LabSdkConfig
from robomaster_lab_sdk.projects import ProjectStore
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
    def saved_bridge(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = ProjectStore(Path(directory.name))
        store.save("LabBridge", 'COMMAND_PORT = 41000\nprint("test")\n')
        return store.path("LabBridge")

    def test_busy_port_blocks_registration_before_entering_lab(self) -> None:
        robot = Robot(config=zero_delay_config())
        robot.base = Mock(connected=True)
        robot.enter_lab = Mock()
        with patch("robomaster_lab_sdk.robot.check_telemetry_port", side_effect=RuntimeError("busy")):
            with self.assertRaisesRegex(RuntimeError, "busy"):
                robot.register_autonomous_bridge()
        robot.enter_lab.assert_not_called()
        robot.base.send_duss.assert_not_called()

    @patch("robomaster_lab_sdk.robot.check_telemetry_port", Mock())
    def test_register_autonomous_bridge_replays_lab_responses_without_start(self) -> None:
        robot = Robot(config=zero_delay_config(), control_port=41000)
        robot.base = Mock(connected=True)
        robot.enter_lab = Mock()
        requests = []
        replies = iter(("d4", "0000", "000517a8c01500", "d0", "00", "00"))

        def send(sender, receiver, attr, cmdset, cmdid, payload):
            self.assertEqual((sender, receiver, attr, cmdset), (2, 0xA9, 0x40, 0x3F))
            requests.append((cmdid, payload))
            callback = robot.base.on.call_args.args[1]
            callback(dict(sender=receiver, receiver=sender, cmdset=cmdset, cmdid=cmdid,
                          attr=0x80, seq=len(requests), header_crc_ok=True,
                          payload=bytes.fromhex(next(replies))))
            return len(requests)

        robot.base.send_duss.side_effect = send
        with patch("robomaster_lab_sdk.robot.upload_lab_dsp",
                   side_effect=lambda ip, dsp: hashlib.md5(dsp).hexdigest()) as ftp:
            path = self.saved_bridge()
            digest = robot.register_autonomous_bridge(path)
        robot.enter_lab.assert_called_once()
        ftp.assert_called_once()
        dsp = ftp.call_args.args[1]
        self.assertEqual(dsp, path.read_bytes())
        root = ET.fromstring(dsp)
        code = root.findtext("code/python_code")
        compile(code, "Lab Bridge", "exec")
        self.assertIn("COMMAND_PORT = 41000", code)
        self.assertNotIn("fire_once", code)
        guid = root.findtext("attribute/guid").encode()
        identity = guid + root.findtext("attribute/sign").encode()
        self.assertEqual(requests, [
            (0xA3, b"\x91" + identity),
            (0xA3, b"\xcd" + guid + bytes(2)),
            (0xA1, bytes.fromhex("01000400") + len(dsp).to_bytes(4, "little")),
            (0xA2, b"\x01\x00" + bytes.fromhex(digest)),
            (0xA3, b"\x01" + identity),
            (0xA3, b"\xa8" + identity),
        ])
        self.assertFalse(robot._lab_program_registered)
        self.assertFalse(robot._last_dsp_md5)

    @patch("robomaster_lab_sdk.robot.check_telemetry_port", Mock())
    def test_unverified_revision_is_not_assigned(self) -> None:
        robot = Robot(config=zero_delay_config())
        robot.base = Mock(connected=True)
        robot._lab_keepalive_thread = Mock()
        robot._transfer_dsp = Mock(return_value="ab" * 16)
        robot._lab_request = Mock(side_effect=[b"\xd4", bytes(2), bytes(1), b"\xd0", b"\x00\xff"])
        with self.assertRaisesRegex(RuntimeError, "registration reply"):
            robot.register_autonomous_bridge(self.saved_bridge())
        self.assertEqual(robot._lab_request.call_count, 5)

    def test_lab_reply_matches_sequence_and_command_even_during_send(self) -> None:
        robot = Robot(config=zero_delay_config())
        base = robot.base

        def send(*args):
            reply = dict(sender=0xA9, receiver=2, attr=0x80, cmdset=0x3F,
                         cmdid=0xA3, seq=17, header_crc_ok=True, payload=b"\x00")
            base._emit("duss", dict(reply, seq=16, payload=b"\xff"))
            base._emit("duss", dict(reply, cmdid=0xA1, payload=b"\xff"))
            base._emit("duss", reply)
            return 17

        base.send_duss = send
        self.assertEqual(robot._lab_request(0xA3, b"test"), b"\x00")
        self.assertFalse(base._callbacks["duss"])
        base.send_duss = Mock(return_value=18)
        with self.assertRaises(TimeoutError):
            robot._lab_request(0xA3, b"test", timeout=0)
        self.assertFalse(base._callbacks["duss"])

    def test_external_bridge_timeout_does_not_stop_robot_program(self) -> None:
        robot = Robot(config=zero_delay_config())
        robot.bridge = Mock(worker_pids={}, wait_for_telemetry=Mock(return_value=False))
        robot._stop_lab_program = Mock()
        with self.assertRaises(TimeoutError):
            robot.start_lab_bridge(externally_started=True)
        robot._stop_lab_program.assert_not_called()
        robot.bridge.close.assert_called_once()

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

    @patch("robomaster_lab_sdk.robot.check_telemetry_port", Mock())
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
