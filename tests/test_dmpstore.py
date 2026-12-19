from __future__ import annotations

import struct
import tempfile
import unittest
import uuid
from pathlib import Path

from _support import (
    INTERNAL_OFFSET,
    PRIMARY_OFFSET,
    REFERENCE_GUID,
    REFERENCE_NAME,
    make_generic_record,
    make_setup_record,
    run_cli,
)
from dmpstore import (
    DmpstoreError,
    build_record,
    inspect_records,
    main as dmpstore_main,
    parse_dmpstore,
    require_valid_crc,
    select_record,
)


class DmpstoreFormatTests(unittest.TestCase):
    def test_format_roundtrip(self) -> None:
        guid = uuid.UUID("12345678-1234-5678-9abc-def012345678")
        data = bytes(range(32))
        record = build_record("TestVar", guid, data)
        parsed = parse_dmpstore(record.to_bytes())

        self.assertEqual(len(parsed), 1)
        parsed_record = parsed[0]
        self.assertEqual(parsed_record.name, "TestVar")
        self.assertEqual(parsed_record.guid, guid)
        self.assertEqual(parsed_record.attributes, 0x7)
        self.assertEqual(parsed_record.data, data)
        self.assertTrue(parsed_record.crc_valid)
        self.assertEqual(parsed_record.stored_crc, parsed_record.computed_crc)
        self.assertEqual(parsed_record.data_offset, 8 + 16 + 16 + 4)

    def test_reference_name_header_is_0x2c(self) -> None:
        record = parse_dmpstore(make_setup_record())[0]
        self.assertEqual(record.name, REFERENCE_NAME)
        self.assertEqual(record.guid, REFERENCE_GUID)
        self.assertEqual(record.data_offset, 0x2C)
        self.assertEqual(record.data_size, 0x440)
        self.assertTrue(record.crc_valid)

    def test_multiple_records(self) -> None:
        first = make_generic_record(data=b"one", name="First", guid=uuid.uuid4())
        second = make_generic_record(data=b"second", name="Second", guid=uuid.uuid4())
        parsed = parse_dmpstore(first + second)
        self.assertEqual([record.name for record in parsed], ["First", "Second"])
        self.assertEqual([record.start_offset for record in parsed], [0, len(first)])

    def test_invalid_crc_is_detected(self) -> None:
        blob = bytearray(make_setup_record())
        blob[-1] ^= 0x01
        record = parse_dmpstore(bytes(blob))[0]
        self.assertFalse(record.crc_valid)
        with self.assertRaises(DmpstoreError):
            require_valid_crc([record])

    def test_truncated_file_is_rejected(self) -> None:
        blob = make_setup_record()
        with self.assertRaises(DmpstoreError):
            parse_dmpstore(blob[:-4])
        with self.assertRaises(DmpstoreError):
            parse_dmpstore(b"")

    def test_malformed_name_size_is_rejected(self) -> None:
        blob = bytearray(make_setup_record())
        struct.pack_into("<I", blob, 0, 15)
        with self.assertRaises(DmpstoreError):
            parse_dmpstore(bytes(blob))

    def test_select_record_requires_one_match(self) -> None:
        record = parse_dmpstore(make_setup_record())[0]
        self.assertEqual(select_record([record], name=REFERENCE_NAME, guid=REFERENCE_GUID)[0], 0)
        with self.assertRaises(DmpstoreError):
            select_record([record], name="Other")
        with self.assertRaises(DmpstoreError):
            select_record([record], guid="00000000-0000-0000-0000-000000000000")


class DmpstoreCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.input = self.root / "SaSetup.bin"
        self.input.write_bytes(make_setup_record())

    def test_inspect_shows_metadata_and_peek(self) -> None:
        code, stdout, stderr = run_cli(
            dmpstore_main,
            ["inspect", str(self.input), "--peek", "0xBA", "--peek", "0xC0"],
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("record 1: SaSetup", stdout)
        self.assertIn(str(REFERENCE_GUID), stdout)
        self.assertIn("CRC32:", stdout)
        self.assertIn("0xba", stdout.lower())
        self.assertIn("0x04", stdout)
        self.assertIn("0x02", stdout)
        self.assertIn("valid", stdout)

    def test_inspect_invalid_crc_returns_nonzero(self) -> None:
        broken = bytearray(self.input.read_bytes())
        broken[-1] ^= 0xFF
        broken_path = self.root / "broken.bin"
        broken_path.write_bytes(bytes(broken))
        code, stdout, _ = run_cli(dmpstore_main, ["inspect", str(broken_path)])
        self.assertEqual(code, 1)
        self.assertIn("INVALID", stdout)

    def test_patch_changes_only_requested_byte_and_crc(self) -> None:
        output = self.root / "patched.bin"
        code, stdout, stderr = run_cli(
            dmpstore_main,
            [
                "patch",
                str(self.input),
                str(output),
                "--hii-offset",
                "0xBA",
                "--value",
                "1",
                "--expect",
                "4",
            ],
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("0x4 -> 0x1", stdout)

        before = parse_dmpstore(self.input.read_bytes())[0]
        after = parse_dmpstore(output.read_bytes())[0]
        self.assertTrue(after.crc_valid)
        self.assertEqual(after.header, before.header)
        self.assertEqual(after.data[PRIMARY_OFFSET], 1)
        for offset in range(before.data_size):
            if offset == PRIMARY_OFFSET:
                continue
            self.assertEqual(after.data[offset], before.data[offset])
        self.assertIn("SHA-256", stdout)

    def test_patch_rejects_unexpected_current_value(self) -> None:
        output = self.root / "patched.bin"
        code, _, stderr = run_cli(
            dmpstore_main,
            [
                "patch",
                str(self.input),
                str(output),
                "--hii-offset",
                "0xBA",
                "--value",
                "1",
                "--expect",
                "2",
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("refusing to patch", stderr)
        self.assertFalse(output.exists())

    def test_patch_rejects_existing_output_without_force(self) -> None:
        output = self.root / "patched.bin"
        output.write_bytes(b"existing")
        code, _, stderr = run_cli(
            dmpstore_main,
            [
                "patch",
                str(self.input),
                str(output),
                "--hii-offset",
                "0xBA",
                "--value",
                "1",
                "--expect",
                "4",
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("already exists", stderr)
        self.assertEqual(output.read_bytes(), b"existing")

    def test_patch_refuses_same_input_and_output(self) -> None:
        code, _, stderr = run_cli(
            dmpstore_main,
            [
                "patch",
                str(self.input),
                str(self.input),
                "--hii-offset",
                "0xBA",
                "--value",
                "1",
                "--expect",
                "4",
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("overwrite the input", stderr)

    def test_patch_two_byte_little_endian_field(self) -> None:
        # Exercise the width path on a generic record.
        guid = uuid.UUID("12345678-1234-5678-9abc-def012345678")
        record = build_record("TestVar", guid, b"\x34\x12\x00\x00")
        source = self.root / "generic.bin"
        target = self.root / "generic-out.bin"
        source.write_bytes(record.to_bytes())
        code, _, stderr = run_cli(
            dmpstore_main,
            [
                "patch",
                str(source),
                str(target),
                "--hii-offset",
                "0x0",
                "--size",
                "2",
                "--value",
                "0xABCD",
                "--expect",
                "0x1234",
            ],
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(parse_dmpstore(target.read_bytes())[0].data[:2], b"\xcd\xab")

    def test_patch_requires_selection_for_multiple_records(self) -> None:
        first = make_generic_record(data=b"a", name="First", guid=uuid.uuid4())
        second = make_generic_record(data=b"b", name="Second", guid=uuid.uuid4())
        source = self.root / "multi.bin"
        target = self.root / "out.bin"
        source.write_bytes(first + second)
        common = [
            "patch",
            str(source),
            str(target),
            "--hii-offset",
            "0x0",
            "--value",
            "1",
            "--expect",
            "0x61",
        ]
        code, _, stderr = run_cli(dmpstore_main, common)
        self.assertEqual(code, 2)
        self.assertIn("specify both", stderr)
        code, _, stderr = run_cli(
            dmpstore_main,
            common + ["--name", "First", "--guid", str(parse_dmpstore(first)[0].guid)],
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(parse_dmpstore(target.read_bytes())[0].data, b"\x01")

    def test_inspect_can_use_in_memory_records(self) -> None:
        import io
        from contextlib import redirect_stdout

        record = parse_dmpstore(make_setup_record())[0]
        stream = io.StringIO()
        with redirect_stdout(stream):
            status = inspect_records([record], peeks=[PRIMARY_OFFSET, INTERNAL_OFFSET])
        self.assertEqual(status, 0)
        output = stream.getvalue()
        self.assertIn("0xba", output)
        self.assertIn("0xc0", output)


if __name__ == "__main__":
    unittest.main()
