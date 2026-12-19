"""J3 service tests. In-memory transports only, including optional PIC instruction runs."""
from dataclasses import replace
from hashlib import sha256
import os
from struct import pack
import unittest
from zlib import crc32

from openmaxfire.j3_service import J3Loader, J3TransferError
from openmaxfire.migration import migrate_settings, simulation_template
from openmaxfire.transport import SerialSettings
from tools.omf_images import factory_application, stock_application


HELLO = bytes.fromhex("a55affff0000000000000000985b99a9")
IDENT = bytes.fromhex("b149ffff")
IDENT_11 = bytes.fromhex("b14affff")
READBACK = bytes.fromhex("a55afdff0000000000000000a58b6cad")
APP = stock_application("2.71")


class Link:
    """Independent receiver with deterministic fragmentation and fault injection."""

    def __init__(self, loader="stock"):
        self.loader = loader
        self.settings = SerialSettings("no real port", 9600, exclusive=True)
        self.sent = []
        self.buffer = b""
        self.replies = {}
        self.timeouts = []
        self.body = bytearray()

    def set_timeout(self, duration):
        self.timeouts.append(duration)

    def read_available(self):
        return self.buffer

    def read(self, size):
        first, self.buffer = self.buffer[:1], self.buffer[1:]
        return first

    def write(self, data):
        self.sent.append(data)
        if len(self.sent) in self.replies:
            self.buffer = self.replies[len(self.sent)]
        elif self.loader == "stock":
            if data == b"\xea":
                self.buffer = b"\xeb"
            elif data == HELLO:
                self.buffer = b""
            elif data == b"\xed":
                self.buffer = b"\xe4"
            else:
                address = int.from_bytes(data[1:3], "big")
                assert data[0] == 0xE3 and address == len(self.body) // 2
                assert data[3] == len(data) - 5 and data[3] in (8, 24, 32)
                assert data[4] == sum(data[5:]) % 256
                self.body.extend(data[5:])
                self.buffer = b"\xe7\xe4"
        elif self.loader in ("omf1", "omf11") and data != b"\xea":
            assert len(data) == 16 and data[:2] == b"\xa5\x5a"
            assert crc32(data[:12]) == int.from_bytes(data[12:], "little")
            address = int.from_bytes(data[2:4], "little")
            if data == HELLO:
                self.buffer = IDENT_11 if self.loader == "omf11" else IDENT
            elif data == READBACK and self.loader == "omf11":
                self.buffer = self.program
            elif address == 0xFFFE:
                assert data[4:12] == b"OMF1BOOT"
                self.buffer = bytes.fromhex("b1060000")
            elif address == 0x1E80:
                assert data[4:12:2] == crc32(self.body).to_bytes(4, "little")
                assert data[5:12:2] == b"\x2a" * 4
                if self.loader == "omf11":
                    self.program = (self.program[:8] + self.body[8:] + data[4:12]
                                    + self.body[:8] + self.program[2 * 0x1E88:])
                self.buffer = bytes.fromhex("b143ffff")
            else:
                assert address == len(self.body) // 2
                self.body.extend(data[4:12])
                self.buffer = b"\xb1\x06" + (address + 4).to_bytes(2, "little")


