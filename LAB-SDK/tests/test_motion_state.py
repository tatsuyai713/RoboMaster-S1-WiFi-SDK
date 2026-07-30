from __future__ import annotations

from types import SimpleNamespace
import json
import queue
import socket
import threading
import time
import unittest

from robomaster_lab_sdk.chassis import Chassis
from robomaster_lab_sdk.bridge import (
    LabBridge,
    LabTelemetry,
    _tx_process_main,
)
from robomaster_lab_sdk.gimbal import Gimbal
from robomaster_lab_sdk.robot import Robot


class _Bridge:
    def __init__(self) -> None:
        self.commands = []
        self.stop_after = None
        self.stop_event = None

    def send(self, **command):
        self.commands.append(command)
        if self.stop_after is not None and len(self.commands) >= self.stop_after:
            self.stop_event.set()
        return True

    def call(self, module, method, **params):
        self.commands.append({"module": module, "method": method, "params": params})
        return True

    def stop_chassis(self):
        return self.call("chassis", "stop")

    def stop_gimbal(self):
        return self.call("gimbal", "stop")


class _ComponentRobot:
    def __init__(self) -> None:
        self.config = SimpleNamespace(
            max_chassis_speed=3.5,
            max_chassis_yaw_speed=600.0,
            max_gimbal_speed=540.0,
        )
        self.bridge = _Bridge()
        self.command = {
            "x": 0.0,
            "y": 0.0,
            "z": 0.0,
            "gimbal_pitch": 0.0,
            "gimbal_yaw": 0.0,
        }
        self.telemetry_requests = {}
        self.callbacks = {}

    def update_command(self, **values):
        self.command.update(values)
        return True

    def on(self, event, callback):
        self.callbacks.setdefault(event, []).append(callback)
        return callback

    def off(self, event, callback):
        callbacks = self.callbacks.get(event, [])
        if callback not in callbacks:
            return False
        callbacks.remove(callback)
        return True

    def _set_telemetry_request(self, key, fields, freq):
        self.telemetry_requests[key] = (set(fields), int(freq))

    def _clear_telemetry_request(self, key):
        self.telemetry_requests.pop(key, None)


