from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import wave

from robomaster_s1_sdk.audio import (
    AUDIO_PLAY_PAYLOAD,
    MIC_SAMPLE_RATE,
    Audio,
    OpusDecoder,
    build_audio_start_payload,
    build_audio_stop_payload,
    encode_pcm_opus_stream,
)
from robomaster_s1_sdk.camera import Camera


class _Robot:
    def __init__(self) -> None:
        self.calls = []
        self.callbacks = {}
        self.audio = Audio(self)
        self.robot_ip = "192.0.2.1"

    def on(self, event, callback):  # noqa: ANN001
        self.callbacks.setdefault(event, []).append(callback)
        return callback

    def log(self, _message):  # noqa: ANN001
        return None

    def send_duss(
        self,
        sender,
        receiver,
        attr,
        cmdset,
        cmdid,
        payload=b"",
    ):  # noqa: ANN001
        self.calls.append(
            ("duss", sender, receiver, attr, cmdset, cmdid, payload)
        )
        return len(self.calls)

    def send_audio_block(self, pcm, index):  # noqa: ANN001
        self.calls.append(("pcm", index, bytes(pcm)))
        return len(self.calls)


class _Plane:
    def __bytes__(self) -> bytes:
        return b"\x01\x00\x02\x00padding"


class _Frame:
    samples = 2
    planes = [_Plane()]


class _Codec:
    @staticmethod
    def decode(packet):  # noqa: ANN001
        return [_Frame()]


class _Resampler:
    @staticmethod
    def resample(frame):  # noqa: ANN001
        return [frame]


class _Av:
    @staticmethod
    def Packet(payload):  # noqa: N802, ANN001
        return payload


class _Decoder:
    @staticmethod
    def decode(payload):  # noqa: ANN001
        return b"\x01\x00" if payload == b"opus" else None


class AudioTests(unittest.TestCase):
    def test_audio_block_index_matches_captured_byte_order(self) -> None:
        from robomaster_s1_sdk.robot import Robot

        robot = object.__new__(Robot)
        captured = {}

        def capture(sender, receiver, attr, cmdset, cmdid, payload=b""):
            captured["call"] = (sender, receiver, attr, cmdset, cmdid, payload)
            return 1

        robot.send_duss = capture
        Robot.send_audio_block(robot, b"audio", 1)
        self.assertEqual(captured["call"][5][:7], bytes.fromhex("00010000000500"))

    def test_unified_rx_and_tx_commands_are_preserved(self) -> None:
        robot = _Robot()
        self.assertTrue(robot.audio.request_rx())
        self.assertEqual(robot.calls[-1][4:7], (0x3F, 0x1E, b"\x01"))

        robot.audio._encode_pcm = lambda _pcm: b"encoded"
        self.assertTrue(robot.audio.start_tx())
        self.assertTrue(robot.audio.send_pcm_block(b"\x01\x02"))
        self.assertTrue(robot.audio.stop_tx())
        self.assertEqual(
            robot.calls[-4][4:7],
            (0x3F, 0x5F, build_audio_start_payload(1, 7)),
        )
        self.assertEqual(robot.calls[-3], ("pcm", 0, b"encoded"))
        self.assertEqual(
            robot.calls[-2][4:7],
            (0x3F, 0x5F, build_audio_stop_payload(b"encoded")),
        )
        self.assertEqual(
            robot.calls[-1][4:7],
            (0x3F, 0xB3, AUDIO_PLAY_PAYLOAD),
        )

    def test_audio_transfer_metadata_matches_captured_packets(self) -> None:
        self.assertEqual(
            build_audio_start_payload(5, 4562).hex(),
            "00000001000500d2110000000000000000",
        )
        self.assertEqual(
            build_audio_stop_payload(b"captured-pcm").hex(),
            "023262e9161cd25bdf6e070a1a14b627c3",
        )

    def test_host_pcm_is_encoded_as_length_prefixed_opus(self) -> None:
        encoded = encode_pcm_opus_stream(b"\x00" * 1920)
        position = 0
        packets = []
        while position < len(encoded):
            size = int.from_bytes(encoded[position : position + 2], "little")
            position += 2
            packets.append(encoded[position : position + size])
            position += size
        self.assertEqual(position, len(encoded))
        self.assertGreaterEqual(len(packets), 1)
        self.assertTrue(all((packet[0] & 0xF8) == 0x28 for packet in packets))
        decoder = OpusDecoder()
        self.assertTrue(decoder.available)
        self.assertTrue(any(decoder.decode(packet) for packet in packets))

    def test_opus_decoder_returns_48khz_mono_s16_bytes(self) -> None:
        decoder = object.__new__(OpusDecoder)
        decoder._av = _Av()
        decoder._codec = _Codec()
        decoder._resampler = _Resampler()
        self.assertEqual(decoder.decode(b"opus"), b"\x01\x00\x02\x00")

    def test_camera_exposes_opus_and_decoded_pcm(self) -> None:
        robot = _Robot()
        camera = Camera(robot)
        camera._audio_decoder = _Decoder()
        camera._push_audio(b"opus")
        self.assertEqual(camera.read_audio_frame(timeout=0), b"\x01\x00")
        camera._push_audio(b"opus")
        self.assertEqual(camera.read_audio_opus(timeout=0), b"opus")

    def test_record_audio_writes_a_valid_48khz_mono_wave(self) -> None:
        robot = _Robot()
        camera = Camera(robot)
        camera._audio_streaming = True
        frames = iter((b"\x01\x00" * 480, None))
        camera.read_audio_frame = lambda timeout=1: next(frames, None)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "audio.wav"
            self.assertTrue(camera.record_audio(str(output), seconds=0.001))
            with wave.open(str(output), "rb") as recording:
                self.assertEqual(recording.getframerate(), MIC_SAMPLE_RATE)
                self.assertEqual(recording.getnchannels(), 1)
                self.assertEqual(recording.getsampwidth(), 2)

    def test_audio_file_returns_a_real_host_tracked_action(self) -> None:
        robot = _Robot()
        robot.audio._encode_pcm = lambda _pcm: b"encoded"
        robot.audio._pcm_from_audio_file = lambda filename: iter(
            (b"\x00" * 960,)
        )
        action = robot.audio.play_file_action("sound.wav")
        self.assertTrue(action.wait_for_completed(timeout=1.0))
        self.assertTrue(action.has_succeeded)
        self.assertEqual(
            [call[0] for call in robot.calls],
            ["duss", "pcm", "duss", "duss"],
        )


if __name__ == "__main__":
    unittest.main()
