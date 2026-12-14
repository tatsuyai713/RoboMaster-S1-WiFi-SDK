from __future__ import annotations

import json
import os
import socket
import time
import unittest

from robomaster_lab_sdk.bridge import LabBridge, check_telemetry_port


def free_udp_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


class HostProcessBridgeTests(unittest.TestCase):
    def test_telemetry_check_detects_conflict_and_releases_probe(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(("127.0.0.1", 0))
            port = receiver.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError, f"Telemetry UDP 127.0.0.1:{port}"):
                check_telemetry_port(port, "127.0.0.1")
        check_telemetry_port(port, "127.0.0.1")
        check_telemetry_port(port, "127.0.0.1")

    def test_tx_and_rx_use_separate_processes_and_command_is_sent_once(self) -> None:
        control_receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        control_receiver.bind(("127.0.0.1", 0))
        control_receiver.settimeout(0.1)
        control_port = int(control_receiver.getsockname()[1])
        telemetry_port = free_udp_port()
        bridge = LabBridge(
            robot_ip="127.0.0.1",
            control_port=control_port,
            telemetry_port=telemetry_port,
            listen_ip="127.0.0.1",
        )
        tx_process = None
        rx_process = None
        try:
            bridge.start()
            tx_process = bridge._tx_process
            rx_process = bridge._rx_process
            self.assertIsNotNone(tx_process)
            self.assertIsNotNone(rx_process)
            self.assertNotEqual(tx_process.pid, os.getpid())
            self.assertNotEqual(rx_process.pid, os.getpid())
            self.assertNotEqual(tx_process.pid, rx_process.pid)
            self.assertTrue(tx_process.is_alive())
            self.assertTrue(rx_process.is_alive())

            self.assertTrue(bridge.drive_speed(0.0, 0.0, 0.0))
            deadline = time.monotonic() + 0.5
            state_packets = 0
            while time.monotonic() < deadline:
                try:
                    payload, _addr = control_receiver.recvfrom(4096)
                except socket.timeout:
                    continue
                values = json.loads(payload.decode("utf-8"))
                if all(name in values for name in ("x", "y", "z")):
                    state_packets += 1
            self.assertEqual(state_packets, 1)
        finally:
            bridge.close()
            control_receiver.close()

        self.assertIsNotNone(tx_process)
        self.assertIsNotNone(rx_process)
        self.assertFalse(tx_process.is_alive())
        self.assertFalse(rx_process.is_alive())

    def test_rx_process_dispatches_50_hz_without_stale_backlog(self) -> None:
        control_port = free_udp_port()
        telemetry_port = free_udp_port()
        bridge = LabBridge(
            robot_ip="127.0.0.1",
            control_port=control_port,
            telemetry_port=telemetry_port,
            listen_ip="127.0.0.1",
        )
        received = []
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        bridge.on_telemetry(
            lambda telemetry: received.append(
                (telemetry.sequence, time.monotonic())
            )
        )
        try:
            bridge.start()
            start = time.monotonic()
            for sequence in range(250):
                deadline = start + sequence * 0.02
                wait_time = deadline - time.monotonic()
                if wait_time > 0:
                    time.sleep(wait_time)
                sender.sendto(
                    json.dumps(
                        {
                            "type": "telemetry",
                            "sequence": sequence,
                            "time_ms": sequence * 20,
                            "x": float(sequence),
                        },
                        separators=(",", ":"),
                    ).encode("utf-8"),
                    ("127.0.0.1", telemetry_port),
                )
            deadline = time.monotonic() + 1.0
            while (
                (not received or received[-1][0] != 249)
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)
        finally:
            bridge.close()
            sender.close()

        self.assertGreaterEqual(len(received), 230)
        self.assertEqual(received[-1][0], 249)
        self.assertEqual(
            [sequence for sequence, _timestamp in received],
            sorted(sequence for sequence, _timestamp in received),
        )


if __name__ == "__main__":
    unittest.main()
