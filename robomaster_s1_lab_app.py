#!/usr/bin/env python3
from __future__ import annotations

import argparse
import multiprocessing as mp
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
    import av
except ImportError:  # pragma: no cover - optional video decoder
    av = None

try:
    from PIL import Image, ImageTk
except ImportError:  # pragma: no cover - optional GUI image display
    Image = None
    ImageTk = None

LAB_DIR = APP_DIR / "lab"
DEFAULT_DSP_NAME = lab_gui.DEFAULT_DSP_NAME


def video_decoder_process(
    input_queue,
    output_queue,
    stop_event,
) -> None:  # noqa: ANN001
    if av is None or Image is None:
        return
    codec = av.CodecContext.create("h264", "r")
    while not stop_event.is_set():
        try:
            chunk = input_queue.get(timeout=0.1)
        except queue.Empty:
            continue
        if chunk is None:
            break
        try:
            for packet in codec.parse(chunk):
                for frame in codec.decode(packet):
                    image = frame.to_image().convert("RGB")
                    item = (image.width, image.height, image.tobytes())
                    while True:
                        try:
                            output_queue.put_nowait(item)
                            break
                        except queue.Full:
                            try:
                                output_queue.get_nowait()
                            except queue.Empty:
                                break
        except Exception:
            continue