class J3ServiceTests(unittest.TestCase):
    def test_invalid_settings_rejected_before_any_j3_traffic(self):
        from openmaxfire.configuration import ConfigurationImage

        before = simulation_template("2.02")
        after = migrate_settings(before, simulation_template("2.71")).data
        changed = bytearray(after)
        changed[3] ^= 1
        wrong_id = ConfigurationImage(changed).with_checksum().raw
        for loader, change in (
            ("omf1", (before, after)), ("stock", (before, wrong_id)),
            ("stock", (before, before)), ("stock", (before[:-1], after)),
            ("stock", (bytes(2) + before[2:], after)), ("stock", (before, bytes(2) + after[2:])),
            ("stock", (before, bytearray(after))),
        ):
            link = Link(loader)
            with self.subTest(loader=loader), self.assertRaises(ValueError):
                J3Loader(link).program(loader, APP, settings_change=change)
            self.assertFalse(link.sent)

    def test_lost_settings_ack_stops_before_further_writes_or_exit(self):
        before = simulation_template("2.02")
        after = migrate_settings(before, simulation_template("2.71")).data
        link = Link()
        link.replies[491] = b"\xe7"  # Probe, 489 app blocks, first settings block.
        with self.assertRaises(J3TransferError) as failure:
            J3Loader(link).program("stock", APP, settings_change=(before, after))
        self.assertEqual(failure.exception.acknowledged, 489)
        self.assertEqual(len(link.sent), 491)
        self.assertEqual(link.sent[-1][:2], b"\xe3\x21")

    def test_identification_is_non_programming_and_bounded(self):
        for kind in ("stock", "omf1", "omf11"):
            link = Link(kind)
            self.assertEqual(J3Loader(link).identify(), kind)
            self.assertEqual(link.sent, [b"\xea"] if kind == "stock" else [b"\xea", HELLO])
        link = Link(None)
        with self.assertRaises(TimeoutError):
            J3Loader(link).identify()
        self.assertTrue(0 < len(link.sent) <= 400)
        self.assertEqual(set(link.sent), {b"\xea", HELLO})

    def test_double_readback_retains_damaged_program_and_rejects_bad_streams(self):
        from tools.verify_omf_loader import expected_flash

        good = pack("<8192H", *expected_flash(APP))
        damaged = good[:8] + bytes([good[8] ^ 1]) + good[9:]
        for program in (good, damaged):
            link = Link("omf11")
            link.program = program
            self.assertEqual(J3Loader(link).read_program(), program)
            self.assertEqual(link.sent, [HELLO, READBACK, READBACK])
        for stream in (damaged, good[:-1], good + b"\x00", good[:9] + b"\x80" + good[10:],
                       good[:-2] + b"\x00\x00", b"", b"\xb1\x15\xff\xff"):
            link = Link("omf11")
            link.program = good
            link.replies[3] = stream
            with self.subTest(length=len(stream)), self.assertRaises(OSError):
                J3Loader(link).read_program()
            self.assertEqual(link.sent, [HELLO, READBACK, READBACK])
        for reply in (IDENT, b"\xb1\x4a\x04\x00"):
            link = Link("omf11")
            link.replies[1] = reply
            with self.assertRaises(OSError):
                J3Loader(link).read_program()
            self.assertEqual(link.sent, [HELLO])

    def test_preflight_and_post_commit_verify_physical_program(self):
        from tools.verify_omf_loader import expected_flash

        before = pack("<8192H", *expected_flash(stock_application("2.02")))
        target = pack("<8192H", *expected_flash(APP))
        link = Link("omf11")
        link.program = before
        with self.assertRaisesRegex(OSError, "differs from the backup"):
            J3Loader(link).program("omf11", APP, expected_program=target)
        self.assertEqual(link.sent, [HELLO, READBACK])
        link.sent.clear()
        result = J3Loader(link).program("omf11", APP, expected_program=before)
        self.assertEqual(link.sent[:2], [HELLO, READBACK])
        self.assertEqual(link.sent[-1], READBACK)
        self.assertEqual(link.program, target)
        self.assertTrue(result["program_readback_verified"])
        self.assertEqual(result["preflight_program_sha256"], sha256(before).hexdigest())
        self.assertEqual(result["program_sha256"], sha256(target).hexdigest())
        self.assertEqual(result["program_words_compared"], 8192)
        self.assertFalse(result["independent_readback_verified"])
        # Corrupt the returned entry, metadata or body even after a successful COMMIT.
        for offset in (8, 2 * 0x1E80, 2 * 0x1E84):
            link = Link("omf11")
            link.program = before
            link.replies[1957] = target[:offset] + bytes([target[offset] ^ 1]) + target[offset+1:]
            with self.subTest(offset=offset), self.assertRaises(J3TransferError) as error:
                J3Loader(link).program("omf11", APP, expected_program=before)
            self.assertEqual(error.exception.step, "post-commit readback")
            self.assertEqual(error.exception.acknowledged, 1952)
            self.assertEqual(len(link.sent), 1957)

    def test_program_only_simulation(self):
        from openmaxfire.app.service_sim import simulate_readback, simulate_program
        from tools.verify_omf_loader import expected_flash

        before = pack("<8192H", *expected_flash(stock_application("2.70")))
        target = pack("<8192H", *expected_flash(APP))
        self.assertEqual(simulate_readback(before), before)
        receipt = simulate_program(before, target)
        self.assertEqual(receipt["program_sha256"], sha256(target).hexdigest())
        self.assertEqual(receipt["blocks"], 1952)

    def test_before_any_traffic(self):
        link = Link()
        dev = J3Loader(link)
        for loader, app in (("bad", APP), ("omf1", tuple()), ("stock", APP[1:]),
                            ("stock", (0,) + APP[1:]), ("omf1", APP[:-1] + (16384,)),
                            ("stock", APP[:-1] + (True,)), ("omf1", list(APP))):
            with self.subTest(loader=loader, length=len(app)), self.assertRaises(ValueError):
                dev.program(loader, app)
        settings = link.settings
        for change in (dict(baudrate=19200), dict(rts=True), dict(dtr=True), dict(exclusive=False)):
            link.settings = replace(settings, **change)
            with self.assertRaises(ValueError):
                dev.identify()
        link.settings = settings
        link.buffer = b"\xeb"
        with self.assertRaises(OSError):
            dev.program("stock", APP)
        self.assertFalse(link.sent)

    def test_no_write_for_wrong_busy_noisy_or_truncated_identity(self):
        for actual, expected, faults in (
            ("omf1", "stock", {}), ("stock", "omf1", {}),
            ("stock", "stock", {1: b"\xeb\xeb"}), ("stock", "stock", {1: b"CR08"}),
            ("omf1", "omf1", {1: b"\xb1\x49\x04\x00"}),
            ("omf1", "omf1", {1: IDENT[:2]}),
        ):
            link = Link(actual)
            link.replies = faults
            with self.subTest(actual=actual, faults=faults), self.assertRaises(OSError):
                J3Loader(link).program(expected, APP)
            self.assertLessEqual(set(link.sent), {b"\xea", HELLO})

    def test_rechecks_after_separate_detection(self):
        link = Link()
        dev = J3Loader(link)
        self.assertEqual(dev.identify(), "stock")
        link.loader = "omf1"
        with self.assertRaises(TimeoutError):
            dev.program("stock", APP)
        self.assertEqual(link.sent, [b"\xea"] * 401)

    def test_programming_acquisition_never_alternates_protocols(self):
        for loader, probe in (("stock", b"\xea"), ("omf1", HELLO)):
            link = Link(loader)
            link.replies = {i: b"" for i in range(1, 12)}
            J3Loader(link).program(loader, APP)
            self.assertEqual(link.sent[:12], [probe] * 12)
            self.assertNotIn(HELLO if loader == "stock" else b"\xea", link.sent)

    def test_full_transfers_have_exact_bytes_and_report_scope(self):
        for version in ("2.02", "2.06", "2.70", "2.71"):
            app = stock_application(version)
            little = pack("<7808H", *app)
            for loader, n in (("stock", 489), ("omf1", 1952)):
                with self.subTest(version=version, loader=loader):
                    link = Link(loader)
                    progress = []
                    result = J3Loader(link, progress=lambda i, t: progress.append((i, t))).program(loader, app)
                    self.assertEqual(progress, [(i, n) for i in range(1, n + 1)])
                    self.assertEqual(result["words"], 7808)
                    self.assertEqual(result["blocks"], n)
                    self.assertEqual(result["loader"], loader)
                    self.assertFalse(result["independent_readback_verified"])
                    self.assertEqual(result["application_sha256"], sha256(little).hexdigest())
                    if loader == "stock":
                        self.assertEqual(link.body, pack(">7808H", *app))
                        self.assertEqual(link.sent[-1], b"\xed")
                    else:
                        self.assertEqual(link.body, little)
                        self.assertEqual(link.timeouts[-1], 4.0)

    def test_all_factory_histories_accepted_by_stock_loader(self):
        for version in ("2.06", "2.70", "2.71"):
            with self.subTest(version=version):
                app = factory_application(version)
                link = Link("stock")
                J3Loader(link).program("stock", app)
                self.assertEqual(link.body, pack(">7808H", *app))

    def test_custom_application_requires_omf1_before_any_probe(self):
        # A one-word modification keeps the original startup and version.
        custom = APP[:-1] + (APP[-1] ^ 1,)
        stock = Link("stock")
        with self.assertRaisesRegex(ValueError, "verified stock"):
            J3Loader(stock).program("stock", custom)
        self.assertEqual(stock.sent, [])
        omf1 = Link("omf1")
        result = J3Loader(omf1).program("omf1", custom)
        self.assertEqual(result["blocks"], 1952)
        self.assertEqual(omf1.body, pack("<7808H", *custom))

    def test_lab_patch_cannot_be_relabelled_as_stock_or_custom(self):
        from openmaxfire.service_images import compose_image, demo_image, logical_application, template
        image = compose_image(demo_image("2.02"), "2.71", "omf1", True,
                              template("2.71"), simulated=True)
        words = logical_application(image)
        for kind in ("stock", "omf1"):
            link = Link(kind)
            with self.subTest(loader=kind), self.assertRaises(ValueError):
                J3Loader(link).program(kind, words)
            self.assertFalse(link.sent)

    def test_ambiguous_failure_never_retried_or_marked_successful(self):
        for loader, packet, bad, count in (
            ("stock", 2, b"\xe8", 0), ("stock", 2, b"\xe7\xe5", 0),
            ("stock", 6, b"\xe7", 4), ("stock", 2, b"\xe7\xe4\xe4", 0),
            ("stock", 491, b"", 489), ("omf1", 2, b"\xb1\x06\x04\x00", 0),
            ("omf1", 3, b"\xb1\x15\x00\x00", 0), ("omf1", 5, b"\xb1\x18\xff\xff", 2),
            ("omf1", 1955, b"\xb1\x06\x80\x1e", 1952), ("omf1", 1955, b"", 1952),
        ):
            link = Link(loader)
            link.replies = {packet: bad}
            with self.subTest(loader=loader, index=packet, fault=bad):
                with self.assertRaises(J3TransferError) as error:
                    J3Loader(link).program(loader, APP)
                self.assertEqual(error.exception.acknowledged, count)
                self.assertEqual(len(link.sent), packet)


