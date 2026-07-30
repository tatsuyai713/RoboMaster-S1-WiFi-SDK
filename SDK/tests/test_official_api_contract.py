from __future__ import annotations

import inspect
import queue
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import robomaster_s1_sdk_app
from robomaster import robot
from robomaster_s1_sdk import protocol
from robomaster_s1_sdk.blaster import Blaster
from robomaster_s1_sdk.camera import Camera
from robomaster_s1_sdk.robot import CONTROL_PAYLOADS, Robot


ROOT = Path(__file__).resolve().parents[2]


class _EventRobot:
    robot_ip = "192.168.2.1"

    def __init__(self) -> None:
        self.callbacks = {}
        self.settings = None
        self.audio = None

    def on(self, name, callback) -> None:  # noqa: ANN001
        self.callbacks[name] = callback


class _BlasterRobot:
    def __init__(self) -> None:
        self.calls = []

    def send_duss(self, *args) -> None:  # noqa: ANN002
        self.calls.append(("duss", args))

    def fire_led_gun(self) -> None:
        self.calls.append(("led",))

    def fire_physical_gun(self) -> None:
        self.calls.append(("physical",))


class OfficialApiContractTests(unittest.TestCase):
    def test_robot_initialize_has_official_signature(self) -> None:
        signature = inspect.signature(robot.Robot.initialize)
        self.assertEqual(
            list(signature.parameters),
            ["self", "conn_type", "proto_type", "sn"],
        )
        self.assertEqual(signature.parameters["conn_type"].default, "ap")
        self.assertEqual(signature.parameters["proto_type"].default, "udp")

    def test_s1_robot_exposes_official_reset_methods(self) -> None:
        self.assertTrue(callable(robot.Robot.reset))
        self.assertTrue(callable(robot.Robot.reset_robot_mode))

    def test_video_classifier_accepts_short_final_fragment(self) -> None:
        packet = bytearray(21)
        packet[0] = 0x01
        packet[2:4] = b"\x12\x34"
        packet[6] = 0x02
        self.assertTrue(protocol.looks_like_video_fragment(bytes(packet)))

    def test_video_classifier_rejects_non_video_channel(self) -> None:
        packet = bytearray(32)
        packet[2:4] = b"\x12\x34"
        packet[6] = 0x03
        self.assertFalse(protocol.looks_like_video_fragment(bytes(packet)))

    def test_raw_video_reader_does_not_consume_decoder_input(self) -> None:
        event_robot = _EventRobot()
        camera = Camera(event_robot)
        chunk = b"\x00\x00\x00\x01\x67test"
        event_robot.callbacks["video"](chunk)
        self.assertEqual(camera.read_h264_chunk(timeout=0), chunk)
        self.assertEqual(camera._decoder_chunks.get_nowait(), chunk)
        with self.assertRaises(queue.Empty):
            camera._raw_chunks.get_nowait()

    def test_sdk_app_uses_official_camera_api(self) -> None:
        source = (ROOT / "robomaster_s1_sdk_app.py").read_text(encoding="utf-8")
        self.assertIn("self.robot.camera.start_video_stream(", source)
        self.assertIn("self.robot.camera.read_video_frame(", source)
        self.assertIn("self.robot.chassis.drive_speed(", source)
        self.assertIn("self.robot.gimbal.drive_speed(", source)
        self.assertIn("self.robot.blaster.fire(", source)
        self.assertNotIn("self.robot.chassis.forward", source)
        self.assertNotIn("self.robot.gimbal.left", source)
        self.assertNotIn("self._start_video_process()", source)

    def test_sdk_app_search_uses_official_connection_api(self) -> None:
        app = object.__new__(robomaster_s1_sdk_app.UnifiedApp)
        app.events = queue.Queue()
        with mock.patch.object(
            robomaster_s1_sdk_app.sdk_conn_module,
            "scan_robot_ip_list",
            return_value=["192.168.23.149"],
        ) as scan:
            app._search_robots_worker()
        scan.assert_called_once_with(timeout=3.0)
        event = app.events.get_nowait()
        self.assertEqual(event.kind, "search_complete")
        self.assertEqual(event.discovered_ips, ("192.168.23.149",))

    def test_gimbal_button_uses_captured_velocity_command(self) -> None:
        s1 = Robot()
        sent = []
        s1.send_control_payload = lambda payload: None
        s1.send_duss = lambda *args: sent.append(args)
        s1.gimbal.left()
        s1._send_control_frame()
        self.assertEqual(sent[0][:5], (0x02, 0x04, 0x00, 0x04, 0x69))
        self.assertEqual(
            sent[0][5],
            protocol.build_gimbal_velocity_payload(0.0, 0.6),
        )

    def test_chassis_and_gimbal_commands_do_not_overwrite_each_other(self) -> None:
        s1 = Robot()
        chassis = []
        gimbal = []
        s1.send_control_payload = chassis.append
        s1.send_duss = lambda *args: gimbal.append(args[5])
        s1.chassis.drive_speed(x=1.5)
        s1.gimbal.drive_speed(pitch_speed=30.0, yaw_speed=-60.0)
        s1._send_control_frame()
        self.assertEqual(chassis, [CONTROL_PAYLOADS["forward"]])
        self.assertEqual(
            gimbal,
            [protocol.build_gimbal_velocity_payload(0.25, -0.5)],
        )

    def test_official_chassis_cardinals_keep_captured_payloads(self) -> None:
        s1 = Robot()
        cases = (
            ({"x": 1.0}, "forward"),
            ({"x": -1.0}, "back"),
            ({"y": 1.0}, "left"),
            ({"y": -1.0}, "right"),
            ({}, "stop"),
        )
        for arguments, expected in cases:
            with self.subTest(expected=expected):
                s1.chassis.drive_speed(**arguments)
                self.assertEqual(s1._control_name, expected)

    def test_receive_loop_does_not_block_on_mode_transition(self) -> None:
        s1 = Robot(control_hz=50)
        s1._connected = True
        s1._mode_lock.acquire()
        thread = threading.Thread(target=s1._loop)
        thread.start()
        try:
            time.sleep(0.03)
            s1._stop.set()
            thread.join(timeout=0.2)
            self.assertFalse(thread.is_alive())
        finally:
            s1._mode_lock.release()
            s1._stop.set()
            thread.join(timeout=0.2)

    def test_sdk_app_fire_uses_official_fire_type_argument(self) -> None:
        calls = []
        worker = object.__new__(robomaster_s1_sdk_app.SdkS1Worker)
        worker.robot = SimpleNamespace(
            blaster=SimpleNamespace(
                fire=lambda **kwargs: calls.append(kwargs),
            )
        )
        worker.fire_type = "ir"
        worker.events = queue.Queue()
        worker._execute_command("gun_type:physical")
        worker._execute_command("trigger_button")
        self.assertEqual(calls, [{"fire_type": "water", "times": 1}])

    def test_blaster_uses_unified_trigger_after_selected_config(self) -> None:
        s1 = _BlasterRobot()
        blaster = Blaster(s1)
        blaster.fire()
        self.assertEqual(s1.calls, [("led",)])
        s1.calls.clear()
        with mock.patch("robomaster_s1_sdk.blaster.time.sleep"):
            blaster.set_type("physical")
        s1.calls.clear()
        blaster.fire()
        self.assertEqual(s1.calls, [("led",)])


if __name__ == "__main__":
    unittest.main()
