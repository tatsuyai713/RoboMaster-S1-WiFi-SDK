from __future__ import annotations

import argparse
import inspect
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import robomaster_s1_lab_app as lab_app


class LabGuiProcessTests(unittest.TestCase):
    def test_register_uses_selected_file_and_does_not_recreate_deleted_files(self):
        app = lab_app.LabApp(argparse.Namespace(
            robot_ip="", appid="b6359877", local_ip="0.0.0.0",
            control_port=40923, telemetry_port=42024, debug=False,
        ))
        app.withdraw()
        self.addCleanup(app.on_close)
        app.robot = Mock(is_initialized=True, robot_ip="192.0.2.1")
        app.robot.upload_python_project.return_value = "ab" * 16
        with TemporaryDirectory() as folder, patch.object(lab_app.messagebox, "askyesno", return_value=True):
            app.projects = lab_app.ProjectStore(Path(folder))
            app.refresh_programs()
            self.assertEqual(app.program_var.get(), "")
            for name in ("LabBridge", "Other"):
                app.projects.save(name, f"print('{name}')")
            app.refresh_programs()
            for name in ("Other", "LabBridge"):
                app.program_var.set(name + ".dsp")
                with patch.object(lab_app.threading, "Thread") as worker:
                    app.register_program()
                    args = worker.call_args.kwargs
                args["target"](*args["args"])
                app.update()
                app.robot.upload_python_project.assert_called_with(app.projects.load(name), autonomous=True)
                app.delete_project()
            self.assertEqual(app.projects.names(), [])
            self.assertEqual(app.program_var.get(), "")
            app.robot.register_autonomous_bridge.assert_not_called()

    def test_gui_uses_latest_telemetry_cache_without_formatter_process(self) -> None:
        args = argparse.Namespace(
            robot_ip="",
            appid="b6359877",
            local_ip="0.0.0.0",
            control_port=40923,
            telemetry_port=40924,
            debug=False,
        )
        app = lab_app.LabApp(args)
        try:
            app.withdraw()
            app.update()
            self.assertFalse(hasattr(app, "telemetry_formatter"))
            self.assertFalse(hasattr(app, "video_decoder"))
            self.assertIsNone(app.pending_telemetry)
        finally:
            app.on_close()

    def test_gui_does_not_overwrite_lab_telemetry_with_base_odometry(self) -> None:
        source = inspect.getsource(lab_app.LabApp)
        self.assertNotIn('base.on("odometry"', source)
        self.assertNotIn("direct_telemetry_cache", source)
        self.assertNotIn("queue_odometry", source)

    def test_gui_uses_raw_packets_for_actual_receive_rate(self) -> None:
        source = inspect.getsource(lab_app.LabApp)
        self.assertIn(
            "bridge.on_telemetry(self.queue_packet_telemetry)",
            source,
        )
        self.assertIn('"rx_hz"', source)
        self.assertIn('"robot_seq"', source)
        self.assertIn("lab_robot.chassis.sub_position(", source)
        self.assertIn("lab_robot.chassis.sub_velocity(", source)
        self.assertIn("lab_robot.chassis.sub_attitude(", source)
        self.assertIn("lab_robot.gimbal.sub_angle(", source)

    def test_follow_mode_is_official_gimbal_follows_chassis_mode(self) -> None:
        source = inspect.getsource(lab_app.LabApp)
        self.assertIn('text="Gimbal follows chassis"', source)
        self.assertIn('value="gimbal_follow"', source)

    def test_gui_uses_official_camera_stream_api(self) -> None:
        source = inspect.getsource(lab_app.LabApp)
        self.assertNotIn('lab_robot.on("video"', source)
        self.assertNotIn("on_h264", source)
        self.assertIn("lab_robot.camera.start_video_stream(", source)
        self.assertIn("lab_robot.camera.read_video_frame(", source)
        self.assertIn("self.robot.camera.stop_video_stream()", source)

    def test_official_subscription_callbacks_build_one_gui_sample(self) -> None:
        app = object.__new__(lab_app.LabApp)
        app.telemetry_lock = threading.Lock()
        app.telemetry_values = {}
        app.telemetry_sequence = 0
        app.pending_telemetry = None

        app.queue_position((1.0, 2.0, None))
        app.queue_velocity((None, None, None, 0.3, 0.4, None))
        app.queue_attitude((5.0, None, None))
        app.queue_gimbal_angle((6.0, 7.0, None, None))

        sequence, _timestamp_ms, values = app.pending_telemetry
        self.assertEqual(sequence, 1)
        self.assertEqual(
            values,
            {
                "x": 1.0,
                "y": 2.0,
                "vx": 0.3,
                "vy": 0.4,
                "yaw": 5.0,
                "gimbal_pitch": 6.0,
                "gimbal_yaw": 7.0,
            },
        )

    def test_raw_packet_callback_reports_robot_sequence_and_rx_hz(self) -> None:
        app = object.__new__(lab_app.LabApp)
        app.telemetry_lock = threading.Lock()
        app.telemetry_values = {}
        app.telemetry_packet_times = lab_app.deque(maxlen=200)
        app.pending_telemetry = None

        for sequence in range(3):
            app.queue_packet_telemetry(
                SimpleNamespace(
                    sequence=sequence,
                    timestamp_ms=sequence * 20,
                    values={"x": float(sequence)},
                )
            )

        sequence, timestamp_ms, values = app.pending_telemetry
        self.assertEqual(sequence, 2)
        self.assertEqual(timestamp_ms, 40)
        self.assertEqual(values["robot_seq"], 2)
        self.assertGreater(values["rx_hz"], 0.0)


if __name__ == "__main__":
    unittest.main()