class MotionStateTests(unittest.TestCase):
    def test_motion_components_preserve_physical_speed_units(self) -> None:
        robot = _ComponentRobot()
        chassis = Chassis(robot)
        gimbal = Gimbal(robot)

        chassis.drive_speed(x=0.5, y=-0.25, z=90.0)
        gimbal.drive_speed(pitch_speed=-45.0, yaw_speed=120.0)

        self.assertEqual(
            robot.command,
            {
                "x": 0.5,
                "y": -0.25,
                "z": 90.0,
                "gimbal_pitch": -45.0,
                "gimbal_yaw": 120.0,
            },
        )

    def test_bridge_commands_are_queued_once_and_never_discarded(self) -> None:
        bridge = LabBridge("127.0.0.1")
        bridge._tx_command_queue = queue.Queue()

        for value in range(100):
            self.assertTrue(bridge.send(x=value))
        self.assertEqual(bridge._tx_command_queue.qsize(), 100)
        values = [
            json.loads(bridge._tx_command_queue.get_nowait()[1])["x"]
            for _ in range(100)
        ]
        self.assertEqual(values, list(range(100)))

        self.assertTrue(bridge.call("led", "set_flash", freq=1))
        self.assertTrue(bridge.call("led", "set_flash", freq=2))
        self.assertTrue(bridge.call("led", "set_flash", freq=3))
        self.assertEqual(bridge._tx_command_queue.qsize(), 3)

        self.assertTrue(bridge.stop_gimbal())
        self.assertEqual(bridge._tx_command_queue.qsize(), 4)

    def test_led_and_blaster_events_are_all_queued(self) -> None:
        bridge = LabBridge("127.0.0.1")
        bridge._tx_command_queue = queue.Queue()

        for index in range(100):
            self.assertTrue(bridge.call("led", "set_flash", freq=index))
            self.assertTrue(bridge.send(fire=True, gun_type="led"))

        self.assertEqual(bridge._tx_command_queue.qsize(), 200)

    def test_independent_stop_commands_are_not_coalesced(self) -> None:
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(1.0)
        port = receiver.getsockname()[1]
        command_queue = queue.Queue()
        status_queue = queue.Queue()
        stop_event = threading.Event()

        def payload(sequence, module):
            return json.dumps(
                {
                    "command_seq": sequence,
                    "module": module,
                    "method": "stop",
                }
            ).encode()

        command_queue.put(payload(1, "chassis"))
        command_queue.put(payload(2, "gimbal"))
        worker = threading.Thread(
            target=_tx_process_main,
            args=(
                "127.0.0.1",
                port,
                command_queue,
                status_queue,
                stop_event,
                False,
            ),
        )
        worker.start()
        received = [json.loads(receiver.recv(4096)), json.loads(receiver.recv(4096))]
        stop_event.set()
        worker.join(timeout=1.0)
        receiver.close()

        self.assertEqual(
            [(item["command_seq"], item["module"]) for item in received],
            [(1, "chassis"), (2, "gimbal")],
        )

    def test_arm_and_stop_share_the_ordered_command_queue(self) -> None:
        bridge = LabBridge("127.0.0.1")
        bridge._tx_command_queue = queue.Queue()

        self.assertTrue(bridge.arm())
        self.assertTrue(bridge.stop_robot())

        first = bridge._tx_command_queue.get_nowait()
        second = bridge._tx_command_queue.get_nowait()
        first_payload = json.loads(first[1])
        second_payload = json.loads(second[1])
        self.assertEqual(first_payload["method"], "arm")
        self.assertTrue(second_payload["stop"])
        self.assertLess(
            first_payload["command_seq"],
            second_payload["command_seq"],
        )
        self.assertTrue(bridge._tx_command_queue.empty())

    def test_stop_preserves_one_shot_events_and_command_order(self) -> None:
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(1.0)
        port = receiver.getsockname()[1]
        command_queue = queue.Queue()
        status_queue = queue.Queue()
        stop_event = threading.Event()

        def payload(sequence, **values):
            return json.dumps({"command_seq": sequence, **values}).encode()

        command_queue.put(payload(1, module="system", method="arm"))
        command_queue.put(payload(2, module="gimbal", method="stop"))
        command_queue.put(payload(3, module="chassis", method="set_wheel_speed"))
        worker = threading.Thread(
            target=_tx_process_main,
            args=(
                "127.0.0.1",
                port,
                command_queue,
                status_queue,
                stop_event,
                False,
            ),
        )
        worker.start()
        received = [
            json.loads(receiver.recv(4096)),
            json.loads(receiver.recv(4096)),
            json.loads(receiver.recv(4096)),
        ]
        stop_event.set()
        worker.join(timeout=1.0)
        receiver.close()

        self.assertEqual([item["command_seq"] for item in received], [1, 2, 3])

    def test_gimbal_release_then_wheel_command_does_not_restore_gimbal(self) -> None:
        robot = _ComponentRobot()
        gimbal = Gimbal(robot)
        chassis = Chassis(robot)

        gimbal.drive_speed(pitch_speed=0, yaw_speed=60)
        gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
        chassis.drive_wheels(100, 100, 100, 100)

        self.assertEqual(robot.command["gimbal_pitch"], 0.0)
        self.assertEqual(robot.command["gimbal_yaw"], 0.0)
        self.assertNotIn(
            {"module": "gimbal", "method": "stop", "params": {}},
            robot.bridge.commands,
        )
        self.assertEqual(
            robot.bridge.commands[-1],
            {
                "module": "chassis",
                "method": "set_wheel_speed",
                "params": {"w1": 100, "w2": 100, "w3": 100, "w4": 100},
            },
        )

    def test_update_command_sends_complete_latest_motion_snapshot(self) -> None:
        robot = object.__new__(Robot)
        robot._command = {
            "x": 0.4,
            "y": 0.0,
            "z": 0.0,
            "gimbal_pitch": 0.0,
            "gimbal_yaw": 0.0,
        }
        robot._command_lock = threading.RLock()
        robot._last_sent_command = None
        robot.bridge = _Bridge()

        self.assertTrue(robot.update_command(x=0.4, y=0.0, z=0.0))

        self.assertEqual(
            robot.bridge.commands,
            [{
                "x": 0.4,
                "y": 0.0,
                "z": 0.0,
                "gimbal_pitch": 0.0,
                "gimbal_yaw": 0.0,
            }],
        )

    def test_telemetry_getters_follow_official_subscriptions(self) -> None:
        robot = _ComponentRobot()
        chassis = Chassis(robot)
        gimbal = Gimbal(robot)

        self.assertTrue(chassis.sub_velocity(freq=20, callback=lambda _value: None))
        self.assertEqual(
            robot.telemetry_requests["chassis:velocity"],
            ({"vx", "vy"}, 20),
        )
        self.assertTrue(gimbal.sub_angle(freq=50, callback=lambda _value: None))
        self.assertEqual(
            robot.telemetry_requests["gimbal:angle"],
            ({"gimbal_pitch", "gimbal_yaw"}, 50),
        )
        self.assertTrue(chassis.unsub_velocity())
        self.assertNotIn("chassis:velocity", robot.telemetry_requests)

    def test_chassis_update_preserves_current_gimbal_state(self) -> None:
        robot = object.__new__(Robot)
        robot._command = {
            "x": 0.0,
            "y": 0.0,
            "z": 0.0,
            "gimbal_pitch": 0.0,
            "gimbal_yaw": 0.0,
        }
        robot._command_lock = threading.RLock()
        robot._last_sent_command = None
        robot.bridge = _Bridge()

        self.assertTrue(robot.update_command(gimbal_yaw=0.5, gimbal_pitch=0.0))
        self.assertTrue(robot.update_command(x=0.3, y=0.0, z=0.0))

        self.assertEqual(
            robot.bridge.commands,
            [
                {
                    "x": 0.0,
                    "y": 0.0,
                    "z": 0.0,
                    "gimbal_pitch": 0.0,
                    "gimbal_yaw": 0.5,
                },
                {
                    "x": 0.3,
                    "y": 0.0,
                    "z": 0.0,
                    "gimbal_pitch": 0.0,
                    "gimbal_yaw": 0.5,
                },
            ],
        )

    def test_repeated_motion_state_is_not_resent(self) -> None:
        robot = object.__new__(Robot)
        robot._command = {
            "x": 0.0,
            "y": 0.0,
            "z": 0.0,
            "gimbal_pitch": 0.0,
            "gimbal_yaw": 0.0,
        }
        robot._command_lock = threading.RLock()
        robot._last_sent_command = None
        robot.bridge = _Bridge()

        self.assertTrue(robot.update_command(x=0.3))
        self.assertTrue(robot.update_command(x=0.3))

        self.assertEqual(len(robot.bridge.commands), 1)

    def test_partial_telemetry_packets_keep_complete_callback_values(self) -> None:
        robot = object.__new__(Robot)
        received = []
        robot._callbacks = {"position": [received.append]}
        robot._telemetry_cache = {}
        robot.debug = False

        robot._handle_telemetry(
            LabTelemetry(1, 1, {"x": 1.0, "y": 2.0, "yaw": 3.0})
        )
        robot._handle_telemetry(
            LabTelemetry(2, 2, {"yaw": 4.0})
        )

        self.assertEqual(received, [(1.0, 2.0, 3.0), (1.0, 2.0, 4.0)])


if __name__ == "__main__":
    unittest.main()
