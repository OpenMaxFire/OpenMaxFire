"""Golden wire vectors and negative cases for the offline OMF1 codec."""

import unittest

from tools import omf_protocol as omf
from tools.omf_images import factory_application, stock_application


WORDS = (0x3018, 0x008A, 0x2800, 0) + tuple((i * 257 + 5) % 16384 for i in range(4, 7808))


def reference_crc(data):
    """Independent reflected CRC-32 with initial and final XOR."""
    remainder = 0xFFFFFFFF
    for byte in data:
        remainder ^= byte
        for _ in range(8):
            remainder = (remainder >> 1) ^ (0xEDB88320 if remainder & 1 else 0)
    return (remainder ^ 0xFFFFFFFF).to_bytes(4, "little")


def replies():
    yield bytes.fromhex("b1 49 ff ff")
    for address in range(0, 0x1E81, 4):
        yield b"\xB1\x06" + address.to_bytes(2, "little")
    yield bytes.fromhex("b1 43 ff ff")


class OmfProtocolTests(unittest.TestCase):
    def test_complete_stream_and_crc_coverage(self):
        frames = list(omf.transfer(WORDS))
        self.assertEqual(len(frames), 1955)
        self.assertEqual(frames[0].hex(), "a55affff0000000000000000985b99a9")
        self.assertEqual(frames[1].hex(), "a55afeff4f4d4631424f4f5475104687")
        self.assertEqual(frames[2].hex(), "a55a000018308a0000280000ed2fd98f")
        self.assertEqual(frames[-2].hex(), "a55a7c1e811a821b831c841de15ba847")
        self.assertEqual(frames[-1].hex(), "a55a801e472ab12ae92a042a208b9eb0")
        for packet in frames:
            self.assertEqual(len(packet), 16)
            self.assertEqual(packet[:2], b"\xA5\x5A")
            self.assertEqual(packet[12:], reference_crc(packet[:12]))
        rows = frames[2:-1]
        self.assertEqual([int.from_bytes(f[2:4], "little") for f in rows],
                         list(range(0, 0x1E80, 4)))
        logical = bytes(b for word in WORDS for b in (word & 255, (word >> 8) & 63))
        self.assertEqual(b"".join(f[4:12] for f in rows), logical)
        self.assertEqual(frames[-1][4:12:2], reference_crc(logical))
        self.assertEqual(frames[-1][5:12:2], b"\x2A" * 4)

    def test_input_is_pinned_before_hello_and_commit_uses_the_same_image(self):
        words = list(WORDS)
        words[2] = 0x2825
        stream = omf.transfer(words)
        words[2] = 0x2800
        self.assertIs(iter(stream), stream)
        next(stream)
        next(stream)
        self.assertEqual(next(stream).hex(), "a55a000018308a0025280000e1703518")
        words[-1] = 0
        self.assertEqual(list(stream)[-1].hex(), "a55a801ec72a8c2aa32aed2a75ea5420")

    def test_preserved_logical_images_include_inherited_words(self):
        for provider, version, expected in (
            (stock_application, "2.02", "862ace2aa42a9a2a"),
            (stock_application, "2.06", "a32ab32a672ae12a"),
            (stock_application, "2.70", "732a682a072a102a"),
            (stock_application, "2.71", "592a822a492a702a"),
            (factory_application, "2.06", "802aa12a252aeb2a"),
            (factory_application, "2.70", "5c2ae22adf2a9d2a"),
            (factory_application, "2.71", "bf2a502a102a0e2a"),
        ):
            with self.subTest(provider=provider.__name__, version=version):
                self.assertEqual(omf.metadata(provider(version)).hex(), expected)

    def test_raw_frame_rejects_invalid_widths_without_truncation(self):
        self.assertEqual(omf.frame(0x1234, bytes(range(8))).hex(),
                         "a55a34120001020304050607847f370f")
        for address in (-1, 65536, False, 0.0, "0"):
            with self.assertRaises(ValueError):
                omf.frame(address)
        for payload in (bytes(7), bytes(9), 8, "OMF1BOOT", [0] * 8):
            with self.assertRaises(ValueError):
                omf.frame(0, payload)

    def test_disallow_bad_vectors_wrong_size_and_non_14_bit_data_before_transfer(self):
        bad = [
            WORDS[:-1], WORDS + (0,), (0, 0x158A, 0x160A, 0x2E88) + WORDS[4:],
            WORDS[:2] + (0x2824,) + WORDS[3:], WORDS[:3] + (1,) + WORDS[4:],
            *(WORDS[:-1] + (word,) for word in (-1, 0x4000, 65535, False, 3.0, None)),
        ]
        for candidate in bad:
            for fn in (omf.transfer, omf.metadata):
                with self.assertRaises(ValueError):
                    fn(candidate)
        self.assertEqual(omf.pack_application(WORDS[:-1] + (0x3FFF,))[-2:], b"\xff\x3f")

    def test_expected_reply_tracks_each_logical_word_address(self):
        omf.verify_replies(replies())
        for packet, reply in zip(omf.transfer(WORDS), replies(), strict=True):
            address = int.from_bytes(packet[2:4], "little")
            self.assertEqual(omf.check_reply(address, reply), omf.parse_reply(reply))
        self.assertEqual(omf.parse_reply(bytes.fromhex("b1 06 80 1e")), (omf.ACK, omf.COMMIT))
        for status in (omf.ERROR, omf.NAK):
            reply = bytes([0xB1, status, 4, 0])
            self.assertEqual(omf.parse_reply(reply), (status, 4))
            with self.assertRaises(ValueError):
                omf.check_reply(0, reply)

    def test_reject_bad_replies_and_out_of_order_transcripts(self):
        for raw in ("", "b1 06 00", "b1 06 00 00 00", "b2 06 00 00", "b1 16 00 00",
                    "b1 06 01 00", "b1 06 84 1e", "b1 06 ff ff", "b1 43 80 1e"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                omf.parse_reply(bytes.fromhex(raw))
        good = list(replies())
        for invalid in (good[1:], good[:-1], good + [good[-1]], good[:3] + good[2:],
                        good[:2] + good[3:1:-1] + good[4:], good[:-1] + [good[0]]):
            with self.assertRaises(ValueError):
                omf.verify_replies(invalid)
        for address in (-1, False, 0.0, 1, 0x1E84, 0xFFFF + 1):
            with self.assertRaises(ValueError):
                omf.check_reply(address, good[2])
        with self.assertRaises(ValueError):
            omf.check_reply(omf.HELLO, bytes.fromhex("b1 49 00 00"))
