from __future__ import annotations

from collections import defaultdict
import ftplib
from pathlib import Path
import queue
import threading
import time
from typing import Callable

from .bridge import DEFAULT_CONTROL_PORT, DEFAULT_TELEMETRY_PORT, LabBridge, LabTelemetry, check_telemetry_port
from .config import DEFAULT_CONFIG, LabSdkConfig
from .program import LabProgramIdentity, build_lab_bridge_dsp, upload_lab_dsp
from .projects import read_project, validate_source
from .action import ImmediateAction
from .unsupported import unsupported
from .base import Robot as BaseRobot


class Robot:
    def __init__(
        self,
        robot_ip: str = "",
        local_ip: str = "0.0.0.0",
        appid: str = "b6359877",
        control_port: int = DEFAULT_CONTROL_PORT,
        telemetry_port: int = DEFAULT_TELEMETRY_PORT,
        config: LabSdkConfig | None = None,
        debug: bool = False,
    ) -> None:
        base_config = config or DEFAULT_CONFIG
        self.config = LabSdkConfig(
            control_port=int(control_port),
            telemetry_port=int(telemetry_port),
            control_period_sec=base_config.control_period_sec,
            telemetry_period_sec=base_config.telemetry_period_sec,
            command_timeout_sec=base_config.command_timeout_sec,
            command_decay_per_tick=base_config.command_decay_per_tick,
            command_zero_epsilon=base_config.command_zero_epsilon,
            command_angular_zero_epsilon=base_config.command_angular_zero_epsilon,
            max_chassis_speed=base_config.max_chassis_speed,
            max_chassis_yaw_speed=base_config.max_chassis_yaw_speed,
            max_gimbal_speed=base_config.max_gimbal_speed,
            connect_settle_sec=base_config.connect_settle_sec,
            lab_mode_settle_sec=base_config.lab_mode_settle_sec,
            upload_settle_sec=base_config.upload_settle_sec,
            program_start_settle_sec=base_config.program_start_settle_sec,
            upload_retry_timeout_sec=base_config.upload_retry_timeout_sec,
            bridge_ready_timeout_sec=base_config.bridge_ready_timeout_sec,
            bridge_probe_interval_sec=base_config.bridge_probe_interval_sec,
        )
        self.robot_ip = robot_ip
        self.local_ip = local_ip
        self.appid = appid
        self.debug = debug
        self.conn_type = ""
        self.proto_type = ""
        self.base = BaseRobot(robot_ip=robot_ip, local_ip=local_ip, appid=appid, debug=debug)
        self.bridge = self._create_bridge()
        self._host_bridge_started = False
        self._callbacks: dict[str, list[Callable[[object], None]]] = defaultdict(list)
        self._command = {
            "x": 0.0,
            "y": 0.0,
            "z": 0.0,
            "gimbal_pitch": 0.0,
            "gimbal_yaw": 0.0,
        }
        self._command_lock = threading.RLock()
        self._last_sent_command: dict[str, float] | None = None
        self._lab_keepalive_stop = threading.Event()
        self._lab_keepalive_thread: threading.Thread | None = None
        self._telemetry_requests: dict[str, tuple[set[str], int]] = {}
        self._telemetry_cache: dict[str, object] = {}
        self._last_dsp_md5 = ""
        self._last_guid = ""
        self._last_sign = ""
        self._last_full_marker = 0
        self._last_guid_marker = 0
        self._lab_program_registered = False
        self._base_events_bound = False

        from .chassis import Chassis
        from .gimbal import Gimbal
        from .blaster import Blaster
        from .led import LED
        from .camera import Camera
        from .battery import Battery
        from .armor import Armor
        from .sensor import DistanceSensor
        from .sensor_adaptor import SensorAdaptor
        from .servo import Servo
        from .robotic_arm import RoboticArm
        from .gripper import Gripper
        from .vision import Vision
        from .uart import Uart
        from .ai_module import AiModule
        from .media import Media

        self.chassis = Chassis(self)
        self.gimbal = Gimbal(self)
        self.blaster = Blaster(self)
        self.led = LED(self)
        self.camera = Camera(self)
        self.battery = Battery(self)
        self.armor = Armor(self)
        self.sensor = DistanceSensor(self)
        self.sensor_adaptor = SensorAdaptor(self)
        self.servo = Servo(self)
        self.robotic_arm = RoboticArm(self)
        self.gripper = Gripper(self)
        self.vision = Vision(self)
        self.uart = Uart(self)
        self.ai_module = AiModule(self)
        self.media = Media(self)

    def _create_bridge(self) -> LabBridge:
        return LabBridge(
            robot_ip=self.robot_ip,
            control_port=self.config.control_port,
            telemetry_port=self.config.telemetry_port,
            debug=self.debug,
            require_session_id=True,
        )

    @property
    def connected(self) -> bool:
        return self.base.connected

    @property
    def is_initialized(self) -> bool:
        return self.connected

    @property
    def ip(self) -> str:
        return self.robot_ip

    @property
    def info(self):
        return self.base.info

    def send_duss(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return self.base.send_duss(*args, **kwargs)

    def initialize(self, conn_type: str = "sta", proto_type: str = "udp", sn: str | None = None, **kwargs) -> bool:
        # Retain tolerance for callers that used the old option, but initialization
        # now has one responsibility: establish the robot connection.
        kwargs.pop("auto_lab", None)
        self.conn_type = conn_type
        self.proto_type = proto_type
        if not self._base_events_bound:
            for event in ("video", "audio_rx", "armor_damage", "stats", "duss"):
                self.base.on(event, lambda value, event=event: self._emit(event, value))
            self._base_events_bound = True
        initialized = self.base.initialize(
            conn_type=conn_type,
            proto_type=proto_type,
            sn=sn,
            **kwargs,
        )
        if not initialized:
            return False
        self.robot_ip = self.base.robot_ip
        self.bridge.robot_ip = self.robot_ip
        return True

    def get_module(self, name: str):
        modules = {
            "chassis": self.chassis,
            "gimbal": self.gimbal,
            "blaster": self.blaster,
            "led": self.led,
            "camera": self.camera,
            "battery": self.battery,
            "armor": self.armor,
            "sensor": self.sensor,
            "sensor_adaptor": self.sensor_adaptor,
            "servo": self.servo,
            "robotic_arm": self.robotic_arm,
            "gripper": self.gripper,
            "vision": self.vision,
            "uart": self.uart,
            "ai_module": self.ai_module,
        }
        return modules.get(str(name))

    def reset(self) -> bool:
        self.chassis.stop()
        self.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
        return self.set_robot_mode("free")

    def reset_robot_mode(self) -> bool:
        return self.set_robot_mode("gimbal_lead")

    def get_robot_mode(self) -> str:
        return getattr(self, "_robot_mode", "free")

    def get_version(self) -> str:
        return unsupported("firmware version query")

    def get_sn(self) -> str:
        return unsupported("serial-number query")

    def play_sound(self, sound_id: int, times: int = 1) -> ImmediateAction:
        accepted = True
        for _ in range(max(1, int(times))):
            accepted = self.media.play_sound(sound_id) and accepted
        return ImmediateAction(accepted=accepted)

    def play_audio(self, filename: str):
        return self.base.play_audio(filename)

    def close(self) -> None:
        self._stop_lab_keepalive()
        self.stop_lab_bridge()
        try:
            self.exit_lab()
        except Exception:
            pass
        self.base.close()

    def on(self, event: str, callback: Callable[[object], None]) -> Callable[[object], None]:
        self._callbacks[event].append(callback)
        if event == "telemetry":
            self._set_telemetry_request(
                "raw_telemetry",
                {"x", "y", "yaw", "vx", "vy", "gimbal_yaw", "gimbal_pitch"},
                50,
            )
        return callback

    def off(self, event: str, callback: Callable[[object], None] | None = None) -> bool:
        callbacks = self._callbacks.get(event)
        if not callbacks:
            return False
        if callback is None:
            callbacks.clear()
            if event == "telemetry":
                self._clear_telemetry_request("raw_telemetry")
            return True
        try:
            callbacks.remove(callback)
            if event == "telemetry" and not callbacks:
                self._clear_telemetry_request("raw_telemetry")
            return True
        except ValueError:
            return False

    def _emit(self, event: str, value: object) -> None:
        for callback in tuple(self._callbacks.get(event, ())):
            try:
                callback(value)
            except Exception as exc:
                if self.debug:
                    print(f"[lab-callback] {event} failed: {exc}")

    def enter_lab(self) -> None:
        self._stop_lab_keepalive()
        self.base.reset_control_state()
        self.base.send_duss(0x02, 0x09, 0x00, 0x3F, 0x04, bytes.fromhex("020302"))
        self.base._next_mode_keepalive = float("inf")
        self._start_lab_keepalive()
        time.sleep(self.config.lab_mode_settle_sec)
        payload = bytes.fromhex(
            "05000000"
            "ea03000000000000"
            "ef0300000a000000"
            "f003000000000000"
            "f1030000b80b0000"
            "f2030000dc050000"
            "0000000000000000"
        )
        self.base.send_duss(0x02, 0x09, 0x40, 0x3F, 0x09, payload)
        time.sleep(self.config.lab_mode_settle_sec)
        self.base.send_duss(0x02, 0x09, 0x40, 0x3F, 0x57, b"")

    def _start_lab_keepalive(self) -> None:
        if (
            self._lab_keepalive_thread is not None
            and self._lab_keepalive_thread.is_alive()
        ):
            return
        self._lab_keepalive_stop.clear()
        self._lab_keepalive_thread = threading.Thread(
            target=self._lab_keepalive_loop,
            name="robomaster-lab-keepalive",
            daemon=True,
        )
        self._lab_keepalive_thread.start()

    def _stop_lab_keepalive(self) -> None:
        self._lab_keepalive_stop.set()
        thread = self._lab_keepalive_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        self._lab_keepalive_thread = None

    def _lab_keepalive_loop(self) -> None:
        while not self._lab_keepalive_stop.wait(0.8):
            if not self.connected:
                return
            try:
                self.base.send_duss(
                    0x02,
                    0x09,
                    0x00,
                    0x3F,
                    0x04,
                    bytes.fromhex("020302"),
                )
            except Exception:
                if not self.connected:
                    return

    def send_lab_runtime_notify(self) -> None:
        self._send_lab_runtime_notify()

    def send_lab_metadata(self, guid: str, sign: str, marker: int = 0x51) -> None:
        self._send_lab_metadata(guid, sign, marker)

    def send_lab_guid_metadata(self, guid: str, marker: int = 0x9D) -> None:
        self._send_lab_guid_metadata(guid, marker)

    def send_lab_upload_size(self, byte_count: int) -> None:
        self._send_lab_upload_size(byte_count)

    def start_lab_program(self, dsp_md5_hex: str | None = None) -> None:
        if dsp_md5_hex:
            self._last_dsp_md5 = dsp_md5_hex
        if not self._last_dsp_md5:
            self.upload_lab_bridge()
        self._stop_lab_keepalive()
        if self._lab_program_registered:
            self.base.send_duss(0x02, 0xC9, 0x80, 0x3F, 0xAB, b"\x01")
            time.sleep(self.config.program_start_settle_sec)
            return
        self.base.send_duss(
            0x02,
            0xA9,
            0x40,
            0x3F,
            0xA2,
            b"\x01\x00" + bytes.fromhex(self._last_dsp_md5),
        )
        time.sleep(0.02)
        self._send_lab_metadata(self._last_guid, self._last_sign, 0x52)
        time.sleep(0.02)
        self._send_lab_runtime_notify()
        self._lab_program_registered = True
        time.sleep(self.config.program_start_settle_sec)

    def stop_lab_program(self) -> None:
        if self._last_guid and self._last_sign:
            marker = 0x55 if self._last_full_marker == 0x21 else 0x05
            self._send_lab_metadata(self._last_guid, self._last_sign, marker)
            time.sleep(0.052)
        self.base.send_duss(0x42, 0xC9, 0x80, 0x3F, 0xBA, b"\x00")
        self._start_lab_keepalive()

    def exit_lab(self) -> None:
        self._stop_lab_keepalive()
        self.base.send_duss(
            0x02,
            0x09,
            0x00,
            0x3F,
            0x04,
            bytes.fromhex("000300"),
        )
        self.base.send_duss(
            0x02,
            0x09,
            0x40,
            0x3F,
            0x77,
            bytes.fromhex("010300"),
        )
        time.sleep(0.065)
        self.base.send_control_payload(bytes.fromhex("0000042000010840000210"))
        time.sleep(0.028)
        self.base.send_duss(
            0x02,
            0x09,
            0x00,
            0x3F,
            0x04,
            bytes.fromhex("000300"),
        )
        self.base.reset_control_state()
        self.base._solo = False
        self.base._next_mode_keepalive = 0.0

    def _lab_request(
        self, cmdid: int, payload: bytes, *, accepted: tuple[bytes, ...] = (), timeout: float = 5.0
    ) -> bytes:
        """Wait for the matching Lab reply, including replies received during send."""
        replies = queue.SimpleQueue()

        def receive(frame):
            if (frame["sender"], frame["receiver"], frame["cmdset"], frame["cmdid"]) == (
                0xA9, 0x02, 0x3F, cmdid
            ) and frame["attr"] & 0x80 and frame["header_crc_ok"]:
                replies.put((frame["seq"], frame["payload"]))

        self.base.on("duss", receive)
        try:
            seq = self.base.send_duss(0x02, 0xA9, 0x40, 0x3F, cmdid, payload)
            deadline = time.monotonic() + timeout
            while True:
                try:
                    received_seq, data = replies.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    raise TimeoutError(f"No reply to Lab command 0x{cmdid:02x} (seq={seq})") from None
                if received_seq == seq:
                    if data not in accepted and not data.startswith(b"\x00"):
                        raise RuntimeError(f"Lab command 0x{cmdid:02x} failed: {data.hex() or 'empty reply'}")
                    return data
        finally:
            self.base.off("duss", receive)

    def register_autonomous_bridge(self, path: str | Path = "lab/programs/LabBridge.dsp") -> str:
        """Register an existing bridge file, preserving the saved source and identity."""
        if not self.connected or self._host_bridge_started:
            raise RuntimeError("Connect and stop the host bridge before registration")
        check_telemetry_port(self.config.telemetry_port)
        return self.upload_python_project(Path(path).read_bytes().decode("utf-8-sig"), autonomous=True)

    def upload_python_project(self, dsp: str, *, autonomous: bool = False) -> str:
        """Transfer a Python project without requiring the PC telemetry receiver."""
        if not self.connected or self._host_bridge_started:
            raise RuntimeError("Connect and stop the host bridge before uploading")
        identity, source = read_project(dsp)
        validate_source(source)
        if autonomous:
            return self._register_dsp(dsp.encode("utf-8"), identity.guid, identity.sign)
        return self._upload_dsp(dsp, identity)

    def _register_dsp(self, dsp: bytes, guid: str, sign: str) -> str:
        identity = (guid + sign).encode("ascii")
        if not self._lab_keepalive_thread or not self._lab_keepalive_thread.is_alive():
            self.enter_lab()
        self._lab_program_registered = False
        self._last_dsp_md5 = self._last_guid = self._last_sign = ""
        # D4 was observed for an unseen revision. D0 after FTP is insufficient
        # evidence of registration, so verify the revision again before assigning.
        self._lab_request(0xA3, b"\x91" + identity, accepted=(b"\xd4",))
        self._lab_request(0xA3, b"\xcd" + guid.encode("ascii") + b"\x00\x00")
        self._lab_request(0xA1, b"\x01\x00\x04\x00" + len(dsp).to_bytes(4, "little"))
        digest = self._transfer_dsp(dsp)
        self._lab_request(0xA2, b"\x01\x00" + bytes.fromhex(digest), accepted=(b"\xd0",))
        time.sleep(self.config.upload_settle_sec)
        for marker in (0x01, 0xA8):
            reply = self._lab_request(0xA3, bytes([marker]) + identity)
            if reply != b"\x00":
                raise RuntimeError(f"Unexpected registration reply for 0x{marker:02x}: {reply.hex()}")
        return digest

    def upload_lab_bridge(self) -> str:
        check_telemetry_port(self.config.telemetry_port)
        dsp, identity = build_lab_bridge_dsp(config=self.config)
        return self._upload_dsp(dsp, identity)

    def _upload_dsp(self, dsp: str, identity: LabProgramIdentity) -> str:
        self._last_dsp_md5 = ""
        self._last_guid = identity.guid
        self._last_sign = identity.sign
        self._last_full_marker = identity.full_marker
        self._last_guid_marker = identity.guid_marker
        self._lab_program_registered = False
        upload_size = len(dsp.encode("utf-8"))
        self.base.send_duss(0x02, 0x09, 0x40, 0x3F, 0x4C, b"\x00")
        time.sleep(0.02)
        self._send_lab_metadata(identity.guid, identity.sign, identity.full_marker)
        time.sleep(0.02)
        self._send_lab_guid_metadata(identity.guid, identity.guid_marker)
        time.sleep(0.02)
        self._send_lab_upload_size(upload_size)
        time.sleep(0.02)
        self._last_dsp_md5 = self._transfer_dsp(dsp)
        time.sleep(self.config.upload_settle_sec)
        return self._last_dsp_md5

    def _transfer_dsp(self, dsp: str | bytes) -> str:
        deadline = time.monotonic() + self.config.upload_retry_timeout_sec
        while True:
            try:
                return upload_lab_dsp(self.robot_ip, dsp)
            except (OSError, EOFError, ftplib.Error):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(
                    min(
                        self.config.bridge_probe_interval_sec,
                        max(0.0, deadline - time.monotonic()),
                    )
                )

    def start_lab_bridge(self, *, externally_started: bool = False) -> None:
        if self._host_bridge_started:
            return
        with self._command_lock:
            self._last_sent_command = None
        if any(self.bridge.worker_pids.values()):
            self.bridge.close()
            self.bridge = self._create_bridge()
        self.bridge.on_telemetry(self._handle_telemetry)
        self.bridge.start()
        try:
            self._wait_for_lab_bridge()
        except Exception:
            if externally_started:
                # The PC does not own the program started with the hardware button.
                raise
            try:
                self._stop_lab_program()
            except Exception:
                pass
            raise
        if not self.bridge.arm():
            self.bridge.close()
            raise RuntimeError("Lab bridge could not arm the current Host session")
        self.bridge.stop_robot()
        self._sync_telemetry_requests()
        self._host_bridge_started = True

    def stop_lab_bridge(self) -> None:
        if not self._host_bridge_started and not any(self.bridge.worker_pids.values()):
            return
        try:
            self.bridge.stop_robot()
        except Exception:
            pass
        try:
            self.bridge.close()
        finally:
            self._host_bridge_started = False
            with self._command_lock:
                self._last_sent_command = None
            self.bridge = self._create_bridge()

    def _wait_for_lab_bridge(self) -> None:
        timeout = self.config.bridge_ready_timeout_sec
        deadline = time.monotonic() + timeout
        probe_interval = max(0.01, self.config.bridge_probe_interval_sec)
        while True:
            self.bridge.prime(count=1, interval=0.0)
            self.bridge.send(
                _event=True,
                module="system",
                method="set_telemetry",
                params={
                    "fields": ["yaw"],
                    "freq": 1,
                    "rates": {"yaw": 1},
                },
            )
            remaining = deadline - time.monotonic()
            if self.bridge.wait_for_telemetry(
                min(probe_interval, max(0.0, remaining))
            ):
                return
            if remaining <= 0.0:
                self.bridge.close()
                raise TimeoutError(
                    "Lab program did not return telemetry after Start"
                )

    def _send_lab_runtime_notify(self) -> None:
        self.base.send_duss(0x42, 0xC9, 0x80, 0x3F, 0xBA, b"\x00")
        time.sleep(0.02)
        self.base.send_duss(0x02, 0xC9, 0x80, 0x3F, 0xAB, b"\x01")

    def _send_lab_metadata(self, guid: str, sign: str, marker: int) -> None:
        payload = bytes([marker & 0xFF]) + (guid + sign).encode("ascii")
        self.base.send_duss(0x02, 0xA9, 0x40, 0x3F, 0xA3, payload)

    def _send_lab_guid_metadata(self, guid: str, marker: int) -> None:
        payload = bytes([marker & 0xFF]) + guid.encode("ascii") + b"\x00\x00"
        self.base.send_duss(0x02, 0xA9, 0x40, 0x3F, 0xA3, payload)

    def _send_lab_upload_size(self, byte_count: int) -> None:
        payload = b"\x01\x00\x04\x00" + int(byte_count).to_bytes(4, "little")
        self.base.send_duss(0x02, 0xA9, 0x40, 0x3F, 0xA1, payload)

    def _stop_lab_program(self) -> None:
        self.base.send_duss(0x02, 0x09, 0x00, 0x3F, 0x04, bytes.fromhex("000300"))
        time.sleep(0.01)
        self.base.send_duss(0x02, 0x09, 0x40, 0x3F, 0x77, bytes.fromhex("010300"))
        time.sleep(0.01)
        self.base.send_duss(0x02, 0x09, 0x00, 0x3F, 0x04, bytes.fromhex("000300"))

    def update_command(self, **values: float) -> bool:
        with self._command_lock:
            self._command.update(values)
            complete_state = dict(self._command)
            if complete_state == self._last_sent_command:
                return True
            # Send only the module fields supplied by this API call. Sending
            # zero-valued gimbal fields with a chassis command disables the
            # robot's native gimbal-follows-chassis coupling.
            command = dict(values)
            self._last_sent_command = complete_state
        try:
            accepted = self.bridge.send(**command)
            if not accepted:
                with self._command_lock:
                    if self._last_sent_command == complete_state:
                        self._last_sent_command = None
            return accepted
        except Exception:
            with self._command_lock:
                if self._last_sent_command == complete_state:
                    self._last_sent_command = None
            return False

    def send_once(self, **values: object) -> bool:
        return self.bridge.send(_event=True, **values)

    def _set_telemetry_request(
        self,
        key: str,
        fields: set[str],
        freq: int,
    ) -> None:
        self._telemetry_requests[str(key)] = (set(fields), int(freq))
        self._sync_telemetry_requests()

    def _clear_telemetry_request(self, key: str) -> None:
        self._telemetry_requests.pop(str(key), None)
        self._sync_telemetry_requests()

    def _sync_telemetry_requests(self) -> bool:
        fields: set[str] = set()
        frequency = 1
        rates: dict[str, int] = {}
        for requested_fields, requested_frequency in self._telemetry_requests.values():
            fields.update(requested_fields)
            frequency = max(frequency, int(requested_frequency))
            for field in requested_fields:
                rates[field] = max(
                    rates.get(field, 1),
                    int(requested_frequency),
                )
        return self.bridge.send(
            _event=True,
            module="system",
            method="set_telemetry",
            params={
                "fields": sorted(fields),
                "freq": frequency,
                "rates": rates,
            },
        )

    def send_fire(self, gun_type: str = "physical") -> bool:
        return self.bridge.fire(gun_type)

    def set_robot_mode(self, mode: str = "gimbal_lead") -> bool:
        key = str(mode).lower()
        if key not in {"free", "gimbal_follow", "gimbal_lead", "follow", "chassis_follow", "chassis_lead"}:
            raise ValueError("mode must be free, gimbal_follow, or chassis_follow")
        bridge_mode = {
            "gimbal_lead": "chassis_follow",
            "chassis_lead": "gimbal_follow",
            "follow": "chassis_follow",
        }.get(key, key)
        accepted = self.bridge.set_robot_mode(bridge_mode)
        if accepted:
            self._robot_mode = {
                "gimbal_lead": "gimbal_lead",
                "follow": "gimbal_lead",
                "chassis_follow": "gimbal_lead",
                "gimbal_follow": "chassis_lead",
            }.get(key, key)
        return accepted

    def _handle_telemetry(self, telemetry: LabTelemetry) -> None:
        values = telemetry.values
        for field in (
            "x",
            "y",
            "yaw",
            "vx",
            "vy",
            "gimbal_yaw",
            "gimbal_pitch",
        ):
            if field in values:
                self._telemetry_cache[field] = values[field]
        cached = self._telemetry_cache
        value_keys = set(values)
        if self._callbacks.get("telemetry"):
            self._emit("telemetry", telemetry)
        if self._callbacks.get("position") and value_keys.intersection(
            {"x", "y", "yaw"}
        ):
            self._emit(
                "position",
                (cached.get("x"), cached.get("y"), cached.get("yaw")),
            )
        if self._callbacks.get("velocity") and value_keys.intersection(
            {"vx", "vy"}
        ):
            self._emit(
                "velocity",
                (None, None, None, cached.get("vx"), cached.get("vy"), None),
            )
        if self._callbacks.get("attitude") and "yaw" in value_keys:
            self._emit("attitude", (cached.get("yaw"), None, None))
        if self._callbacks.get("gimbal_angle") and value_keys.intersection(
            {"gimbal_pitch", "gimbal_yaw"}
        ):
            self._emit(
                "gimbal_angle",
                (cached.get("gimbal_pitch"), cached.get("gimbal_yaw")),
            )
