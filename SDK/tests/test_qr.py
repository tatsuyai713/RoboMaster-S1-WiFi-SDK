from __future__ import annotations

import base64
import unittest

from robomaster_s1_sdk.qr import (
    build_wifi_qr_data,
    calc_length_header_auto,
    make_header8_from_appid,
    make_payload,
    simple_encrypt,
)


class QrTests(unittest.TestCase):
    def test_simple_encrypt_matches_dji_reference_vector(self) -> None:
        self.assertEqual(
            simple_encrypt(bytes(range(16))).hex(),
            "07bd73c967dd6bc1773d8329971dab11",
        )

    def test_payload_matches_reference_vectors(self) -> None:
        header8 = make_header8_from_appid("a2be7ce8")
        vectors = (
            (
                "WirelessLAN",
                "tatsuya713",
                "8cbe10f801bd5aa51a0cca6ccc79d77bfb49f249bf09b3c26ed06ae752e102bf14",
            ),
            (
                "Tatsuya’s iPhone",
                "tatsuya713",
                "95be10f801bd5aa51a0cca6ccf71d16de255e0d873d18e9666f471fd45e541ef53ef64d3628f3c95",
            ),
        )
        for ssid, password, expected_payload in vectors:
            with self.subTest(ssid=ssid):
                payload = make_payload(ssid, password, header8)
                self.assertEqual(payload.hex(), expected_payload)

    def test_long_multibyte_credentials_are_not_limited_by_fixed_keystream(
        self,
    ) -> None:
        data = build_wifi_qr_data(
            "日本語SSID-1234567890",
            "長いPassword-1234567890",
            "b6359877",
        )
        self.assertGreater(len(data.payload), 28)
        self.assertEqual(
            base64.b64decode(data.qr_text, validate=True),
            data.payload,
        )

    def test_length_header_uses_utf8_byte_lengths(self) -> None:
        self.assertEqual(
            calc_length_header_auto("日本語".encode(), b"password"),
            bytes.fromhex("0ebe"),
        )

    def test_protocol_length_limits(self) -> None:
        cases = (
            ("", "password", "SSID must not be empty"),
            ("s" * 64, "password", "SSID must be at most 63"),
            ("ssid", "p" * 32, "password must be at most 31"),
        )
        for ssid, password, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    build_wifi_qr_data(ssid, password, "b6359877")


if __name__ == "__main__":
    unittest.main()
