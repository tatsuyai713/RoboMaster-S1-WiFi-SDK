from __future__ import annotations

import ast
import unittest

from robomaster_lab_sdk.config import LabSdkConfig
from robomaster_lab_sdk.program import (
    build_lab_bridge_dsp,
    render_bridge_payload_python,
    render_bridge_python,
)


class LabBridgeTemplateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = render_bridge_payload_python(
            LabSdkConfig(control_period_sec=0.02, telemetry_period_sec=0.04)
        )
        self.loader = render_bridge_python(
            LabSdkConfig(control_period_sec=0.02, telemetry_period_sec=0.04)
        )
        self.tree = ast.parse(self.source)

    def test_rendered_source_compiles_and_has_no_placeholders(self) -> None:
        compile(self.source, "lab_control_bridge.py", "exec")
        ast.parse(self.source, feature_version=(3, 6))
        self.assertNotIn("__COMMAND_PORT__", self.source)
        self.assertNotIn("__TELEMETRY_PERIOD_SEC__", self.source)
        compile(self.loader, "lab_control_bridge.py", "exec")
        ast.parse(self.loader, feature_version=(3, 6))

    def test_generated_bridge_preserves_verified_dsp_identity(self) -> None:
        _dsp, identity = build_lab_bridge_dsp()
        self.assertEqual(
            identity.guid,
            "00e1375a496c4f938ae2736ec06dfb96",
        )
        self.assertEqual(identity.sign, "aac5e619cd893cde")

    def test_command_thread_does_not_call_telemetry_getters(self) -> None:
        function = self.source.split("def control_commands", 1)[1].split(
            "def send_telemetry", 1
        )[0]
        self.assertNotIn("gimbal_ctrl.get_axis_angle", function)
        self.assertNotIn("chassis_ctrl.get_position_based_power_on", function)
        self.assertNotIn("chassis_ctrl.get_attitude", function)
        self.assertNotIn("chassis_ctrl.get_speed", function)

    def test_telemetry_echoes_the_active_host_session(self) -> None:
        self.assertIn(
            'state["target"] = (source[0], TELEMETRY_PORT)',
            self.source,
        )
        self.assertIn(
            'state["session_id"] = incoming.get("session_id", 0)',
            self.source,
        )
        self.assertIn(
            '\',"session_id":\', str(session_id)',
            self.source,
        )

    def test_telemetry_has_no_robot_side_diagnostics(self) -> None:
        self.assertNotIn('"profile_', self.source)
        for key in (
            "read_x_ms",
            "read_y_ms",
            "read_yaw_ms",
            "read_gimbal_yaw_ms",
            "read_gimbal_pitch_ms",
            "sample_total_ms",
            "telemetry_loop_ms",
            "telemetry_timeout_ms",
            "telemetry_build_ms",
            "telemetry_send_ms",
            "telemetry_packet_bytes",
            "main_loops",
            "main_stage",
            "rx_packets",
        ):
            self.assertNotIn(key, self.source)

    def test_scheduler_uses_deadlines_with_native_select_wait(self) -> None:
        self.assertIn(
            "next_send_time += TELEMETRY_PERIOD_SEC",
            self.source,
        )
        self.assertIn(
            "select_module.select([], [], [], wait_time)",
            self.source,
        )
        telemetry_sender = self.source.split("def send_telemetry", 1)[1].split(
            "def start", 1
        )[0]
        self.assertNotIn("time_module.sleep(", telemetry_sender)

    def test_robot_bridge_samples_every_field_in_the_telemetry_loop(self) -> None:
        self.assertNotIn("start_io_processes", self.source)
        self.assertNotIn("receiver_child_code", self.source)
        self.assertNotIn('Popen(["/data/python_files/bin/python"', self.source)
        self.assertIn('root_me("threading")', self.source)
        self.assertEqual(self.source.count("start_new_thread("), 3)
        self.assertIn("rx.setblocking(True)", self.source)
        self.assertIn(
            "values = read_telemetry_values(state, sample_time)",
            self.source,
        )
        self.assertIn("tx.sendto(", self.source)
        telemetry_sender = self.source.split("def send_telemetry", 1)[1].split(
            "def start", 1
        )[0]
        self.assertNotIn(
            "read_telemetry_values(state, sample_time)",
            telemetry_sender,
        )
        self.assertIn(
            'telemetry_values = state["telemetry_values"].copy()',
            telemetry_sender,
        )
        telemetry_reader = self.source.split("def read_telemetry_values", 1)[1].split(
            "def build_telemetry_text", 1
        )[0]
        self.assertEqual(
            telemetry_reader.count("chassis_ctrl.get_position_based_power_on"),
            2,
        )
        self.assertEqual(telemetry_reader.count("chassis_ctrl.get_attitude"), 1)
        self.assertEqual(telemetry_reader.count("gimbal_ctrl.get_axis_angle"), 2)
        self.assertNotIn("sample_telemetry_value", self.source)

    def test_motion_commands_follow_persistent_lab_api_semantics(self) -> None:
        self.assertNotIn("COMMAND_HOLD_SEC", self.source)
        self.assertNotIn("def service_motion_timeout", self.source)
        self.assertNotIn("COMMAND_DECAY_SEC", self.source)
        self.assertNotIn("COMMAND_DECAY_PER_TICK", self.source)
        self.assertNotIn("def decay_value", self.source)
        self.assertNotIn("def decay_scale", self.source)
        self.assertIn("chassis_ctrl.move_with_speed", self.source)
        self.assertIn("gimbal_ctrl.rotate_with_speed", self.source)
        self.assertIn('"clockwise": "clockwise"', self.source)
        self.assertIn('"anticlockwise": "anticlockwise"', self.source)
        self.assertIn("return safe_call(chassis_ctrl.stop)", self.source)
        self.assertIn("return safe_call(gimbal_ctrl.stop)", self.source)
        self.assertIn(
            "safe_call(chassis_ctrl.set_follow_gimbal_offset, 0)",
            self.source,
        )
        self.assertIn(
            "safe_call(gimbal_ctrl.set_follow_chassis_offset, 0)",
            self.source,
        )
        self.assertNotIn('"clockwise": "chassis_clockwise"', self.source)
        self.assertNotIn("safe_call(chassis_ctrl.rotate_with_speed", self.source)
        self.assertIn(
            "speed_ok = safe_call(chassis_ctrl.set_rotate_speed",
            self.source,
        )
        self.assertIn(
            "rotate_ok = safe_call(chassis_ctrl.rotate",
            self.source,
        )

    def test_generic_calls_use_official_lab_argument_shapes(self) -> None:
        self.assertIn(
            "chassis_ctrl.move_degree_with_speed,\n                number(params, \"speed\", 0),",
            self.source,
        )
        self.assertIn(
            'controller_call("ir_distance_sensor_ctrl", "enable_measure", int(number(params, "sensor_id", 1)))',
            self.source,
        )
        self.assertIn(
            "safe_call(ir_blaster_ctrl.fire_once)",
            self.source,
        )
        self.assertIn("safe_call(led_ctrl.gun_led_on)", self.source)
        self.assertIn("safe_call(led_ctrl.gun_led_off)", self.source)
        self.assertIn("safe_call(led_ctrl.gun_on)", self.source)
        self.assertIn("safe_call(led_ctrl.gun_off)", self.source)
        self.assertIn("BLASTER_LED_DURATION_SEC = 0.5", self.source)
        self.assertIn("TELEMETRY_SAMPLE_PERIOD_SEC = 0.02", self.source)
        self.assertIn("def service_blaster_led", self.source)
        self.assertIn("service_blaster_led(state, sample_time)", self.source)
        self.assertIn(
            "time_module.sleep(TELEMETRY_SAMPLE_PERIOD_SEC)",
            self.source,
        )
        self.assertIn("vision_detection_value(", self.source)
        self.assertIn("vision_color_value(", self.source)
        self.assertIn("sound_detection_value(", self.source)
        self.assertIn("exposure_value(", self.source)

    def test_robot_receive_queue_keeps_events_and_coalesces_motion(self) -> None:
        self.assertIn("while drain_count < 64:", self.source)
        self.assertIn('state["incoming_commands"].append(incoming)', self.source)
        self.assertIn('state["latest_motion_command"] = incoming', self.source)
        self.assertIn("latest.update(incoming)", self.source)
        self.assertIn(
            'command = state["incoming_commands"][command_head]',
            self.source,
        )
        self.assertIn(
            'command = state["latest_motion_command"]',
            self.source,
        )
        self.assertNotIn('state["incoming_commands"].pop(0)', self.source)
        self.assertNotIn('state["incoming_motion"]', self.source)
        self.assertNotIn('state["incoming_events"]', self.source)

    def test_telemetry_getters_have_no_artificial_delay(self) -> None:
        function = self.source.split("def read_telemetry_values", 1)[1].split(
            "def build_telemetry_text", 1
        )[0]
        self.assertNotIn("time_module.sleep", function)

    def test_twister_incompatible_constructs_are_absent(self) -> None:
        self.assertNotIn("global _time,", self.source)
        self.assertNotIn("_subprocess", self.source)
        self.assertNotIn("-epsilon < value < epsilon", self.source)
        self.assertNotIn("receiver_child_code", self.source)


if __name__ == "__main__":
    unittest.main()
