#!/usr/bin/env python3
"""Measure real-robot telemetry through the public LAB-SDK API only."""

from __future__ import annotations

import argparse
import multiprocessing as mp
from pathlib import Path
import sys
import time


SDK_ROOT = Path(__file__).resolve().parents[1]
if str(SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(SDK_ROOT))

from robomaster import robot  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robot-ip", default="192.168.23.149")
    parser.add_argument("--appid", default="b6359877")
    parser.add_argument("--duration", type=float, default=30.0)
    args = parser.parse_args()

    samples: list[tuple[float, int]] = []
    ep_robot = robot.Robot(
        robot_ip=args.robot_ip,
        appid=args.appid,
    )
    ep_robot.on(
        "telemetry",
        lambda value: samples.append(
            (time.monotonic(), int(value.sequence))
        ),
    )
    try:
        ep_robot.initialize(conn_type="sta")
        print(
            "SDK_STARTED",
            f"workers={ep_robot.bridge.worker_pids}",
            flush=True,
        )
        deadline = time.monotonic() + args.duration
        while time.monotonic() < deadline:
            time.sleep(0.1)
    finally:
        try:
            ep_robot.chassis.stop()
            ep_robot.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
            time.sleep(0.2)
        finally:
            ep_robot.close()

    if len(samples) < 2:
        print(f"SDK_RESULT packets={len(samples)} hz=0.00")
        return 1
    elapsed = samples[-1][0] - samples[0][0]
    hz = (len(samples) - 1) / elapsed
    gaps = sum(
        max(0, current - previous - 1)
        for (_, previous), (_, current) in zip(samples, samples[1:])
        if current >= previous
    )
    nonincreasing = sum(
        current <= previous
        for (_, previous), (_, current) in zip(samples, samples[1:])
    )
    print(
        "SDK_RESULT",
        f"packets={len(samples)}",
        f"elapsed={elapsed:.3f}",
        f"hz={hz:.2f}",
        f"gaps={gaps}",
        f"nonincreasing={nonincreasing}",
        f"first={samples[0][1]}",
        f"last={samples[-1][1]}",
        flush=True,
    )
    return 0 if hz >= 45.0 else 1


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())
