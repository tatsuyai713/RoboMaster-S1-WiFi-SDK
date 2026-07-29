from __future__ import annotations

import inspect
import queue
import unittest

from robomaster import armor, battery, blaster, camera, chassis, gimbal, led, robot, sensor, vision
from robomaster_lab_sdk.camera import Camera as LabCamera
from robomaster_lab_sdk.camera import _H264Decoder
from robomaster_lab_sdk.base.camera import Camera as BaseCamera
from robomaster_lab_sdk.base import protocol as base_protocol


class _VideoFrame:
    def to_ndarray(self, format):  # noqa: A002, ANN001
        return ("decoded", format)


class _Settings:
    def __init__(self) -> None:
        self.actions = []

    def send_named_action(self, action) -> None:  # noqa: ANN001
        self.actions.append(action)


class _CameraRobot:
    def __init__(self) -> None:
        self.settings = _Settings()
        self.duss = []

    def on(self, _event, _callback) -> None:  # noqa: ANN001
        return None

    def send_duss(self, *args) -> None:  # noqa: ANN002
        self.duss.append(args)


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
                "read_video_frame", "read_cv2_image",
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

    def test_camera_read_cv2_image_uses_decoded_frame_queue(self) -> None:
        camera_object = object.__new__(LabCamera)
        camera_object._decoded_frames = queue.Queue(maxsize=4)
        camera_object._decoded_frames.put_nowait(_VideoFrame())

        self.assertEqual(
            camera_object.read_cv2_image(timeout=0.0, strategy="newest"),
            ("decoded", "bgr24"),
        )

    def test_h264_decoder_waits_for_sps_and_pps(self) -> None:
        self.assertIsNone(
            _H264Decoder._find_parameter_set_start(
                b"\x00\x00\x00\x01\x65\x01\x02"
            )
        )
        stream = (
            b"discard"
            b"\x00\x00\x00\x01\x67\x64\x00\x1f"
            b"\x00\x00\x00\x01\x68\xee\x3c\x80"
            b"\x00\x00\x00\x01\x65\x88"
        )
        self.assertEqual(_H264Decoder._find_parameter_set_start(stream), 7)

    def test_camera_uses_official_stream_control_sequence(self) -> None:
        fake_robot = _CameraRobot()
        camera_object = BaseCamera(fake_robot)

        self.assertTrue(
            camera_object.start_video_stream(display=False, resolution="720p")
        )
        self.assertEqual(
            fake_robot.duss,
            [
                (0x02, 0x01, 0x40, 0x3F, 0xD2, b"\x01\x01\x00"),
                (0x02, 0x01, 0x40, 0x3F, 0xD2, b"\x02\x01\x00"),
            ],
        )

        self.assertTrue(camera_object.stop_video_stream())
        self.assertEqual(
            fake_robot.duss[-2:],
            [
                (0x02, 0x01, 0x40, 0x3F, 0xD2, b"\x02\x00\x00"),
                (0x02, 0x01, 0x40, 0x3F, 0xD2, b"\x01\x00\x00"),
            ],
        )

    def test_video_fragment_filter_accepts_only_video_channel(self) -> None:
        video = bytearray(40)
        video[0] = 0xC0
        video[2:4] = b"\x7f\x70"
        video[6] = 0x02
        non_video = bytearray(video)
        non_video[6] = 0x03
        final_fragment = bytearray(video)
        final_fragment[0] = 0x51

        self.assertTrue(base_protocol.looks_like_video_fragment(bytes(video)))
        self.assertTrue(
            base_protocol.looks_like_video_fragment(bytes(final_fragment))
        )
        self.assertFalse(
            base_protocol.looks_like_video_fragment(bytes(non_video))
        )

    def test_video_fragment_filter_rejects_zero_outer_header(self) -> None:
        packet = bytearray(40)
        packet[0] = 0xC0
        packet[2:4] = b"\x00\x00"
        packet[6] = 0x02

        self.assertFalse(base_protocol.looks_like_video_fragment(bytes(packet)))


if __name__ == "__main__":
    unittest.main()
