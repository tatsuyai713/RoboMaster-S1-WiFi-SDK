from __future__ import annotations

from dataclasses import dataclass
import json
import multiprocessing as mp
import queue
import socket
import threading
import time
from typing import Callable

from .config import DEFAULT_CONTROL_PORT, DEFAULT_TELEMETRY_PORT


MAX_ORDERED_COMMANDS = 32


@dataclass
class LabTelemetry:
    sequence: int
    timestamp_ms: int
    values: dict[str, object]


def _put_latest(q, item) -> bool:  # noqa: ANN001
    for _attempt in range(3):
        try:
            q.put_nowait(item)
            return True
        except queue.Full:
            try:
                q.get(timeout=0.001)
            except queue.Empty:
                continue
    return False


def _payload_item(item):  # noqa: ANN001
    if item is None:
        return -1, None, -1
    if isinstance(item, tuple) and len(item) == 3:
        return int(item[0]), item[1], int(item[2])
    if isinstance(item, tuple) and len(item) == 2:
        return int(item[0]), item[1], -1
    payload = item
    if not isinstance(payload, bytes):
        return -1, None, -1
    try:
        return (
            int(json.loads(payload.decode("utf-8")).get("command_seq", -1)),
            payload,
            -1,
        )
    except Exception:
        return -1, payload, -1


def _tx_process_main(
    robot_ip: str,
    control_port: int,
    command_queue,
    status_queue,
    stop_event,
    debug: bool,
    wake_event=None,
) -> None:  # noqa: ANN001
    """Send each accepted Lab API command once in sequence order.

    Queue entries contain ``(command_seq, payload, generation)`` so this
    process never decodes JSON merely to compare ordering.
    """
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024 * 1024)
        _put_latest(status_queue, ("tx-start", None))
        while not stop_event.is_set():
            items_to_send = []
            for _ in range(MAX_ORDERED_COMMANDS):
                try:
                    item = command_queue.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    stop_event.set()
                    break
                items_to_send.append(item)

            if not items_to_send:
                if wake_event is None:
                    stop_event.wait(0.01)
                else:
                    # multiprocessing.Queue uses a feeder thread. The wake can
                    # arrive just before the item becomes visible to get_nowait.
                    # Retry quickly instead of adding up to 100 ms of latency.
                    wake_event.wait(0.01)
                    wake_event.clear()
                continue

            try:
                for item in items_to_send:
                    _sequence, payload, _generation = _payload_item(item)
                    if payload is None:
                        continue
                    sock.sendto(payload, (robot_ip, control_port))
                    if debug:
                        print(f"[lab-tx] {payload.decode('utf-8', 'replace')}")
            except OSError as exc:
                _put_latest(status_queue, ("tx-error", str(exc)))
                if debug:
                    print(f"[lab-tx-error] {exc}")
    except Exception as exc:
        _put_latest(status_queue, ("tx-fatal", repr(exc)))
    finally:
        if sock is not None:
            sock.close()


