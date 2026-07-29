from __future__ import annotations

import queue
import threading
import time
import wave

import av

from .audio import (
    MIC_CHANNELS,
    MIC_SAMPLE_RATE,
    MIC_SAMPLE_WIDTH_BYTES,
    OpusDecoder,
)


class Camera:
    RESOLUTION_720P = "720p"
    RESOLUTION_1080P = "1080p"

    def __init__(self, robot) -> None:  # noqa: ANN001
        self._robot = robot
        self._liveview = None
        self._decoder_chunks: queue.Queue[bytes] = queue.Queue(maxsize=120)
        self._raw_chunks: queue.Queue[bytes] = queue.Queue(maxsize=8)
        self._decoded_frames: queue.Queue = queue.Queue(maxsize=1)
        self._decoder_stop = threading.Event()
        self._decoder_reset = threading.Event()
        self._decoder_thread: threading.Thread | None = None
        self._audio_frames: queue.Queue[bytes] = queue.Queue(maxsize=32)
        self._audio_decoder = OpusDecoder()
        self._audio_streaming = False
        self._robot.on("video", self._push_video)
        self._robot.on("audio_rx", self._push_audio)

    @property
    def video_stream_addr(self) -> tuple[str, int]:
        return (self._robot.robot_ip, 40921)

    @property
    def audio_stream_addr(self) -> tuple[str, int]:
        return (self._robot.robot_ip, 40922)

    def _push_video(self, frame: bytes) -> None:
        self._put_newest(self._raw_chunks, frame)
        try:
            self._decoder_chunks.put_nowait(frame)
        except queue.Full:
            self._clear_queue(self._decoder_chunks)
            self._decoder_reset.set()
            try:
                self._decoder_chunks.put_nowait(frame)
            except queue.Full:
                pass

    def _push_audio(self, frame: bytes) -> None:
        self._put_newest(self._audio_frames, frame)

    @staticmethod
    def _put_newest(q: queue.Queue[bytes], item: bytes) -> None:
        try:
            q.put_nowait(item)
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            q.put_nowait(item)

    def set_resolution(self, resolution: str) -> None:
        resolution = resolution.lower()
        if resolution in {"720", "720p", "720p/30fps"}:
            self._robot.settings.send_named_action("video_resolution_0403")
        elif resolution in {"1080", "1080p", "1080p/30fps"}:
            self._robot.settings.send_named_action("video_resolution_0a03")
        else:
            raise ValueError("resolution must be 720p or 1080p")

    def start_video_stream(self, display: bool = True, resolution: str = "720p") -> bool:
        self.set_resolution(resolution)
        self._clear_queue(self._decoder_chunks)
        self._clear_queue(self._raw_chunks)
        self._clear_queue(self._decoded_frames)
        self._decoder_reset.clear()
        if self._decoder_thread is None or not self._decoder_thread.is_alive():
            self._decoder_stop.clear()
            self._decoder_thread = threading.Thread(
                target=self._decode_video,
                name="robomaster-solo-camera-decoder",
                daemon=True,
            )
            self._decoder_thread.start()
        return True

    def stop_video_stream(self) -> bool:
        self._decoder_stop.set()
        thread = self._decoder_thread
        self._decoder_thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        return True

    def read_video_frame(self, timeout: float = 3, strategy: str = "pipeline"):
        return self._read_queue(self._decoded_frames, timeout, strategy)

    def read_cv2_image(self, timeout: float = 3, strategy: str = "pipeline"):
        frame = self.read_video_frame(timeout=timeout, strategy=strategy)
        if frame is None:
            return None
        return frame.to_ndarray(format="bgr24")

    def read_h264_chunk(self, timeout: float = 3, strategy: str = "pipeline") -> bytes | None:
        return self._read_queue(self._raw_chunks, timeout, strategy)

    def start_audio_stream(self) -> bool:
        while True:
            try:
                self._audio_frames.get_nowait()
            except queue.Empty:
                break
        if not self._robot.audio.request_rx():
            return False
        self._audio_streaming = True
        if self._liveview is not None:
            return self._liveview.start_audio_stream()
        return True

    def stop_audio_stream(self) -> bool:
        self._audio_streaming = False
        if self._liveview is not None:
            return self._liveview.stop_audio_stream()
        return True

    def read_audio_opus(self, timeout: float = 1) -> bytes | None:
        """Return one compressed Opus packet from the S1 microphone."""
        return self._read_queue(self._audio_frames, timeout, "pipeline")

    def decode_audio_opus(self, packet: bytes) -> bytes | None:
        return self._audio_decoder.decode(packet)

    def read_audio_frame(self, timeout: float = 1) -> bytes | None:
        """Return decoded 48 kHz mono signed-16 PCM."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            remaining = deadline - time.monotonic()
            packet = self.read_audio_opus(timeout=max(0.0, remaining))
            if packet is None:
                return None
            pcm = self.decode_audio_opus(packet)
            if pcm:
                return pcm
            if remaining <= 0.0:
                return None

    def record_audio(self, save_file: str = "output.wav", seconds: int = 5, sample_rate: int = 48000) -> bool:
        if int(sample_rate) != MIC_SAMPLE_RATE:
            raise ValueError(
                f"sample_rate must be {MIC_SAMPLE_RATE} for S1 audio"
            )
        duration = max(0.0, float(seconds))
        was_streaming = self._audio_streaming
        if not was_streaming and not self.start_audio_stream():
            return False
        wrote_audio = False
        deadline = time.monotonic() + duration
        try:
            with wave.open(str(save_file), "wb") as output:
                output.setnchannels(MIC_CHANNELS)
                output.setsampwidth(MIC_SAMPLE_WIDTH_BYTES)
                output.setframerate(MIC_SAMPLE_RATE)
                while time.monotonic() < deadline:
                    pcm = self.read_audio_frame(
                        timeout=min(0.2, deadline - time.monotonic())
                    )
                    if pcm:
                        output.writeframesraw(pcm)
                        wrote_audio = True
        finally:
            if not was_streaming:
                self.stop_audio_stream()
        return wrote_audio

    def take_photo(self) -> bool:
        raise NotImplementedError("take_photo is not mapped for the S1 Wi-Fi protocol yet")

    def format_sd_card(self) -> bool:
        self._robot.send_duss(0x02, 0x01, 0x40, 0x02, 0x72, b"\x00")
        return True

    @staticmethod
    def _read_queue(q: queue.Queue[bytes], timeout: float, strategy: str) -> bytes | None:
        if strategy == "newest":
            newest = None
            end = max(0.0, timeout)
            try:
                newest = q.get(timeout=end)
            except queue.Empty:
                return None
            while True:
                try:
                    newest = q.get_nowait()
                except queue.Empty:
                    return newest
        try:
            return q.get(timeout=max(0.0, timeout))
        except queue.Empty:
            return None

    def set_antiflicker(self, hz: int) -> None:
        if int(hz) == 50:
            self._robot.settings.send_named_action("video_antiflicker_50")
        elif int(hz) == 60:
            self._robot.settings.send_named_action("video_antiflicker_60")
        else:
            raise ValueError("antiflicker must be 50 or 60")

    def set_3d_quality(self, quality: str) -> None:
        values = {
            "low": "video_3d_low",
            "medium": "video_3d_medium",
            "high": "video_3d_high",
        }
        key = quality.lower()
        if key not in values:
            raise ValueError("quality must be low, medium, or high")
        self._robot.settings.send_named_action(values[key])

    def _set_zoom(self, value: float) -> bool:
        # Keep the official private hook import-compatible for robomaster_ros.
        # No captured S1 zoom command is available, so do not claim success.
        return False

    def _decode_video(self) -> None:
        decoder = _H264Decoder()
        while not self._decoder_stop.is_set():
            try:
                chunk = self._decoder_chunks.get(timeout=0.1)
            except queue.Empty:
                continue
            if self._decoder_reset.is_set():
                self._decoder_reset.clear()
                decoder = _H264Decoder()
            for frame in decoder.decode(chunk):
                self._put_newest(self._decoded_frames, frame)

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
        has_pps = False
        for index, nal_type in cls._iter_nals(data):
            if nal_type == 7 and first_sps is None:
                first_sps = index
            elif nal_type == 8 and first_sps is not None:
                has_pps = True
                break
        return first_sps if first_sps is not None and has_pps else None
