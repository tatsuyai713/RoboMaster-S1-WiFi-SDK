from __future__ import annotations

import inspect
import unittest

from robomaster import armor, battery, blaster, camera, chassis, gimbal, led, robot, sensor, vision


class OfficialApiContractTests(unittest.TestCase):
    def test_official_s1_component_methods_exist(self) -> None:
        required = {
            robot.Robot: {
                "initialize", "close", "reset", "reset_robot_mode",
                "set_robot_mode", "get_robot_mode", "get_version", "get_sn",
                "play_audio", "play_sound",
            },
            chassis.Chassis: {
                "stop", "stick_overlay", "drive_wheels", "drive_speed",
                "set_pwm_value", "set_pwm_freq", "move", "sub_position",
                "unsub_position", "sub_attitude", "unsub_attitude",
                "sub_status", "unsub_status", "sub_imu", "unsub_imu",
                "sub_mode", "unsub_mode", "sub_esc", "unsub_esc",
                "sub_velocity", "unsub_velocity",
            },
            gimbal.Gimbal: {
                "suspend", "resume", "drive_speed", "recenter", "move",
                "moveto", "sub_angle", "unsub_angle",
            },
            blaster.Blaster: {"fire", "set_led"},
            led.Led: {"set_led", "set_gimbal_led"},
            camera.EPCamera: {
                "start_video_stream", "stop_video_stream",
                "start_audio_stream", "stop_audio_stream", "read_audio_frame",
                "record_audio", "take_photo",
            },
            armor.Armor: {
                "sub_hit_event", "sub_ir_event", "unsub_hit_event",
                "unsub_ir_event", "set_hit_sensitivity",
            },
            battery.Battery: {"sub_battery_info", "unsub_battery_info"},
            sensor.DistanceSensor: {"sub_distance", "unsub_distance"},
            vision.Vision: {"reset", "sub_detect_info", "unsub_detect_info"},
        }
        for component, expected in required.items():
            missing = sorted(name for name in expected if not hasattr(component, name))
            self.assertEqual(missing, [], component.__qualname__)

    def test_core_component_public_method_sets_match_official_sdk(self) -> None:
        expected = {
            chassis.Chassis: {
                "stop", "stick_overlay", "drive_wheels", "drive_speed",
                "set_pwm_value", "set_pwm_freq", "move", "sub_position",
                "unsub_position", "sub_attitude", "unsub_attitude",
                "sub_status", "unsub_status", "sub_imu", "unsub_imu",
                "sub_mode", "unsub_mode", "sub_esc", "unsub_esc",
                "sub_velocity", "unsub_velocity",
            },
            gimbal.Gimbal: {
                "suspend", "resume", "drive_speed", "recenter", "move",
                "moveto", "sub_angle", "unsub_angle",
            },
            blaster.Blaster: {"fire", "set_led"},
            led.Led: {"set_led", "set_gimbal_led"},
            armor.Armor: {
                "sub_hit_event", "sub_ir_event", "unsub_hit_event",
                "unsub_ir_event", "set_hit_sensitivity", "comp2id", "id2comp",
            },
            battery.Battery: {"sub_battery_info", "unsub_battery_info"},
            sensor.DistanceSensor: {"sub_distance", "unsub_distance"},
            vision.Vision: {"reset", "sub_detect_info", "unsub_detect_info"},
        }
        for component, official_names in expected.items():
            actual = {
                name
                for name, member in inspect.getmembers(component)
                if not name.startswith("_") and callable(member)
            }
            self.assertEqual(actual, official_names, component.__qualname__)

    def test_robot_initialize_signature(self) -> None:
        self.assertEqual(
            str(inspect.signature(robot.Robot.initialize)),
            "(self, conn_type='ap', proto_type='udp', sn=None)",
        )

    def test_component_parameter_names_and_defaults(self) -> None:
        signatures = {
            chassis.Chassis.drive_speed: ("x", "y", "z", "timeout"),
            chassis.Chassis.drive_wheels: ("w1", "w2", "w3", "w4", "timeout"),
            chassis.Chassis.move: ("x", "y", "z", "xy_speed", "z_speed"),
            chassis.Chassis.sub_position: ("cs", "freq", "callback", "args", "kw"),
            gimbal.Gimbal.drive_speed: ("pitch_speed", "yaw_speed"),
            led.Led.set_gimbal_led: ("comp", "r", "g", "b", "led_list", "effect"),
            vision.Vision.sub_detect_info: ("name", "color", "callback", "args", "kw"),
        }
        for method, expected in signatures.items():
            actual = tuple(inspect.signature(method).parameters)[1:]
            self.assertEqual(actual, expected, method.__qualname__)

        self.assertFalse(
            hasattr(chassis.Chassis, "move_with_speed"),
            "move_with_speed is a Lab controller API, not a Host RoboMaster SDK API",
        )
        self.assertEqual(
            inspect.signature(gimbal.Gimbal.drive_speed).parameters["pitch_speed"].default,
            30.0,
        )
        self.assertEqual(
            inspect.signature(led.Led.set_led).parameters["r"].default,
            0,
        )

    def test_official_modules_are_importable(self) -> None:
        from robomaster import (  # noqa: F401
            action,
            ai_module,
            algo,
            armor,
            battery,
            blaster,
            camera,
            chassis,
            client,
            config,
            conn,
            dds,
            event,
            exceptions,
            flight,
            gimbal,
            gripper,
            led,
            media,
            module,
            protocol,
            robot,
            robotic_arm,
            sensor,
            servo,
            uart,
            util,
            version,
            vision,
        )


if __name__ == "__main__":
    unittest.main()