def _open_telemetry_socket(listen_ip: str, telemetry_port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Sharing the port can silently route telemetry to another bridge.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        sock.bind((listen_ip or "0.0.0.0", telemetry_port))
        sock.settimeout(0.1)
        return sock
    except Exception:
        sock.close()
        raise


def check_telemetry_port(port: int, listen_ip: str = "0.0.0.0") -> None:
    if not 1024 <= port <= 65535:
        raise ValueError("Telemetry UDP must be in 1024..65535")
    try:
        with _open_telemetry_socket(listen_ip, port):
            pass
    except OSError as exc:
        raise RuntimeError(
            f"Cannot listen on Telemetry UDP {listen_ip}:{port}. {exc}\n"
            "Close other receivers or change Telemetry UDP before Connect. "
            "Changing ports requires uploading or registering the bridge again."
        ) from exc


def _rx_process_main(listen_ip: str, telemetry_port: int, rx_queue, status_queue, stop_event, debug: bool) -> None:  # noqa: ANN001
    sock = None
    try:
        sock = _open_telemetry_socket(listen_ip, telemetry_port)
        _put_latest(status_queue, ("rx-start", None))
        while not stop_event.is_set():
            try:
                payload, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if debug:
                print(f"[lab-rx] {addr[0]}:{addr[1]} {payload[:160]!r}")
            _put_latest(rx_queue, (payload, addr))
    except Exception as exc:
        _put_latest(status_queue, ("rx-fatal", f"Telemetry UDP {listen_ip}:{telemetry_port}: {exc}"))
    finally:
        if sock is not None:
            sock.close()


class LabBridge:
    def __init__(
        self,
        robot_ip: str,
        control_port: int = DEFAULT_CONTROL_PORT,
        telemetry_port: int = DEFAULT_TELEMETRY_PORT,
        listen_ip: str = "0.0.0.0",
        debug: bool = False,
        require_session_id: bool = False,
    ) -> None:
        self.robot_ip = robot_ip
        self.control_port = int(control_port)
        self.telemetry_port = int(telemetry_port)
        self.listen_ip = listen_ip
        self.debug = debug
        self.require_session_id = require_session_id
        self._mp_context = mp.get_context("spawn")
        self._stop = self._mp_context.Event()
        self._tx_wake = self._mp_context.Event()
        self._thread: threading.Thread | None = None
        self._tx_lock = threading.RLock()
        self._tx_command_queue = None
        self._rx_queue = None
        self._status_queue = None
        self._tx_process: mp.Process | None = None
        self._rx_process: mp.Process | None = None
        self._callbacks: list[Callable[[LabTelemetry], None]] = []
        self._telemetry_ready = threading.Event()
        self.last_telemetry: LabTelemetry | None = None
        self._fire_id = 0
        self._command_seq = 0
        self.session_id = int(time.time() * 1000) & 0x7FFFFFFF

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._telemetry_ready.clear()
        self._tx_wake.clear()
        self._tx_command_queue = self._mp_context.Queue()
        self._rx_queue = self._mp_context.Queue(maxsize=8)
        self._status_queue = self._mp_context.Queue(maxsize=16)
        self._tx_process = self._mp_context.Process(
            target=_tx_process_main,
            args=(
                self.robot_ip,
                self.control_port,
                self._tx_command_queue,
                self._status_queue,
                self._stop,
                self.debug,
                self._tx_wake,
            ),
            name="robomaster-lab-udp-tx",
            daemon=True,
        )
        self._rx_process = self._mp_context.Process(
            target=_rx_process_main,
            args=(self.listen_ip or "0.0.0.0", self.telemetry_port, self._rx_queue, self._status_queue, self._stop, self.debug),
            name="robomaster-lab-udp-rx",
            daemon=True,
        )
        try:
            self._tx_process.start()
            self._rx_process.start()
            self._wait_for_worker_start()
            self._thread = threading.Thread(
                target=self._rx_queue_loop,
                name="robomaster-lab-telemetry-dispatch",
                daemon=True,
            )
            self._thread.start()
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        if self._tx_process is not None and self._tx_process.is_alive():
            try:
                self.stop_robot()
                time.sleep(0.05)
            except Exception:
                pass
        self._stop.set()
        self._tx_wake.set()
        if self._tx_command_queue is not None:
            try:
                _put_latest(self._tx_command_queue, None)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._thread = None
        for process in (self._tx_process, self._rx_process):
            if process is None:
                continue
            process.join(timeout=1.0)
            if process.is_alive():
                process.terminate()
                process.join(timeout=1.0)
        self._tx_process = None
        self._rx_process = None
        for worker_queue in (
            self._tx_command_queue,
            self._rx_queue,
            self._status_queue,
        ):
            if worker_queue is None:
                continue
            try:
                worker_queue.close()
                worker_queue.join_thread()
            except Exception:
                pass
        self._tx_command_queue = None
        self._rx_queue = None
        self._status_queue = None
        self._telemetry_ready.clear()

    def on_telemetry(self, callback: Callable[[LabTelemetry], None]) -> None:
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def wait_for_telemetry(self, timeout: float | None = None) -> bool:
        return self._telemetry_ready.wait(timeout)

    @property
    def worker_pids(self) -> dict[str, int | None]:
        return {
            "tx": self._tx_process.pid if self._tx_process is not None else None,
            "rx": self._rx_process.pid if self._rx_process is not None else None,
        }

    def send(self, **command: object) -> bool:
        command.pop("_drop_if_busy", None)
        command.pop("_event", None)
        command.pop("_single_shot", None)
        with self._tx_lock:
            self._command_seq = (self._command_seq + 1) & 0x7FFFFFFF
            command.setdefault("command_seq", self._command_seq)
            command.setdefault("session_id", self.session_id)
            command_sequence = int(command["command_seq"])
            payload = json.dumps(command, separators=(",", ":")).encode("utf-8")
            if self._tx_command_queue is None:
                return False
            if self._tx_process is not None and not self._tx_process.is_alive():
                self._drain_status()
                return False
            item = (command_sequence, payload)
            try:
                self._tx_command_queue.put_nowait(item)
            except queue.Full:
                return False
        self._tx_wake.set()
        return True

    def prime(self, count: int = 5, interval: float = 0.02) -> None:
        """Send neutral packets so the robot-side bridge learns the host address."""
        neutral = {
            "stop": True,
            "x": 0.0,
            "y": 0.0,
            "z": 0.0,
            "gimbal_pitch": 0.0,
            "gimbal_yaw": 0.0,
        }
        for _ in range(max(1, int(count))):
            self.send(_event=True, **neutral)
            time.sleep(max(0.0, float(interval)))

    def call(self, module: str, method: str, **params: object) -> bool:
        return self.send(module=module, method=method, params=params)

    def arm(self) -> bool:
        return self.call("system", "arm")

    def disarm(self) -> bool:
        return self.call("system", "disarm")

    def drive_speed(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> bool:
        return self.send(x=float(x), y=float(y), z=float(z))

    def gimbal_drive_speed(self, pitch_speed: float = 0.0, yaw_speed: float = 0.0) -> bool:
        return self.send(gimbal_pitch=float(pitch_speed), gimbal_yaw=float(yaw_speed))

    def stop_robot(self) -> bool:
        return self.send(stop=True)

    def stop_chassis(self) -> bool:
        return self.call("chassis", "stop")

    def stop_gimbal(self) -> bool:
        return self.call("gimbal", "stop")

    def set_robot_mode(self, mode: str = "free") -> bool:
        return self.send(mode=mode)

    def fire(self, gun_type: str = "physical") -> bool:
        with self._tx_lock:
            self._fire_id = (self._fire_id + 1) & 0xFFFF
            fire_id = self._fire_id
            return self.send(
                fire=True,
                gun_type=gun_type,
                fire_id=fire_id,
            )

    def set_led(self, comp: str = "all", r: int = 255, g: int = 255, b: int = 255, effect: str = "on", freq: int = 1) -> bool:
        return self.send(led=True, comp=comp, r=int(r), g=int(g), b=int(b), effect=effect, freq=int(freq))

    def _rx_queue_loop(self) -> None:
        assert self._rx_queue is not None
        while not self._stop.is_set():
            self._drain_status()
            try:
                payload, _addr = self._rx_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                values = json.loads(payload.decode("utf-8"))
            except Exception:
                continue
            packets = [values]
            for packet_values in packets:
                if not isinstance(packet_values, dict):
                    continue
                packet_session_id = packet_values.get("session_id")
                if self.require_session_id and packet_session_id != self.session_id:
                    if self.debug:
                        print(f"[lab-rx-drop] session={packet_session_id!r} expected={self.session_id}")
                    continue
                if packet_session_id is not None and packet_session_id != self.session_id:
                    if self.debug:
                        print(f"[lab-rx-drop] session={packet_session_id!r} expected={self.session_id}")
                    continue
                telemetry = LabTelemetry(
                    sequence=int(packet_values.get("sequence", packet_values.get("seq", 0)) or 0),
                    timestamp_ms=int(packet_values.get("time_ms", 0) or 0),
                    values=packet_values,
                )
                self.last_telemetry = telemetry
                self._telemetry_ready.set()
                for callback in tuple(self._callbacks):
                    try:
                        callback(telemetry)
                    except Exception as exc:
                        if self.debug:
                            print(f"[lab-callback] {exc}")

    def _drain_status(self) -> None:
        if self._status_queue is None:
            return
        while True:
            try:
                kind, detail = self._status_queue.get_nowait()
            except queue.Empty:
                return
            if self.debug:
                print(f"[lab-worker] {kind} {detail or ''}")

    def _wait_for_worker_start(self) -> None:
        if self._status_queue is None:
            raise RuntimeError("LabBridge status queue was not created")
        started: set[str] = set()
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and started != {"tx-start", "rx-start"}:
            try:
                kind, detail = self._status_queue.get(timeout=0.05)
            except queue.Empty:
                continue
            if kind in {"tx-start", "rx-start"}:
                started.add(kind)
                if self.debug:
                    print(f"[lab-worker] {kind}")
                continue
            if kind in {"tx-fatal", "rx-fatal"}:
                raise RuntimeError(f"LabBridge {kind}: {detail}")
            if self.debug:
                print(f"[lab-worker] {kind} {detail or ''}")

        missing = {"tx-start", "rx-start"} - started
        if missing:
            raise RuntimeError(
                f"LabBridge worker start timeout: missing={sorted(missing)}"
            )