class LabApp(tk.Tk):
    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__()
        self.title("RoboMaster S1 Lab Bridge")
        self.geometry("1120x760")
        self.args = args
        self.robot: lab_gui.Robot | None = None
        self.bridge: lab_gui.LabBridge | None = None
        self.control_job: str | None = None
        self.telemetry_job: str | None = None
        self.video_job: str | None = None
        self.closing = False
        self.connecting = False
        self.program_starting = False
        self.program_running = False
        self.lab_exiting = False
        self.bridge_starting = False
        self.current_action = None
        self.current_action_group: str | None = None
        self.direct_telemetry_lock = threading.Lock()
        self.direct_telemetry_cache: dict[str, float] = {}
        self.pending_telemetry = None
        self.last_dsp_md5: str | None = None
        self.last_lab_guid: str | None = None
        self.last_lab_sign: str | None = None
        self.last_lab_guid_marker: int | None = None
        self.mp_context = mp.get_context("spawn")
        self.video_stop = self.mp_context.Event()
        self.video_in = self.mp_context.Queue(maxsize=2048)
        self.video_out = self.mp_context.Queue(maxsize=2)
        self.video_decoder = self.mp_context.Process(
            target=video_decoder_process,
            args=(self.video_in, self.video_out, self.video_stop),
            name="robomaster-lab-h264-decoder",
            daemon=True,
        )
        self.video_decoder.start()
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
            "time_ms": tk.StringVar(value="-"),
            "x": tk.StringVar(value="-"),
            "y": tk.StringVar(value="-"),
            "yaw": tk.StringVar(value="-"),
            "vx": tk.StringVar(value="-"),
            "vy": tk.StringVar(value="-"),
            "gimbal_pitch": tk.StringVar(value="-"),
            "gimbal_yaw": tk.StringVar(value="-"),
            "rx_command_seq": tk.StringVar(value="-"),
            "rx_x": tk.StringVar(value="-"),
            "rx_gimbal_yaw": tk.StringVar(value="-"),
            "rx_packets": tk.StringVar(value="-"),
            "main_loops": tk.StringVar(value="-"),
            "main_stage": tk.StringVar(value="-"),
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
        ttk.Radiobutton(mode_frame, text="Follow", variable=self.robot_mode_var, value="gimbal_follow", command=self.set_robot_mode).pack(side="left", padx=(8, 0))

        self._motion_button(panel, "Forward", 4, 1, "chassis", lambda: self.drive_chassis(x=self.speed_var.get()))
        self._motion_button(panel, "Left", 5, 0, "chassis", lambda: self.drive_chassis(y=-self.speed_var.get()))
        ttk.Button(panel, text="Stop", command=self.send_stop).grid(row=5, column=1, sticky="ew", padx=3, pady=3)
        self._motion_button(panel, "Right", 5, 2, "chassis", lambda: self.drive_chassis(y=self.speed_var.get()))
        self._motion_button(panel, "Back", 6, 1, "chassis", lambda: self.drive_chassis(x=-self.speed_var.get()))

        self._motion_button(panel, "Turn L", 7, 0, "chassis", lambda: self.drive_chassis(z=-self.yaw_var.get() * self.robot.config.max_chassis_yaw_speed))
        self._motion_button(panel, "Turn R", 7, 2, "chassis", lambda: self.drive_chassis(z=self.yaw_var.get() * self.robot.config.max_chassis_yaw_speed))

        self._motion_button(panel, "Gimbal Up", 8, 1, "gimbal", lambda: self.drive_gimbal(pitch=self.gimbal_var.get() * self.robot.config.max_gimbal_speed))
        self._motion_button(panel, "Gimbal Left", 9, 0, "gimbal", lambda: self.drive_gimbal(yaw=-self.gimbal_var.get() * self.robot.config.max_gimbal_speed))
        ttk.Button(panel, text="Gimbal Stop", command=self.send_gimbal_stop).grid(row=9, column=1, sticky="ew", padx=3, pady=3)
        self._motion_button(panel, "Gimbal Right", 9, 2, "gimbal", lambda: self.drive_gimbal(yaw=self.gimbal_var.get() * self.robot.config.max_gimbal_speed))
        self._motion_button(panel, "Gimbal Down", 10, 1, "gimbal", lambda: self.drive_gimbal(pitch=-self.gimbal_var.get() * self.robot.config.max_gimbal_speed))

        ttk.Button(panel, text="LED GUN", command=lambda: self.fire("led")).grid(row=11, column=0, columnspan=1, sticky="ew", padx=3, pady=(10, 3))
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
        if av is None or Image is None or ImageTk is None:
            self.video_size_var.set("Install pyav and pillow to display H.264")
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
        if self.robot is None or not self.robot.connected:
            messagebox.showerror("Upload", "Connect to the robot before uploading the Lab program")
            return
        self.status_var.set("Uploading Lab program...")
        threading.Thread(target=self._upload_worker, daemon=True).start()

    def enter_lab(self) -> None:
        if self.robot is None or not self.robot.connected:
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
            if self.robot is None or not self.robot.connected:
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
        if self.robot is None or not self.robot.connected:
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
        if self.robot is None or not self.robot.connected:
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
        if self.robot is None or not self.robot.connected:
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
        if self.connecting or (self.robot is not None and self.robot.connected):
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
            lab_robot = lab_gui.Robot(**settings)
            lab_robot.on("video", self.on_h264)
            lab_robot.on("telemetry", self.queue_telemetry)
            lab_robot.base.on("odometry", self.queue_odometry)
            lab_robot.initialize()
        except Exception as exc:
            message = str(exc)
            self.after(0, lambda: self._connect_failed(message))
            return
        self.after(0, lambda: self._connected(lab_robot))

    def _connected(self, lab_robot: lab_gui.Robot) -> None:
        self.connecting = False
        self.robot = lab_robot
        if lab_robot.robot_ip:
            self.robot_ip_var.set(lab_robot.robot_ip)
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
        if self.robot is not None:
            try:
                self.robot.close()
            except Exception as exc:
                self.log(f"[disconnect] {exc}")
        self.robot = None
        self.program_running = False
        self.status_var.set("Disconnected")

    def start_bridge(self) -> None:
        if self.robot is None or not self.robot.connected:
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
        self._stop_motion_repeat()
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
        self._stop_motion_repeat()
        self.current_action_group = group
        self.current_action = action
        try:
            action()
        except Exception as exc:
            self.log(f"[motion] {exc}")
            self._stop_motion_repeat()

    def _end_current_command(self, _event=None) -> None:  # noqa: ANN001
        group = self.current_action_group
        self._stop_motion_repeat()
        if group == "chassis":
            self.drive_chassis()
        elif group == "gimbal":
            self.drive_gimbal()

    def _stop_motion_repeat(self) -> None:
        self.current_action = None
        self.current_action_group = None
        if self.control_job is not None:
            try:
                self.after_cancel(self.control_job)
            except tk.TclError:
                pass
            self.control_job = None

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

    def send_stop(self) -> None:
        if self.current_action_group == "chassis":
            self.current_action = None
            self.current_action_group = None
            if self.control_job is not None:
                self.after_cancel(self.control_job)
                self.control_job = None
        if self.robot is not None and self.bridge is not None:
            try:
                self.robot.chassis.drive_speed(x=0.0, y=0.0, z=0.0)
            except Exception as exc:
                self.log(f"[chassis-stop] {exc}")

    def send_gimbal_stop(self) -> None:
        if self.current_action_group == "gimbal":
            self.current_action = None
            self.current_action_group = None
            if self.control_job is not None:
                self.after_cancel(self.control_job)
                self.control_job = None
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

    def queue_telemetry(self, value) -> None:  # noqa: ANN001
        values = dict(value.values)
        with self.direct_telemetry_lock:
            values.update(self.direct_telemetry_cache)
            self.pending_telemetry = (
                int(value.sequence),
                int(value.timestamp_ms),
                values,
            )

    def queue_odometry(self, value) -> None:  # noqa: ANN001
        floats = value.floats
        update = {
            "x": floats[0] if len(floats) > 0 else 0.0,
            "y": floats[1] if len(floats) > 1 else 0.0,
            "yaw": value.heading_like if value.heading_like is not None else 0.0,
            "vx": floats[2] if len(floats) > 2 else 0.0,
            "vy": floats[3] if len(floats) > 3 else 0.0,
        }
        with self.direct_telemetry_lock:
            self.direct_telemetry_cache.update(update)

    def _poll_telemetry(self) -> None:
        if self.closing:
            return
        with self.direct_telemetry_lock:
            latest = self.pending_telemetry
            self.pending_telemetry = None
        if latest is not None:
            sequence, timestamp_ms, values = latest
            formatted = {
                key: f"{item:.3f}" if isinstance(item, float) else str(item)
                for key, item in values.items()
                if item is not None
            }
            telemetry = lab_gui.LabTelemetry(
                sequence=sequence,
                timestamp_ms=timestamp_ms,
                values=values,
            )
            self.on_telemetry(telemetry, formatted)
        self.telemetry_job = self.after(5, self._poll_telemetry)

    def on_telemetry(self, value, formatted=None) -> None:  # noqa: ANN001
        values = value.values
        formatted = formatted or {}
        self.status_var.set(f"Telemetry received: seq={value.sequence}")
        for key, var in self.telemetry_vars.items():
            if key == "seq":
                var.set(str(value.sequence))
            elif key == "time_ms":
                var.set(str(value.timestamp_ms))
            elif key in formatted:
                var.set(formatted[key])
            else:
                item = values.get(key)
                if isinstance(item, float):
                    var.set(f"{item:.3f}")
                elif item is not None:
                    var.set(str(item))

    def on_h264(self, payload: bytes) -> None:
        try:
            self.video_in.put_nowait(payload)
        except queue.Full:
            try:
                self.video_in.get_nowait()
            except queue.Empty:
                pass
            try:
                self.video_in.put_nowait(payload)
            except queue.Full:
                pass

    def _poll_video(self) -> None:
        if self.closing:
            return
        frame_data = None
        while True:
            try:
                frame_data = self.video_out.get_nowait()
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
        for job in (self.telemetry_job, self.video_job, self.control_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self.telemetry_job = None
        self.video_job = None
        self.control_job = None
        self.disconnect()
        self.video_stop.set()
        try:
            self.video_in.put_nowait(None)
        except queue.Full:
            pass
        self.video_decoder.join(timeout=2.0)
        if self.video_decoder.is_alive():
            self.video_decoder.terminate()
            self.video_decoder.join(timeout=1.0)
        for process_queue in (
            self.video_in,
            self.video_out,
        ):
            try:
                process_queue.close()
                process_queue.join_thread()
            except Exception:
                pass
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
    mp.freeze_support()
    raise SystemExit(main())
