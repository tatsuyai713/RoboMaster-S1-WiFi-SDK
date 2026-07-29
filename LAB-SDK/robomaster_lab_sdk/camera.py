from __future__ import annotations

import queue
import threading

import av


class Camera:
    def __init__(self, robot) -> None:  # noqa: ANN001
        self._robot = robot
        self._frames: queue.Queue[bytes] = queue.Queue(maxsize=120)
        self._decoded_frames: queue.Queue = queue.Queue(maxsize=1)
        self._decoder_stop = threading.Event()
        self._decoder_reset = threading.Event()
        self._decoder_thread: threading.Thread | None = None
        self._robot.on("video", self._on_video)

    def _on_video(self, payload: bytes) -> None:
        try:
            self._frames.put_nowait(payload)
        except queue.Full:
            self._clear_queue(self._frames)
            self._decoder_reset.set()
            try:
                self._frames.put_nowait(payload)
            except queue.Full:
                pass

    def start_video_stream(self, display: bool = True, resolution: str = "720p") -> bool:
        self._clear_queue(self._frames)
        self._clear_queue(self._decoded_frames)
        self._decoder_reset.clear()
        accepted = self._robot.base.camera.start_video_stream(
            display=display,
            resolution=resolution,
        )
        if accepted and (
            self._decoder_thread is None or not self._decoder_thread.is_alive()
        ):
            self._decoder_stop.clear()
            self._decoder_thread = threading.Thread(
                target=self._decode_video,
                name="robomaster-camera-decoder",
                daemon=True,
            )
            self._decoder_thread.start()
        return accepted

    def stop_video_stream(self) -> bool:
        self._decoder_stop.set()
        thread = self._decoder_thread
        self._decoder_thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        return self._robot.base.camera.stop_video_stream()

    def read_cv2_image(self, timeout: float = 3.0, strategy: str = "pipeline"):
        frame = self.read_video_frame(timeout=timeout, strategy=strategy)
        if frame is None:
            return None
        return frame.to_ndarray(format="bgr24")

    def start_audio_stream(self) -> bool:
        return self._robot.base.camera.start_audio_stream()

    def stop_audio_stream(self) -> bool:
        return self._robot.base.camera.stop_audio_stream()

    def read_audio_frame(self, timeout: float = 1.0) -> bytes | None:
        return self._robot.base.camera.read_audio_frame(timeout=timeout)

    def record_audio(self, save_file: str = "output.wav", seconds: int = 5, sample_rate: int = 48000) -> bool:
        return self._robot.base.camera.record_audio(save_file=save_file, seconds=seconds, sample_rate=sample_rate)

    def take_photo(self) -> bool:
        return self._robot.base.camera.take_photo()

    def read_video_frame(self, timeout: float = 3.0, strategy: str = "pipeline"):
        return self._read_queue(self._decoded_frames, timeout, strategy)

    def _decode_video(self) -> None:
        decoder = _H264Decoder()
        while not self._decoder_stop.is_set():
            try:
                chunk = self._frames.get(timeout=0.1)
            except queue.Empty:
                continue
            if self._decoder_reset.is_set():
                self._decoder_reset.clear()
                decoder = _H264Decoder()
            for frame in decoder.decode(chunk):
                self._put_newest(self._decoded_frames, frame)

    @staticmethod
    def _put_newest(target: queue.Queue, item) -> None:  # noqa: ANN001
        try:
            target.put_nowait(item)
        except queue.Full:
            try:
                target.get_nowait()
            except queue.Empty:
                pass
            try:
                target.put_nowait(item)
            except queue.Full:
                pass

    @staticmethod
    def _read_queue(target: queue.Queue, timeout: float, strategy: str):
        if strategy not in {"pipeline", "newest"}:
            raise ValueError("strategy must be pipeline or newest")
        try:
            item = target.get(timeout=max(0.0, float(timeout)))
        except queue.Empty:
            return None
        if strategy == "newest":
            while True:
                try:
                    item = target.get_nowait()
                except queue.Empty:
                    break
        return item

    @staticmethod
    def _clear_queue(target: queue.Queue) -> None:
        while True:
            try:
                target.get_nowait()
            except queue.Empty:
                return


class _H264Decoder:
    def __init__(self) -> None:
        self.codec = self._create_codec()
        self.started = False
        self.pending = bytearray()
        self.consecutive_errors = 0

    @staticmethod
    def _create_codec():
        codec = av.CodecContext.create("h264", "r")
        codec.thread_type = "SLICE"
        return codec

    def decode(self, data: bytes) -> list:
        if not self.started:
            self.pending.extend(data)
            if len(self.pending) > 2_000_000:
                del self.pending[: len(self.pending) - 2_000_000]
            start = self._find_parameter_set_start(self.pending)
            if start is None:
                return []
            data = bytes(self.pending[start:])
            self.pending.clear()
            self.started = True

        frames = []
        try:
            for packet in self.codec.parse(data):
                frames.extend(self.codec.decode(packet))
            self.consecutive_errors = 0
        except Exception:
            self.consecutive_errors += 1
            if self.consecutive_errors >= 30:
                self.codec = self._create_codec()
                self.started = False
                self.pending.clear()
                self.consecutive_errors = 0
        return frames

    @staticmethod
    def _iter_nals(data: bytes):
        position = 0
        while True:
            candidates = []
            for marker in (b"\x00\x00\x00\x01", b"\x00\x00\x01"):
                index = data.find(marker, position)
                if index != -1:
                    candidates.append((index, len(marker)))
            if not candidates:
                return
            index, marker_length = min(candidates)
            nal_position = index + marker_length
            if nal_position < len(data):
                yield index, data[nal_position] & 0x1F
            position = nal_position + 1

    @classmethod
    def _find_parameter_set_start(cls, data: bytes) -> int | None:
        first_sps = None
        for index, nal_type in cls._iter_nals(data):
            if nal_type == 7 and first_sps is None:
                first_sps = index
            elif nal_type == 8 and first_sps is not None:
                return first_sps
        return None
