from __future__ import annotations

import unittest
from types import SimpleNamespace

from robomaster_s1_lab_app import LabApp


class _Component:
    def __init__(self) -> None:
        self.stop_count = 0
        self.commands = []

    def drive_speed(self, **values) -> bool:
        self.commands.append(values)
        return True

    def stop(self) -> None:
        self.stop_count += 1


class _Robot:
    def __init__(self) -> None:
        self.chassis = _Component()
        self.gimbal = _Component()
        self.connected = True
        self.exit_lab_count = 0
        self.start_lab_program_count = 0
        self.stop_lab_bridge_count = 0
        self.config = SimpleNamespace(control_period_sec=0.02)

    def exit_lab(self) -> None:
        self.exit_lab_count += 1

    def start_lab_program(self) -> None:
        self.start_lab_program_count += 1

    def stop_lab_bridge(self) -> None:
        self.stop_lab_bridge_count += 1


class LabGuiMotionTests(unittest.TestCase):
    def make_app(self):
        app = object.__new__(LabApp)
        app.robot = _Robot()
        app.bridge = object()
        app.current_action_group = None
        app.log = lambda _message: None
        app.yaw_var = SimpleNamespace(get=lambda: 0.5)
        app.robot.config.max_chassis_yaw_speed = 120.0
        app.scheduled = []
        app.cancelled = []
        app.after = lambda delay, callback: app.scheduled.append((delay, callback)) or "job"
        app.after_cancel = lambda job: app.cancelled.append(job)
        return app

    def test_chassis_and_gimbal_commands_are_independent(self) -> None:
        app = self.make_app()
        app.drive_gimbal(yaw=12.0)
        app.drive_chassis(x=0.2)
        self.assertEqual(
            app.robot.gimbal.commands,
            [{"pitch_speed": 0.0, "yaw_speed": 12.0}],
        )
        self.assertEqual(
            app.robot.chassis.commands,
            [{"x": 0.2, "y": 0.0, "z": 0.0}],
        )
        self.assertEqual(app.robot.gimbal.stop_count, 0)
        self.assertEqual(app.robot.chassis.stop_count, 0)

    def test_release_sets_only_chassis_velocity_to_zero(self) -> None:
        app = self.make_app()

        app.begin_command("chassis", lambda: app.drive_chassis(x=0.2))

        self.assertEqual(app.robot.chassis.commands, [{"x": 0.2, "y": 0.0, "z": 0.0}])
        self.assertEqual(app.scheduled, [])

        app._end_current_command()

        self.assertEqual(
            app.robot.chassis.commands,
            [
                {"x": 0.2, "y": 0.0, "z": 0.0},
                {"x": 0.0, "y": 0.0, "z": 0.0},
            ],
        )
        self.assertEqual(app.robot.chassis.stop_count, 0)
        self.assertEqual(app.robot.gimbal.stop_count, 0)
        self.assertIsNone(app.current_action_group)

    def test_gimbal_release_sets_only_gimbal_velocity_to_zero(self) -> None:
        app = self.make_app()

        app.begin_command("gimbal", lambda: app.drive_gimbal(yaw=12.0))
        app._end_current_command()

        self.assertEqual(
            app.robot.gimbal.commands,
            [
                {"pitch_speed": 0.0, "yaw_speed": 12.0},
                {"pitch_speed": 0.0, "yaw_speed": 0.0},
            ],
        )
        self.assertEqual(app.robot.gimbal.stop_count, 0)
        self.assertEqual(app.robot.chassis.stop_count, 0)

    def test_turn_uses_official_drive_speed_with_same_press_release_behavior(self) -> None:
        app = self.make_app()

        app.begin_command(
            "chassis_turn",
            lambda: app.turn_chassis(-60.0),
        )
        app._end_current_command()

        self.assertEqual(
            app.robot.chassis.commands,
            [
                {"x": 0.0, "y": 0.0, "z": -60.0},
                {"x": 0.0, "y": 0.0, "z": 0.0},
            ],
        )
        self.assertEqual(app.robot.chassis.stop_count, 0)
        self.assertEqual(app.robot.gimbal.stop_count, 0)
        self.assertIsNone(app.current_action_group)

    def test_exit_lab_does_not_stop_host_bridge(self) -> None:
        app = self.make_app()
        bridge = app.bridge
        app.after = lambda _delay, callback: callback()
        app.lab_exiting = True
        app.program_running = True
        app.status_var = type("_Var", (), {"set": lambda self, value: None})()
        app.log = lambda _message: None

        app._exit_lab_worker()

        self.assertEqual(app.robot.exit_lab_count, 1)
        self.assertEqual(app.robot.stop_lab_bridge_count, 0)
        self.assertIs(app.bridge, bridge)


if __name__ == "__main__":
    unittest.main()
