#!/usr/bin/env python3
"""Run the real Lab GUI against a robot and verify telemetry/control paths."""

from __future__ import annotations

import argparse
from collections import Counter
import multiprocessing as mp
from pathlib import Path
import sys
import time
import tkinter as tk


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from robomaster_s1_lab_app import LabApp  # noqa: E402


def find_button(widget: tk.Misc, text: str) -> tk.Misc:
    for child in widget.winfo_children():
        try:
            if child.cget("text") == text:
                return child
        except tk.TclError:
            pass
        try:
            return find_button(child, text)
        except LookupError:
            pass
    raise LookupError(text)


def numeric(sample: object, key: str) -> float | None:
    value = getattr(sample, "values", {}).get(key)
    return float(value) if isinstance(value, (int, float)) else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robot-ip", default="192.168.23.149")
    parser.add_argument("--appid", default="b6359877")
    parser.add_argument("--local-ip", default="0.0.0.0")
    parser.add_argument("--control-port", type=int, default=40923)
    parser.add_argument("--telemetry-port", type=int, default=40924)
    parser.add_argument("--duration", type=float, default=35.0)
    parser.add_argument("--speed", type=float, default=0.05)
    parser.add_argument("--gimbal-speed", type=float, default=0.05)
    parser.add_argument("--hold-ms", type=int, default=150)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    app = LabApp(args)
    app.program_var.set("robomaster_s1_lab_control_bridge.dsp")
    app.on_program_selected()
    app.speed_var.set(args.speed)
    app.gimbal_var.set(args.gimbal_speed)

    raw_samples: list[tuple[float, object]] = []
    gui_samples: list[tuple[float, object]] = []
    errors: list[str] = []
    bridge_started_at = 0.0
    forward_started_at = 0.0
    forward_stopped_at = 0.0
    gimbal_started_at = 0.0
    gimbal_stopped_at = 0.0
    closed = False

    original_on_telemetry = app.on_telemetry

    def measured_gui_update(value: object, formatted=None) -> None:  # noqa: ANN001
        gui_samples.append((time.monotonic(), value))
        original_on_telemetry(value, formatted)

    app.on_telemetry = measured_gui_update

    def fail(message: str) -> None:
        errors.append(message)
        finish()

    def finish() -> None:
        nonlocal closed
        if closed:
            return
        closed = True
        try:
            app.send_stop()
            app.send_gimbal_stop()
            app.update_idletasks()
        except Exception as exc:
            errors.append(f"stop failed: {exc}")
        app.after(400, close_app)

    def close_app() -> None:
        if app.robot is not None and app.robot.connected:
            try:
                app.robot.stop_lab_program()
            except Exception as exc:
                errors.append(f"program stop failed: {exc}")
            try:
                app.robot.exit_lab()
            except Exception as exc:
                errors.append(f"Lab exit failed: {exc}")
        try:
            app.stop_bridge()
        except Exception as exc:
            errors.append(f"bridge close failed: {exc}")
        try:
            app.on_close()
        except tk.TclError:
            pass

    def release_button(button: tk.Misc, kind: str) -> None:
        nonlocal forward_stopped_at, gimbal_stopped_at
        button.event_generate("<ButtonRelease-1>", x=5, y=5)
        if kind == "forward":
            forward_stopped_at = time.monotonic()
        else:
            gimbal_stopped_at = time.monotonic()

    def press_gimbal() -> None:
        nonlocal gimbal_started_at
        try:
            button = find_button(app, "Gimbal Right")
            gimbal_started_at = time.monotonic()
            button.event_generate("<ButtonPress-1>", x=5, y=5)
            app.after(args.hold_ms, lambda: release_button(button, "gimbal"))
        except Exception as exc:
            fail(f"gimbal GUI event failed: {exc}")

    def press_forward() -> None:
        nonlocal forward_started_at
        try:
            button = find_button(app, "Forward")
            forward_started_at = time.monotonic()
            button.event_generate("<ButtonPress-1>", x=5, y=5)
            app.after(args.hold_ms, lambda: release_button(button, "forward"))
            app.after(3000, press_gimbal)
        except Exception as exc:
            fail(f"forward GUI event failed: {exc}")

    def bridge_ready(deadline: float) -> None:
        nonlocal bridge_started_at
        if app.bridge is None or app.bridge.last_telemetry is None:
            if time.monotonic() >= deadline:
                fail("Start Bridge timed out")
                return
            app.after(100, lambda: bridge_ready(deadline))
            return
        try:
            app.bridge.on_telemetry(
                lambda value: raw_samples.append((time.monotonic(), value)),
            )
            bridge_started_at = time.monotonic()
            print(
                "GUI_BRIDGE_STARTED",
                f"workers={app.bridge.worker_pids}",
                f"video_reader_alive={bool(app.video_reader and app.video_reader.is_alive())}",
                flush=True,
            )
            app.after(3000, press_forward)
            app.after(int(args.duration * 1000), finish)
        except Exception as exc:
            fail(f"Start Bridge failed: {exc}")

    def start_bridge() -> None:
        try:
            app.start_bridge()
            app.after(100, lambda: bridge_ready(time.monotonic() + 10.0))
        except Exception as exc:
            fail(f"Start Bridge failed: {exc}")

    def wait_uploaded(deadline: float) -> None:
        if app.last_dsp_md5:
            print(
                "GUI_UPLOADED",
                f"md5={app.last_dsp_md5}",
                app.upload_status_var.get(),
                flush=True,
            )
            try:
                app.start_lab_program()
            except Exception as exc:
                fail(f"Start failed: {exc}")
                return
            app.after(100, lambda: wait_sdk_started(time.monotonic() + 10.0))
            return
        if app.status_var.get() == "Upload failed":
            fail("GUI upload failed")
            return
        if time.monotonic() >= deadline:
            fail("GUI upload timed out")
            return
        app.after(100, lambda: wait_uploaded(deadline))

    def wait_sdk_started(deadline: float) -> None:
        if app.status_var.get() == "Lab program started":
            print("GUI_LAB_SDK_STARTED", flush=True)
            start_bridge()
            return
        if app.status_var.get() == "Start failed":
            fail("LAB-SDK start failed")
            return
        if time.monotonic() >= deadline:
            fail("LAB-SDK start timed out")
            return
        app.after(100, lambda: wait_sdk_started(deadline))

    def enter_upload_start() -> None:
        try:
            # Stop any previously running Lab program before replacing it.
            app.stop_lab_program()
            print("GUI_PREVIOUS_PROGRAM_STOPPED", flush=True)
            app.enter_lab()
            print("GUI_ENTERED_LAB", flush=True)
            app.upload_program()
            app.after(100, lambda: wait_uploaded(time.monotonic() + 20.0))
        except Exception as exc:
            fail(f"Enter/Upload failed: {exc}")

    def wait_connected(deadline: float) -> None:
        if app.robot is not None and app.robot.connected:
            print("GUI_CONNECTED", flush=True)
            app.after(500, enter_upload_start)
            return
        if time.monotonic() >= deadline:
            fail("GUI connection timed out")
            return
        app.after(100, lambda: wait_connected(deadline))

    app.after(200, app.connect)
    app.after(300, lambda: wait_connected(time.monotonic() + 10.0))

    try:
        app.mainloop()
    finally:
        if not closed:
            try:
                app.send_stop()
                app.send_gimbal_stop()
                app.on_close()
            except Exception:
                pass

    def summarize(samples: list[tuple[float, object]]) -> tuple[float, int, int]:
        if len(samples) < 2:
            return 0.0, 0, 0
        elapsed = samples[-1][0] - samples[0][0]
        hz = (len(samples) - 1) / elapsed if elapsed > 0 else 0.0
        sequences = [int(getattr(sample, "sequence")) for _, sample in samples]
        gaps = sum(
            max(0, current - previous - 1)
            for previous, current in zip(sequences, sequences[1:])
            if current >= previous
        )
        backwards = sum(
            current <= previous
            for previous, current in zip(sequences, sequences[1:])
        )
        return hz, gaps, backwards

    raw_hz, raw_gaps, raw_backwards = summarize(raw_samples)
    gui_hz, gui_gaps, gui_backwards = summarize(gui_samples)
    field_counts = Counter(
        key
        for _, sample in raw_samples
        for key, value in getattr(sample, "values", {}).items()
        if value is not None
    )

    pre_forward = [
        numeric(sample, "vx")
        for timestamp, sample in raw_samples
        if bridge_started_at <= timestamp < forward_started_at
    ]
    during_forward = [
        numeric(sample, "vx")
        for timestamp, sample in raw_samples
        if forward_started_at <= timestamp <= forward_stopped_at + 0.5
    ]
    pre_gimbal = [
        numeric(sample, "gimbal_yaw")
        for timestamp, sample in raw_samples
        if forward_stopped_at < timestamp < gimbal_started_at
    ]
    after_gimbal = [
        numeric(sample, "gimbal_yaw")
        for timestamp, sample in raw_samples
        if gimbal_started_at <= timestamp <= gimbal_stopped_at + 1.0
    ]
    pre_forward = [value for value in pre_forward if value is not None]
    during_forward = [value for value in during_forward if value is not None]
    pre_gimbal = [value for value in pre_gimbal if value is not None]
    after_gimbal = [value for value in after_gimbal if value is not None]

    baseline_vx = sum(pre_forward) / len(pre_forward) if pre_forward else None
    peak_vx = (
        max(during_forward, key=lambda value: abs(value))
        if during_forward
        else None
    )
    gimbal_delta = (
        max(after_gimbal) - min(after_gimbal)
        if len(after_gimbal) >= 2
        else None
    )

    print(
        "RESULT",
        f"raw_packets={len(raw_samples)}",
        f"raw_hz={raw_hz:.2f}",
        f"raw_gaps={raw_gaps}",
        f"raw_nonincreasing={raw_backwards}",
        flush=True,
    )
    print(
        "RESULT",
        f"gui_updates={len(gui_samples)}",
        f"gui_hz={gui_hz:.2f}",
        f"gui_gaps={gui_gaps}",
        f"gui_nonincreasing={gui_backwards}",
        flush=True,
    )
    print("RESULT", f"field_counts={dict(field_counts)}", flush=True)
    received_command_sequences = [
        int(value)
        for _, sample in raw_samples
        if (value := getattr(sample, "values", {}).get("rx_command_seq")) is not None
    ]
    print(
        "RESULT",
        f"rx_command_seq_max={max(received_command_sequences, default=-1)}",
        flush=True,
    )
    print(
        "RESULT",
        f"baseline_vx={baseline_vx}",
        f"forward_peak_vx={peak_vx}",
        f"gimbal_yaw_delta={gimbal_delta}",
        flush=True,
    )
    for error in errors:
        print("ERROR", error, flush=True)

    telemetry_ok = raw_hz >= 45.0 and gui_hz >= 40.0
    fields_ok = all(field_counts[key] > 0 for key in ("vx", "gimbal_yaw"))
    command_path_ok = (
        forward_started_at > 0
        and forward_stopped_at > forward_started_at
        and gimbal_started_at > forward_stopped_at
        and gimbal_stopped_at > gimbal_started_at
    )
    chassis_motion_ok = (
        baseline_vx is not None
        and peak_vx is not None
        and abs(peak_vx - baseline_vx) >= 0.01
    )
    gimbal_motion_ok = gimbal_delta is not None and abs(gimbal_delta) >= 0.5
    ok = (
        not errors
        and telemetry_ok
        and fields_ok
        and command_path_ok
        and chassis_motion_ok
        and gimbal_motion_ok
    )
    print(f"VERDICT {'PASS' if ok else 'FAIL'}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())
