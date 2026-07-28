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

    def test_control_loop_does_not_call_blocking_telemetry_getters(self) -> None:
        self.assertNotIn("gimbal_ctrl.get_axis_angle", self.source)
        self.assertNotIn("chassis_ctrl.get_position_based_power_on", self.source)
        self.assertNotIn("chassis_ctrl.get_attitude", self.source)
        self.assertNotIn("chassis_ctrl.get_speed", self.source)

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
            "next_tick_time += CONTROL_PERIOD_SEC",
            self.source,
        )
        self.assertNotIn("time_module.sleep(wait_time)", self.source)

    def test_robot_bridge_uses_one_process_and_one_thread(self) -> None:
        self.assertNotIn("start_io_processes", self.source)
        self.assertNotIn("receiver_child_code", self.source)
        self.assertNotIn('Popen(["/data/python_files/bin/python"', self.source)
        self.assertNotIn('root_me("threading")', self.source)
        self.assertNotIn("Thread(", self.source)
        self.assertIn("rx.setblocking(False)", self.source)
        self.assertIn(
            "telemetry_values = read_telemetry_values(time_module)",
            self.source,
        )
        self.assertIn("tx.sendto(", self.source)

    def test_robot_receive_work_per_tick_is_bounded(self) -> None:
        self.assertIn("while receive_count < 1:", self.source)
        self.assertIn('state["pending_commands"].append(event_command)', self.source)
        self.assertIn('state["pending_commands"].pop(0)', self.source)
        self.assertIn("latest_motion = incoming", self.source)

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
