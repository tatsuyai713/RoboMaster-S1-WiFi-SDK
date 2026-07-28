from __future__ import annotations

import argparse
import os
import unittest

import robomaster_s1_lab_app as lab_app


class LabGuiProcessTests(unittest.TestCase):
    @unittest.skipIf(
        lab_app.av is None or lab_app.Image is None,
        "PyAV and Pillow are required for the decoder process",
    )
    def test_video_decoder_runs_in_a_separate_process_and_stops(self) -> None:
        args = argparse.Namespace(
            robot_ip="",
            appid="b6359877",
            local_ip="0.0.0.0",
            control_port=40923,
            telemetry_port=40924,
            debug=False,
        )
        app = lab_app.LabApp(args)
        decoder = app.video_decoder
        try:
            app.withdraw()
            app.update()
            self.assertIsNotNone(decoder.pid)
            self.assertNotEqual(decoder.pid, os.getpid())
            self.assertTrue(decoder.is_alive())
        finally:
            app.on_close()
        self.assertFalse(decoder.is_alive())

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
            self.assertIsNone(app.pending_telemetry)
        finally:
            app.on_close()


if __name__ == "__main__":
    unittest.main()
