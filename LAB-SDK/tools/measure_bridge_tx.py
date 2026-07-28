from __future__ import annotations

import socket
import sys
import time
from pathlib import Path


SDK_DIR = Path(__file__).resolve().parents[1]
if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))

from robomaster_lab_sdk.bridge import LabBridge  # noqa: E402


def main() -> int:
    control_port = 41923
    telemetry_port = 41924
    receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    receiver.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    receiver.bind(("127.0.0.1", control_port))
    receiver.settimeout(0.2)
    bridge = LabBridge(
        "127.0.0.1",
        control_port=control_port,
        telemetry_port=telemetry_port,
        listen_ip="127.0.0.1",
    )
    timestamps: list[float] = []
    try:
        bridge.start()
        bridge.drive_speed(x=0.1, y=0.0, z=0.0)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                receiver.recvfrom(4096)
            except socket.timeout:
                continue
            timestamps.append(time.monotonic())
    finally:
        bridge.close()
        receiver.close()
    elapsed = timestamps[-1] - timestamps[0] if len(timestamps) > 1 else 0.0
    hz = (len(timestamps) - 1) / elapsed if elapsed > 0.0 else 0.0
    print(f"packets={len(timestamps)} hz={hz:.2f}")
    return 0 if hz >= 49.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
