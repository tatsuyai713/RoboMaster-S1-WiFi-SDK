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
            'state["session_id"] = incoming.get("session_id", 0)',
            self.source,
        )
        self.assertIn(
            '+ \',"session_id":\' + str(session_id)',
            self.source,
        )

    def test_scheduler_uses_deadlines_without_sleeping(self) -> None:
        self.assertIn(
            "next_send_time += TELEMETRY_PERIOD_SEC",
            self.source,
        )
        self.assertNotIn("time_module.sleep(wait_time)", self.source)

    def test_robot_bridge_uses_one_process_with_io_threads(self) -> None:
        self.assertNotIn("start_io_processes", self.source)
        self.assertNotIn("receiver_child_code", self.source)
        self.assertNotIn('Popen(["/data/python_files/bin/python"', self.source)
        self.assertIn('root_me("threading")', self.source)
        self.assertEqual(self.source.count("start_new_thread("), 2)
        self.assertIn("rx.setblocking(True)", self.source)
        self.assertIn(
            "telemetry_values = read_telemetry_values(time_module, state)",
            self.source,
        )
        self.assertIn("tx.sendto(", self.source)

    def test_robot_receive_drain_is_bounded_and_motion_is_latest_only(self) -> None:
        self.assertIn("while drain_count < 64:", self.source)
        self.assertIn('state["incoming_events"].append(event_command)', self.source)
        self.assertIn('state["incoming_events"].pop(0)', self.source)
        self.assertIn(
            'state["incoming_motion"] = (chassis_command, gimbal_command)',
            self.source,
        )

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