@unittest.skipUnless(os.getenv("OPENMAXFIRE_J3_PIC_TESTS") == "1", "optional full PIC transfers")
class J3InstructionTests(unittest.TestCase):
    def test_stock_migration_before_exit(self):
        from openmaxfire.service_images import demo_image, parse_dump
        from tools.verify_bench_write_emulator import exchange
        from tools.verify_omf_loader import new_cpu

        source = parse_dump(demo_image("2.02")).program_words
        before = simulation_template("2.02")
        after = migrate_settings(before, simulation_template("2.06")).data
        cpu = new_cpu([source[i] for i in range(8192)], before)

        class Pic(Link):
            def write(self, data):
                self.sent.append(data)
                self.buffer = exchange(cpu, data, 2 if data[0] == 0xE3 else 1)

        link = Pic()
        target = stock_application("2.06")
        result = J3Loader(link).program("stock", target, settings_change=(before, after))
        expected = dict(source)
        expected.update(enumerate(target[:4], 0x1E84))
        expected.update(enumerate(target[4:], 4))
        self.assertEqual(cpu.words, expected)
        self.assertEqual(cpu.eeprom, dict(enumerate(after)))
        changed = [i for i in (*range(0x30, 256), 2, 0, 1) if before[i] != after[i]]
        writes = [e.detail.split()[0] for e in cpu.events if e.kind == "eeprom_write"]
        self.assertEqual(writes, [f"EEPROM[0x{i:02X}]" for i in changed])
        self.assertEqual(result["eeprom_bytes"], len(changed))
        self.assertEqual(result["blocks"], 489 + result["eeprom_blocks"])
        self.assertEqual(link.sent[-1], b"\xed")
        cpu.run(400_000, until=lambda c: c.pc == 0x1800)
        self.assertEqual(cpu.pc, 0x1800)

    def test_cold_boot_through_exact_full_write_and_handoff(self):
        from openmaxfire.firmware import FirmwareVariant
        from openmaxfire.firmware_catalog import FIRMWARE_CORPUS
        from tools.bench_write_test import OMF_IDLE_IMAGE
        from tools.firmware_pipeline import parse_ihex
        from tools.pic14_emulator import PIC16F877A
        from tools.verify_bench_write_emulator import exchange
        from tools.verify_omf_loader import ROOT, expected_flash, new_cpu

        class Pic(Link):
            def write(self, data):
                cpu = self.cpu
                if self.loader == "stock":
                    size = 2 if data.startswith(b"\xe3") else 1
                    self.buffer = exchange(cpu, data, size)
                else:
                    self.buffer = exchange(cpu, data, 16384 if data == READBACK else 4, 4_000_000)

        # The third case verifies a custom idle program with a standard
        # startup sequence. All paths stop on arrival at application entry.
        for kind, target, entry_pc in (("stock", APP, 0x1825), ("omf11", APP, 0x1825),
                                       ("omf11", OMF_IDLE_IMAGE, 0x1800)):
            with self.subTest(loader=kind, entry_pc=entry_pc):
                link = Pic(kind)
                if kind == "stock":
                    entry, = (x for x in FIRMWARE_CORPUS
                              if x.firmware_version == "2.02" and x.variant == FirmwareVariant.PICKIT)
                    data = (ROOT / entry.relative_path).read_bytes()
                    self.assertEqual(sha256(data).hexdigest(), entry.sha256)
                    cpu = PIC16F877A(parse_ihex(data), fast_forward_delays=False)
                    expected = dict(cpu.words)
                    expected.update(enumerate(target[:4], 0x1E84))
                    expected.update(enumerate(target[4:], 4))
                else:
                    cpu = new_cpu(expected_flash(stock_application("2.02")), bytes(range(256)))
                    expected = dict(enumerate(expected_flash(target)))
                link.cpu = cpu
                original = dict(cpu.eeprom)
                device = J3Loader(link)
                backup = None
                if kind == "omf11":
                    backup = device.read_program()
                    self.assertEqual(backup, pack("<8192H", *expected_flash(stock_application("2.02"))))
                    self.assertFalse(cpu.flash_writes)
                receipt = device.program(kind, target, expected_program=backup)
                if kind == "omf11":
                    self.assertTrue(receipt["program_readback_verified"])
                self.assertEqual(receipt["words"], 7808)
                cpu.run(4_000_000, until=lambda chip: chip.pc == entry_pc)
                self.assertEqual(cpu.pc, entry_pc)
                self.assertEqual(len(cpu.words), 8192)
                self.assertEqual(cpu.words, expected)
                self.assertEqual(cpu.eeprom, original)
