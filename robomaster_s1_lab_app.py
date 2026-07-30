#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

APP_DIR = Path(__file__).resolve().parent

# Select the RoboMaster SDK implementation used by this app.
# Official SDK:
# SELECTED_SDK_DIR = Path(r"C:\path\to\dji-sdk\RoboMaster-SDK\src")
# This repository's Wi-Fi SDK:
# SELECTED_SDK_DIR = APP_DIR / "SDK"
# Lab-mode SDK:
SELECTED_SDK_DIR = APP_DIR / "LAB-SDK"

selected_sdk_path = str(SELECTED_SDK_DIR)
sys.path = [path for path in sys.path if path != selected_sdk_path]
sys.path.insert(0, selected_sdk_path)

from robomaster import blaster, robot  # noqa: E402
from robomaster_lab_sdk import gui as lab_gui  # noqa: E402

try:
    from PIL import Image, ImageTk
except ImportError:  # pragma: no cover - optional GUI image display
    Image = None
    ImageTk = None

LAB_DIR = APP_DIR / "lab"
DEFAULT_DSP_NAME = lab_gui.DEFAULT_DSP_NAME
MAX_UI_CHASSIS_YAW_SPEED = 120.0
MAX_UI_GIMBAL_SPEED = 120.0


class LabApp(tk.Tk):
    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__()
        self.title("RoboMaster S1 Lab Bridge")
        self.geometry("1120x760")
        self.args = args
        self.robot: robot.Robot | None = None
        self.bridge: lab_gui.LabBridge | None = None
        self.telemetry_job: str | None = None
        self.video_job: str | None = None
        self.closing = False
        self.connecting = False
        self.program_starting = False
        self.program_running = False
        self.lab_exiting = False
        self.bridge_starting = False
        self.current_action_group: str | None = None
        self.telemetry_lock = threading.Lock()
        self.telemetry_values: dict[str, float | None] = {}
        self.telemetry_sequence = 0
        self.pending_telemetry = None
        self.telemetry_packet_times = deque(maxlen=200)
        self.last_dsp_md5: str | None = None
        self.last_lab_guid: str | None = None
        self.last_lab_sign: str | None = None
        self.last_lab_guid_marker: int | None = None
        self.video_stop = threading.Event()
        self.video_frames: queue.Queue = queue.Queue(maxsize=1)
        self.video_reader: threading.Thread | None = None
        self.video_error_reported = False
        self.video_photo = None

        self.robot_ip_var = tk.StringVar(value=args.robot_ip)
        self.appid_var = tk.StringVar(value=args.appid)
        self.local_ip_var = tk.StringVar(value=args.local_ip)
        self.control_port_var = tk.IntVar(value=args.control_port)
        self.telemetry_port_var = tk.IntVar(value=args.telemetry_port)
        self.status_var = tk.StringVar(value="Idle")
        self.upload_status_var = tk.StringVar(value="File: not uploaded")
        self.video_size_var = tk.StringVar(value="Stream -")
        self.debug_var = tk.BooleanVar(value=args.debug)
        self.speed_var = tk.DoubleVar(value=0.35)
        self.yaw_var = tk.DoubleVar(value=0.35)
        self.gimbal_var = tk.DoubleVar(value=0.40)
        self.robot_mode_var = tk.StringVar(value="free")
        self.program_var = tk.StringVar(value="")

        self.telemetry_vars = {
            "seq": tk.StringVar(value="-"),
            "robot_seq": tk.StringVar(value="-"),
            "rx_hz": tk.StringVar(value="-"),
            "time_ms": tk.StringVar(value="-"),
            "x": tk.StringVar(value="-"),
            "y": tk.StringVar(value="-"),
            "yaw": tk.StringVar(value="-"),
            "vx": tk.StringVar(value="-"),
            "vy": tk.StringVar(value="-"),
            "gimbal_pitch": tk.StringVar(value="-"),
            "gimbal_yaw": tk.StringVar(value="-"),
            "rx_command_seq": tk.StringVar(value="-"),
        }

        self._build_ui()
        self.bind_all("<ButtonRelease-1>", self._end_current_command, add="+")
        self.video_job = self.after(15, self._poll_video)
        self.telemetry_job = self.after(5, self._poll_telemetry)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        top = ttk.LabelFrame(self, text="Lab Bridge", padding=8)
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="Robot IP").grid(row=0, column=0, sticky="w")
        self.robot_ip_combo = ttk.Combobox(top, textvariable=self.robot_ip_var, width=18, values=(), state="normal")
        self.robot_ip_combo.grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(top, text="Search", command=self.search_robot).grid(row=0, column=2, padx=3)
        ttk.Label(top, text="AppID").grid(row=0, column=3, sticky="e")
        ttk.Entry(top, textvariable=self.appid_var, width=10).grid(row=0, column=4, sticky="w", padx=4)

        ttk.Label(top, text="Control UDP").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(top, from_=1024, to=65535, textvariable=self.control_port_var, width=8).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(top, text="Telemetry UDP").grid(row=1, column=2, sticky="e")
        ttk.Spinbox(top, from_=1024, to=65535, textvariable=self.telemetry_port_var, width=8).grid(row=1, column=3, sticky="w", padx=4)
        ttk.Label(top, text="Local IP").grid(row=1, column=4, sticky="e")
        ttk.Entry(top, textvariable=self.local_ip_var, width=10).grid(row=1, column=5, sticky="w", padx=4)
        ttk.Checkbutton(top, text="Debug", variable=self.debug_var).grid(row=1, column=6, padx=4)

        ttk.Label(top, text="Program").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.program_combo = ttk.Combobox(
            top,
            textvariable=self.program_var,
            values=(),
            state="readonly",
            width=22,
        )
        self.program_combo.grid(row=2, column=1, columnspan=2, sticky="ew", padx=4, pady=(6, 0))
        self.program_combo.bind("<<ComboboxSelected>>", self.on_program_selected)
        ttk.Button(top, text="Refresh", command=self.refresh_programs).grid(row=2, column=3, sticky="ew", padx=3, pady=(6, 0))

        ttk.Button(top, text="Connect", command=self.connect).grid(row=3, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(top, text="Disconnect", command=self.disconnect).grid(row=3, column=1, sticky="ew", padx=3, pady=(6, 0))
        ttk.Button(top, text="Enter Lab", command=self.enter_lab).grid(row=3, column=2, sticky="ew", padx=3, pady=(6, 0))
        ttk.Button(top, text="Upload", command=self.upload_program).grid(row=3, column=3, sticky="ew", padx=3, pady=(6, 0))
        ttk.Button(top, text="Start", command=self.start_lab_program).grid(row=3, column=4, sticky="ew", padx=3, pady=(6, 0))
        ttk.Button(top, text="Stop Program", command=self.stop_lab_program).grid(row=3, column=5, sticky="ew", padx=3, pady=(6, 0))
        ttk.Button(top, text="Exit Lab", command=self.exit_lab).grid(row=3, column=6, sticky="ew", padx=3, pady=(6, 0))
        ttk.Button(top, text="Start Bridge", command=self.start_bridge).grid(row=4, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(top, text="Stop Bridge", command=self.stop_bridge).grid(row=4, column=1, sticky="ew", padx=3, pady=(6, 0))
        ttk.Label(top, textvariable=self.upload_status_var).grid(row=4, column=2, columnspan=5, sticky="ew", padx=6, pady=(6, 0))

        ttk.Label(top, textvariable=self.status_var).grid(row=5, column=0, columnspan=7, sticky="ew", pady=(6, 0))

        hint = ttk.Label(
            self,
            text=(
                "Steps: 1) Search or enter Robot IP  2) Connect  "
                "3) Enter Lab  4) select lab/*.dsp  5) Upload  "
                "6) Start  7) Start Bridge."
            ),
            foreground="#555555",
        )
        hint.grid(row=1, column=0, sticky="ew", padx=10)

        main = ttk.Frame(self, padding=8)
        main.grid(row=2, column=0, sticky="nsew")
        main.columnconfigure(1, weight=1)
        main.columnconfigure(2, weight=2)
        main.rowconfigure(0, weight=1)

        controls = self._build_control_panel(main)
        controls.grid(row=0, column=0, sticky="nsw", padx=(0, 8))

        telemetry = self._build_telemetry_panel(main)
        telemetry.grid(row=0, column=1, sticky="nsew")

        video = self._build_video_panel(main)
        video.grid(row=0, column=2, sticky="nsew", padx=(8, 0))

        log_panel = ttk.LabelFrame(self, text="Log", padding=8)
        log_panel.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 8))
        log_panel.columnconfigure(0, weight=1)
        self.log_text = tk.Text(log_panel, height=8)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.refresh_programs()

    def refresh_programs(self) -> None:
        LAB_DIR.mkdir(exist_ok=True)
        dsp_names = sorted(path.name for path in LAB_DIR.glob("*.dsp"))
        values = tuple(dsp_names)
        self.program_combo.configure(values=values)
        current = self.program_var.get()
        if current in values:
            return
        if DEFAULT_DSP_NAME in dsp_names:
            self.program_var.set(DEFAULT_DSP_NAME)
        elif dsp_names:
            self.program_var.set(dsp_names[0])
        else:
            self.program_var.set("")

    def on_program_selected(self, _event=None) -> None:  # noqa: ANN001
        self.last_dsp_md5 = None
        self.last_lab_guid = None
        self.last_lab_sign = None
        self.last_lab_guid_marker = None
        self.upload_status_var.set(f"File: {self.program_var.get()} not uploaded")
        self.status_var.set("Program changed. Upload before Start.")

    def _build_control_panel(self, parent: ttk.Frame) -> ttk.LabelFrame:
        panel = ttk.LabelFrame(parent, text="Operation", padding=8)
        for col in range(3):
            panel.columnconfigure(col, minsize=90)

        ttk.Label(panel, text="Move speed").grid(row=0, column=0, sticky="w")
        ttk.Scale(panel, from_=0.05, to=1.0, variable=self.speed_var, orient="horizontal").grid(row=0, column=1, columnspan=2, sticky="ew")
        ttk.Label(panel, text="Yaw speed").grid(row=1, column=0, sticky="w")
        ttk.Scale(panel, from_=0.05, to=1.0, variable=self.yaw_var, orient="horizontal").grid(row=1, column=1, columnspan=2, sticky="ew")
        ttk.Label(panel, text="Gimbal speed").grid(row=2, column=0, sticky="w")
        ttk.Scale(panel, from_=0.05, to=1.0, variable=self.gimbal_var, orient="horizontal").grid(row=2, column=1, columnspan=2, sticky="ew")

        ttk.Label(panel, text="Mode").grid(row=3, column=0, sticky="w")
        mode_frame = ttk.Frame(panel)
        mode_frame.grid(row=3, column=1, columnspan=2, sticky="ew", pady=3)
        ttk.Radiobutton(mode_frame, text="Free", variable=self.robot_mode_var, value="free", command=self.set_robot_mode).pack(side="left")
        ttk.Radiobutton(
            mode_frame,
            text="Gimbal follows chassis",
            variable=self.robot_mode_var,
            value="gimbal_follow",
            command=self.set_robot_mode,
        ).pack(side="left", padx=(8, 0))

        self._motion_button(panel, "Forward", 4, 1, "chassis", lambda: self.drive_chassis(x=self.speed_var.get()))
        self._motion_button(panel, "Left", 5, 0, "chassis", lambda: self.drive_chassis(y=-self.speed_var.get()))
        ttk.Button(panel, text="Stop", command=self.send_stop).grid(row=5, column=1, sticky="ew", padx=3, pady=3)
        self._motion_button(panel, "Right", 5, 2, "chassis", lambda: self.drive_chassis(y=self.speed_var.get()))
        self._motion_button(panel, "Back", 6, 1, "chassis", lambda: self.drive_chassis(x=-self.speed_var.get()))

        self._motion_button(panel, "Turn L", 7, 0, "chassis_turn", lambda: self.turn_chassis(-self.yaw_var.get() * MAX_UI_CHASSIS_YAW_SPEED))
        self._motion_button(panel, "Turn R", 7, 2, "chassis_turn", lambda: self.turn_chassis(self.yaw_var.get() * MAX_UI_CHASSIS_YAW_SPEED))

        self._motion_button(panel, "Gimbal Up", 8, 1, "gimbal", lambda: self.drive_gimbal(pitch=self.gimbal_var.get() * MAX_UI_GIMBAL_SPEED))
        self._motion_button(panel, "Gimbal Left", 9, 0, "gimbal", lambda: self.drive_gimbal(yaw=-self.gimbal_var.get() * MAX_UI_GIMBAL_SPEED))
        ttk.Button(panel, text="Gimbal Stop", command=self.send_gimbal_stop).grid(row=9, column=1, sticky="ew", padx=3, pady=3)
        self._motion_button(panel, "Gimbal Right", 9, 2, "gimbal", lambda: self.drive_gimbal(yaw=self.gimbal_var.get() * MAX_UI_GIMBAL_SPEED))
        self._motion_button(panel, "Gimbal Down", 10, 1, "gimbal", lambda: self.drive_gimbal(pitch=-self.gimbal_var.get() * MAX_UI_GIMBAL_SPEED))

        ttk.Button(panel, text="IR + LED Blaster", command=lambda: self.fire("led")).grid(row=11, column=0, columnspan=1, sticky="ew", padx=3, pady=(10, 3))
        ttk.Button(panel, text="Physical GUN", command=lambda: self.fire("physical")).grid(row=11, column=1, columnspan=2, sticky="ew", padx=3, pady=(10, 3))
        return panel

    def _motion_button(self, parent, text, row, column, group, action) -> None:  # noqa: ANN001
        button = ttk.Button(parent, text=text)
        button.grid(row=row, column=column, sticky="ew", padx=3, pady=3)
        button.bind(
            "<ButtonPress-1>",
            lambda _event: self.begin_command(group, action),
        )

    def _build_telemetry_panel(self, parent: ttk.Frame) -> ttk.LabelFrame:
        panel = ttk.LabelFrame(parent, text="Lab Telemetry", padding=8)
        panel.columnconfigure(1, weight=1)
        for row, (key, var) in enumerate(self.telemetry_vars.items()):
            ttk.Label(panel, text=key).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            ttk.Label(panel, textvariable=var, anchor="e").grid(row=row, column=1, sticky="ew", pady=2)
        return panel

    def _build_video_panel(self, parent: ttk.Frame) -> ttk.LabelFrame:
        panel = ttk.LabelFrame(parent, text="H.264 Camera", padding=8)
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(0, weight=1)
        self.video_label = ttk.Label(panel, text="No video frame decoded", anchor="center")
        self.video_label.grid(row=0, column=0, sticky="nsew")
        ttk.Label(panel, textvariable=self.video_size_var, anchor="e").grid(row=1, column=0, sticky="ew", pady=(4, 0))
        if Image is None or ImageTk is None:
            self.video_size_var.set("Install pillow to display video")
        return panel

    def log(self, message: str) -> None:
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")

    def search_robot(self) -> None:
        self.status_var.set("Searching...")
        threading.Thread(target=self._search_worker, daemon=True).start()

    def _search_worker(self) -> None:
        try:
            robots = lab_gui.discover_robots(timeout=4.0)
        except Exception as exc:
            self.after(0, lambda: messagebox.showerror("Search", str(exc)))
            self.after(0, lambda: self.status_var.set("Search failed"))
            return
        self.after(0, lambda: self._apply_search(robots))

    def _apply_search(self, robots: list[robot.DiscoveredRobot]) -> None:
        values = tuple(robot.ip for robot in robots)
        self.robot_ip_combo.configure(values=values)
        for robot in robots:
            self.log(f"[search] {robot.ip} state={robot.state} mac={robot.mac or '-'} appid={robot.appid or '-'}")
        if values and self.robot_ip_var.get().strip() not in values:
            self.robot_ip_var.set(values[0])
        self.status_var.set(f"Found {len(values)} robot(s)" if values else "No robot found")

    def upload_program(self) -> None:
        if self.robot is None or not self.robot.is_initialized:
            messagebox.showerror("Upload", "Connect to the robot before uploading the Lab program")
            return
        self.status_var.set("Uploading Lab program...")
        threading.Thread(target=self._upload_worker, daemon=True).start()

    def enter_lab(self) -> None:
        if self.robot is None or not self.robot.is_initialized:
            messagebox.showerror("Enter Lab", "Connect to the robot before entering Lab mode")
            return
        try:
            self.robot.enter_lab()
        except Exception as exc:
            messagebox.showerror("Enter Lab", str(exc))
            self.status_var.set("Enter Lab failed")
            return
        self.status_var.set("Lab state command sent")
        self.log("[lab] enter command sent: cmd=0x3f/0x04 payload=020302")

    def _upload_worker(self) -> None:
        try:
            if self.robot is None or not self.robot.is_initialized:
                raise RuntimeError("Connect to the robot before uploading the Lab program")
            digest = self.robot.upload_lab_bridge()
            self.last_dsp_md5 = digest
        except Exception as exc:
            self.after(0, lambda: messagebox.showerror("Upload", str(exc)))
            self.after(0, lambda: self.status_var.set("Upload failed"))
            return
        self.after(0, lambda: self.status_var.set("Lab program uploaded. Press Start."))
        self.after(0, lambda: self.upload_status_var.set(f"File: LAB-SDK bridge, md5={digest}"))
        self.after(0, lambda: self.log(f"[upload] LAB-SDK Robot.upload_lab_bridge md5={digest}"))

    def start_lab_program(self) -> None:
        if self.robot is None or not self.robot.is_initialized:
            messagebox.showerror("Start", "Connect to the robot before starting the Lab program")
            return
        if self.program_starting:
            return
        if not self.last_dsp_md5:
            messagebox.showerror("Start", "Upload the Lab program before pressing Start")
            return
        self.program_starting = True
        self.status_var.set("Starting Lab program...")
        threading.Thread(target=self._start_lab_worker, daemon=True).start()

    def _start_lab_worker(self) -> None:
        try:
            if self.robot is None:
                raise RuntimeError("Connect to the robot before starting the Lab program")
            self.robot.start_lab_program()
        except Exception as exc:
            message = str(exc)
            self.after(0, lambda: self._lab_program_start_failed(message))
            return
        self.after(0, self._lab_program_started)

    def _lab_program_started(self) -> None:
        self.program_starting = False
        self.program_running = True
        self.status_var.set("Lab program started")
        self.log("[lab] program started")

    def _lab_program_start_failed(self, message: str) -> None:
        self.program_starting = False
        messagebox.showerror("Start", message)
        self.status_var.set("Start failed")

    def stop_lab_program(self) -> None:
        if self.robot is None or not self.robot.is_initialized:
            messagebox.showerror("Stop", "Connect to the robot before stopping the Lab program")
            return
        try:
            self.robot.stop_lab_program()
        except Exception as exc:
            messagebox.showerror("Stop", str(exc))
            self.status_var.set("Stop failed")
            return
        self.program_running = False
        self.status_var.set("Lab program stopped")
        self.log(
            "[lab] program stop sent: DSP-specific stop metadata, "
            "runtime cmd=0x3f/0xba payload=00"
        )

    def exit_lab(self) -> None:
        if self.robot is None or not self.robot.is_initialized:
            messagebox.showerror("Exit Lab", "Connect to the robot before exiting Lab mode")
            return
        if self.lab_exiting:
            return
        self.lab_exiting = True
        self.status_var.set("Exiting Lab mode...")
        threading.Thread(target=self._exit_lab_worker, daemon=True).start()

    def _exit_lab_worker(self) -> None:
        try:
            if self.robot is None:
                raise RuntimeError("Robot is not connected")
            self.robot.exit_lab()
        except Exception as exc:
            message = str(exc)
            self.after(0, lambda: self._exit_lab_failed(message))
            return
        self.after(0, self._lab_exited)

    def _lab_exited(self) -> None:
        self.lab_exiting = False
        self.program_running = False
        self.status_var.set("Lab mode exited")
        self.log(
            "[lab] exit sequence sent: cmd=0x3f/0x04 payload=000300, "
            "cmd=0x3f/0x77 payload=010300, neutral, "
            "cmd=0x3f/0x04 payload=000300"
        )

    def _exit_lab_failed(self, message: str) -> None:
        self.lab_exiting = False
        messagebox.showerror("Exit Lab", message)
        self.status_var.set("Exit Lab failed")

    def connect(self) -> None:
        if self.connecting or (self.robot is not None and self.robot.is_initialized):
            return
        settings = {
            "appid": self.appid_var.get(),
            "robot_ip": self.robot_ip_var.get().strip(),
            "local_ip": self.local_ip_var.get(),
            "control_port": self.control_port_var.get(),
            "telemetry_port": self.telemetry_port_var.get(),
            "debug": self.debug_var.get(),
        }
        self.connecting = True
        self.status_var.set("Connecting...")
        threading.Thread(
            target=self._connect_worker,
            args=(settings,),
            daemon=True,
        ).start()

    def _connect_worker(self, settings: dict) -> None:
        try:
            lab_robot = robot.Robot(**settings)
            lab_robot.initialize()
            if not lab_robot.camera.start_video_stream(
                display=False,
                resolution="720p",
            ):
                raise RuntimeError("Camera video stream could not be started")
            lab_robot.chassis.sub_position(
                cs=1,
                freq=50,
                callback=self.queue_position,
            )
            lab_robot.chassis.sub_velocity(
                freq=50,
                callback=self.queue_velocity,
            )
            lab_robot.chassis.sub_attitude(
                freq=50,
                callback=self.queue_attitude,
            )
            lab_robot.gimbal.sub_angle(
                freq=50,
                callback=self.queue_gimbal_angle,
            )
        except Exception as exc:
            message = str(exc)
            self.after(0, lambda: self._connect_failed(message))
            return
        self.after(0, lambda: self._connected(lab_robot))

    def _connected(self, lab_robot: robot.Robot) -> None:
        self.connecting = False
        self.robot = lab_robot
        self._start_video_reader(lab_robot)
        if lab_robot.ip:
            self.robot_ip_var.set(lab_robot.ip)
        self.status_var.set("Connected. Enter Lab, upload, then start the Lab program.")
        self.log("[connect] robot connection established")

    def _connect_failed(self, message: str) -> None:
        self.connecting = False
        messagebox.showerror("Connect", message)
        self.status_var.set("Disconnected")

    def disconnect(self) -> None:
        if self.bridge is not None and not self.closing:
            messagebox.showerror("Disconnect", "Stop Bridge before disconnecting")
            return
        self._stop_video_reader()
        if self.robot is not None:
            try:
                self.robot.camera.stop_video_stream()
            except Exception as exc:
                self.log(f"[camera-stop] {exc}")
            try:
                self.robot.close()
            except Exception as exc:
                self.log(f"[disconnect] {exc}")
        self.robot = None
        self.program_running = False
        self.status_var.set("Disconnected")

    def start_bridge(self) -> None:
        if self.robot is None or not self.robot.is_initialized:
            messagebox.showerror("Start Bridge", "Connect and start the Lab program first")
            return
        if not self.program_running:
            messagebox.showerror("Start Bridge", "Start the Lab program before starting the Host bridge")
            return
        if self.bridge_starting or self.bridge is not None:
            return
        self.bridge_starting = True
        self.status_var.set("Starting Host bridge...")
        threading.Thread(target=self._start_bridge_worker, daemon=True).start()

    def _start_bridge_worker(self) -> None:
        try:
            if self.robot is None:
                raise RuntimeError("Robot is not connected")
            self.robot.start_lab_bridge()
            bridge = self.robot.bridge
        except Exception as exc:
            message = str(exc)
            self.after(0, lambda: self._host_bridge_start_failed(message))
            return
        self.after(0, lambda: self._host_bridge_started(bridge))

    def _host_bridge_started(self, bridge) -> None:  # noqa: ANN001
        self.bridge_starting = False
        self.bridge = bridge
        bridge.on_telemetry(self.queue_packet_telemetry)
        self.status_var.set("Host bridge running")
        self.log(
            f"[bridge] started tx={self.robot_ip_var.get().strip()}:{self.control_port_var.get()} "
            f"rx=0.0.0.0:{self.telemetry_port_var.get()} "
            f"pids={bridge.worker_pids}"
        )

    def _host_bridge_start_failed(self, message: str) -> None:
        self.bridge_starting = False
        messagebox.showerror("Start Bridge", message)
        self.status_var.set("Bridge stopped")

    def stop_bridge(self) -> None:
        if self.bridge_starting:
            return
        self._clear_active_motion()
        if self.robot is not None:
            try:
                self.robot.stop_lab_bridge()
            except Exception as exc:
                self.log(f"[bridge] stop error: {exc}")
        self.bridge = None
        self.status_var.set("Bridge stopped")

    def begin_command(self, group: str, action) -> None:  # noqa: ANN001
        if self.robot is None or self.bridge is None:
            return
        self._clear_active_motion()
        self.current_action_group = group
        try:
            action()
        except Exception as exc:
            self.log(f"[motion] {exc}")
            self._clear_active_motion()

    def _end_current_command(self, _event=None) -> None:  # noqa: ANN001
        group = self.current_action_group
        self._clear_active_motion()
        if group == "chassis":
            self.drive_chassis()
        elif group == "chassis_turn":
            self.turn_chassis()
        elif group == "gimbal":
            self.drive_gimbal()

    def _clear_active_motion(self) -> None:
        self.current_action_group = None

    def drive_chassis(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> None:
        if self.robot is None or self.bridge is None:
            return
        try:
            accepted = self.robot.chassis.drive_speed(x=x, y=y, z=z)
            if not accepted:
                self.log("[chassis] command rejected")
        except Exception as exc:
            self.log(f"[chassis] {exc}")

    def drive_gimbal(self, pitch: float = 0.0, yaw: float = 0.0) -> None:
        if self.robot is None or self.bridge is None:
            return
        try:
            accepted = self.robot.gimbal.drive_speed(
                pitch_speed=pitch,
                yaw_speed=yaw,
            )
            if not accepted:
                self.log("[gimbal] command rejected")
        except Exception as exc:
            self.log(f"[gimbal] {exc}")

    def turn_chassis(self, speed_rotation: float = 0.0) -> None:
        if self.robot is None or self.bridge is None:
            return
        try:
            accepted = self.robot.chassis.drive_speed(
                x=0.0,
                y=0.0,
                z=speed_rotation,
            )
            if not accepted:
                self.log("[chassis-turn] command rejected")
        except Exception as exc:
            self.log(f"[chassis-turn] {exc}")

    def send_stop(self) -> None:
        if self.current_action_group == "chassis":
            self.current_action_group = None
        if self.robot is not None and self.bridge is not None:
            try:
                self.robot.chassis.drive_speed(x=0.0, y=0.0, z=0.0)
            except Exception as exc:
                self.log(f"[chassis-stop] {exc}")

    def send_gimbal_stop(self) -> None:
        if self.current_action_group == "gimbal":
            self.current_action_group = None
        if self.robot is not None and self.bridge is not None:
            try:
                self.robot.gimbal.drive_speed(
                    pitch_speed=0.0,
                    yaw_speed=0.0,
                )
            except Exception as exc:
                self.log(f"[gimbal-stop] {exc}")

    def set_robot_mode(self) -> None:
        if self.robot is None or self.bridge is None:
            return
        try:
            self.robot.set_robot_mode(self.robot_mode_var.get())
            self.log(f"[mode] {self.robot_mode_var.get()}")
        except Exception as exc:
            self.log(f"[mode] {exc}")

    def fire(self, gun_type: str = "physical") -> None:
        if self.robot is None or self.bridge is None:
            return
        try:
            fire_type = blaster.INFRARED_FIRE if gun_type == "led" else blaster.WATER_FIRE
            self.robot.blaster.fire(fire_type=fire_type)
        except Exception as exc:
            self.log(f"[fire] {exc}")

    def queue_position(self, value) -> None:  # noqa: ANN001
        with self.telemetry_lock:
            self.telemetry_values["x"] = value[0]
            self.telemetry_values["y"] = value[1]

    def queue_packet_telemetry(self, telemetry) -> None:  # noqa: ANN001
        """Cache actual robot packet sequence and measured receive rate."""
        now = time.monotonic()
        with self.telemetry_lock:
            self.telemetry_packet_times.append(now)
            cutoff = now - 1.0
            while (len(self.telemetry_packet_times) > 1
                   and self.telemetry_packet_times[0] < cutoff):
                self.telemetry_packet_times.popleft()
            if len(self.telemetry_packet_times) > 1:
                span = (
                    self.telemetry_packet_times[-1]
                    - self.telemetry_packet_times[0]
                )
                rx_hz = (
                    (len(self.telemetry_packet_times) - 1) / span
                    if span > 0.0 else 0.0
                )
            else:
                rx_hz = 0.0
            self.telemetry_values.update(telemetry.values)
            self.telemetry_values["robot_seq"] = telemetry.sequence
            self.telemetry_values["rx_hz"] = rx_hz
            self.pending_telemetry = (
                telemetry.sequence,
                telemetry.timestamp_ms,
                self.telemetry_values.copy(),
            )

    def queue_velocity(self, value) -> None:  # noqa: ANN001
        with self.telemetry_lock:
            self.telemetry_values["vx"] = value[3]
            self.telemetry_values["vy"] = value[4]

    def queue_attitude(self, value) -> None:  # noqa: ANN001
        with self.telemetry_lock:
            self.telemetry_values["yaw"] = value[0]

    def queue_gimbal_angle(self, value) -> None:  # noqa: ANN001
        with self.telemetry_lock:
            self.telemetry_values["gimbal_pitch"] = value[0]
            self.telemetry_values["gimbal_yaw"] = value[1]
            self.telemetry_sequence = self.telemetry_sequence + 1
            self.pending_telemetry = (
                self.telemetry_sequence,
                int(time.time() * 1000),
                self.telemetry_values.copy(),
            )

    def _poll_telemetry(self) -> None:
        if self.closing:
            return
        with self.telemetry_lock:
            latest = self.pending_telemetry
            self.pending_telemetry = None
        if latest is not None:
            sequence, timestamp_ms, values = latest
            formatted = {
                key: f"{item:.3f}" if isinstance(item, float) else str(item)
                for key, item in values.items()
                if item is not None
            }
            self.on_telemetry(sequence, timestamp_ms, values, formatted)
        self.telemetry_job = self.after(5, self._poll_telemetry)

    def on_telemetry(
        self,
        sequence: int,
        timestamp_ms: int,
        values: dict,
        formatted=None,
    ) -> None:  # noqa: ANN001
        formatted = formatted or {}
        self.status_var.set(f"Telemetry received: sample={sequence}")
        for key, var in self.telemetry_vars.items():
            if key == "seq":
                var.set(str(sequence))
            elif key == "time_ms":
                var.set(str(timestamp_ms))
            elif key in formatted:
                var.set(formatted[key])
            else:
                item = values.get(key)
                if isinstance(item, float):
                    var.set(f"{item:.3f}")
                elif item is not None:
                    var.set(str(item))

    def _start_video_reader(self, lab_robot: robot.Robot) -> None:
        self._stop_video_reader()
        self.video_stop.clear()
        self.video_error_reported = False
        self.video_reader = threading.Thread(
            target=self._video_reader_loop,
            args=(lab_robot,),
            name="robomaster-camera-reader",
            daemon=True,
        )
        self.video_reader.start()

    def _stop_video_reader(self) -> None:
        self.video_stop.set()
        reader = self.video_reader
        self.video_reader = None
        if reader is not None and reader.is_alive():
            reader.join(timeout=1.0)

    def _video_reader_loop(self, lab_robot: robot.Robot) -> None:
        while not self.video_stop.is_set():
            try:
                video_frame = lab_robot.camera.read_video_frame(
                    timeout=0.2,
                    strategy="newest",
                )
                if video_frame is None:
                    continue
                image = video_frame.to_image().convert("RGB")
            except Exception as exc:
                if not self.video_error_reported:
                    self.video_error_reported = True
                    message = str(exc)
                    self.after(
                        0,
                        lambda: self.status_var.set(
                            f"Camera decode failed: {message}"
                        ),
                    )
                continue
            width, height = image.size
            item = (width, height, image.tobytes())
            try:
                self.video_frames.put_nowait(item)
            except queue.Full:
                try:
                    self.video_frames.get_nowait()
                except queue.Empty:
                    pass
                try:
                    self.video_frames.put_nowait(item)
                except queue.Full:
                    pass

    def _poll_video(self) -> None:
        if self.closing:
            return
        frame_data = None
        while True:
            try:
                frame_data = self.video_frames.get_nowait()
            except queue.Empty:
                break
        if frame_data is not None and Image is not None and ImageTk is not None:
            width, height, pixels = frame_data
            frame = Image.frombytes("RGB", (width, height), pixels)
            width, height = frame.size
            self.video_size_var.set(f"Stream {width}x{height}")
            max_width = max(1, self.video_label.winfo_width() - 8)
            max_height = max(1, self.video_label.winfo_height() - 8)
            image = frame.copy()
            image.thumbnail((max_width, max_height))
            self.video_photo = ImageTk.PhotoImage(image)
            self.video_label.configure(image=self.video_photo, text="")
        self.video_job = self.after(15, self._poll_video)

    def on_close(self) -> None:
        if self.closing:
            return
        self.closing = True
        for job in (self.telemetry_job, self.video_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self.telemetry_job = None
        self.video_job = None
        self.disconnect()
        self.destroy()


def main() -> int:
    parser = argparse.ArgumentParser(description="RoboMaster S1 Lab-mode UDP bridge app.")
    parser.add_argument("--robot-ip", default="")
    parser.add_argument("--appid", default="b6359877")
    parser.add_argument("--local-ip", default="0.0.0.0")
    parser.add_argument("--control-port", type=int, default=lab_gui.DEFAULT_CONTROL_PORT)
    parser.add_argument("--telemetry-port", type=int, default=lab_gui.DEFAULT_TELEMETRY_PORT)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    app = LabApp(args)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
