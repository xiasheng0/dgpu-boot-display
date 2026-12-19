from __future__ import annotations

import json
import tempfile
import unittest
import uuid
from pathlib import Path

from _support import (
    INTERNAL_OFFSET,
    PRIMARY_OFFSET,
    REFERENCE_GUID,
    REFERENCE_NAME,
    ROOT,
    make_generic_record,
    make_setup_record,
    run_cli,
    write_minimal_profile,
)
from apply_profile import main as apply_main
from dmpstore import parse_dmpstore


class ApplyProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.profile = ROOT / "examples" / "tigerlake-hybrid-reference" / "profiles.json"
        if not self.profile.exists():
            self.skipTest("reference profile is not present")
        self.factory = self.root / "factory.bin"
        self.factory.write_bytes(make_setup_record(primary=4, internal=2))
        self.external = self.root / "external.bin"
        self.external.write_bytes(make_setup_record(primary=1, internal=2))

    def test_list_modes(self) -> None:
        code, stdout, stderr = run_cli(apply_main, ["--profiles", str(self.profile), "--list"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("external", stdout)
        self.assertIn("default", stdout)
        self.assertIn(REFERENCE_NAME, stdout)

    def test_apply_external_changes_only_target_bytes(self) -> None:
        output = self.root / "trial1.bin"
        code, stdout, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(self.factory),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(output),
            ],
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("Primary Display", stdout)
        self.assertIn("0x4 -> 0x1", stdout)

        before = parse_dmpstore(self.factory.read_bytes())[0]
        after = parse_dmpstore(output.read_bytes())[0]
        self.assertTrue(after.crc_valid)
        self.assertEqual(after.header, before.header)
        self.assertEqual(after.data[PRIMARY_OFFSET], 1)
        self.assertEqual(after.data[INTERNAL_OFFSET], 2)
        for offset in range(before.data_size):
            if offset in (PRIMARY_OFFSET, INTERNAL_OFFSET):
                continue
            self.assertEqual(after.data[offset], before.data[offset])

    def test_default_mode_round_trips(self) -> None:
        output = self.root / "default.bin"
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(self.external),
                "--profiles",
                str(self.profile),
                "--mode",
                "default",
                "--output",
                str(output),
            ],
        )
        self.assertEqual(code, 0, stderr)
        result = parse_dmpstore(output.read_bytes())[0]
        self.assertEqual(result.data[PRIMARY_OFFSET], 4)
        self.assertEqual(result.data[INTERNAL_OFFSET], 2)
        self.assertEqual(output.read_bytes(), self.factory.read_bytes())

    def test_mismatch_refuses_and_writes_nothing(self) -> None:
        # A valid but unexpected state (HG + Enabled) must not be silently
        # rewritten by the external profile.
        wrong = self.root / "wrong.bin"
        wrong.write_bytes(make_setup_record(primary=4, internal=1))
        output = self.root / "out.bin"
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(wrong),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(output),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("Internal Graphics", stderr)
        self.assertIn("refusing to apply", stderr)
        self.assertFalse(output.exists())

    def test_wrong_variable_name_is_rejected(self) -> None:
        source = self.root / "wrong-name.bin"
        source.write_bytes(make_setup_record(name="OtherSetup"))
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(source),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("variable name mismatch", stderr)

    def test_wrong_guid_is_rejected(self) -> None:
        source = self.root / "wrong-guid.bin"
        source.write_bytes(make_setup_record(guid=uuid.uuid4()))
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(source),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("GUID mismatch", stderr)

    def test_wrong_data_size_is_rejected(self) -> None:
        source = self.root / "wrong-size.bin"
        source.write_bytes(make_setup_record(size=0x43F))
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(source),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("data size mismatch", stderr)

    def test_invalid_crc_input_is_rejected(self) -> None:
        broken = bytearray(self.factory.read_bytes())
        broken[-1] ^= 0xFF
        source = self.root / "broken.bin"
        source.write_bytes(bytes(broken))
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(source),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("CRC32", stderr)

    def test_existing_output_requires_force(self) -> None:
        output = self.root / "out.bin"
        output.write_bytes(b"keep")
        arguments = [
            "--input",
            str(self.factory),
            "--profiles",
            str(self.profile),
            "--mode",
            "external",
            "--output",
            str(output),
        ]
        code, _, stderr = run_cli(apply_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("already exists", stderr)
        self.assertEqual(output.read_bytes(), b"keep")
        code, _, stderr = run_cli(apply_main, arguments + ["--force"])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(parse_dmpstore(output.read_bytes())[0].data[PRIMARY_OFFSET], 1)

    def test_same_input_output_is_rejected(self) -> None:
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(self.factory),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(self.factory),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("overwrite the input", stderr)

    def test_multiple_records_are_rejected(self) -> None:
        first = make_setup_record(primary=4, internal=2)
        second = make_generic_record(data=b"extra", name="Extra", guid=uuid.uuid4())
        source = self.root / "multi.bin"
        source.write_bytes(first + second)
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(source),
                "--profiles",
                str(self.profile),
                "--mode",
                "external",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("expected exactly one", stderr)

    def test_overlapping_profile_fields_are_rejected(self) -> None:
        bad = {
            "schema_version": 1,
            "variable": REFERENCE_NAME,
            "guid": str(REFERENCE_GUID),
            "data_size": 0x440,
            "modes": {
                "bad": {
                    "fields": [
                        {"label": "A", "hii_offset": "0xBA", "size": 1, "expect": 4, "value": 1},
                        {"label": "B", "hii_offset": "0xBA", "size": 1, "expect": 4, "value": 2},
                    ]
                }
            },
        }
        profile = self.root / "bad.json"
        profile.write_text(json.dumps(bad), encoding="utf-8")
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(self.factory),
                "--profiles",
                str(profile),
                "--mode",
                "bad",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("overlapping", stderr)

    def test_unknown_mode_is_rejected(self) -> None:
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(self.factory),
                "--profiles",
                str(self.profile),
                "--mode",
                "no-such-mode",
                "--output",
                str(self.root / "out.bin"),
            ],
        )
        self.assertEqual(code, 2)
        self.assertIn("unknown mode", stderr)

    def test_minimal_custom_profile(self) -> None:
        profile = self.root / "minimal.json"
        write_minimal_profile(profile, primary_expect=4, internal_expect=2)
        output = self.root / "out.bin"
        code, _, stderr = run_cli(
            apply_main,
            [
                "--input",
                str(self.factory),
                "--profiles",
                str(profile),
                "--mode",
                "external",
                "--output",
                str(output),
            ],
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(parse_dmpstore(output.read_bytes())[0].data[PRIMARY_OFFSET], 1)


if __name__ == "__main__":
    unittest.main()
