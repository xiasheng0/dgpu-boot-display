from __future__ import annotations

import hashlib
import tempfile
import unittest
import uuid
from pathlib import Path

from _support import (
    REFERENCE_GUID,
    REFERENCE_NAME,
    make_setup_record,
    run_cli,
)
from dmpstore import build_record
from make_usb_kit import main as kit_main


class UsbKitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.factory = self.root / "factory.bin"
        self.external = self.root / "external.bin"
        self.factory.write_bytes(make_setup_record(primary=4, internal=2))
        self.external.write_bytes(make_setup_record(primary=1, internal=2))
        self.out = self.root / "kit"

    def build(self, *extra: str) -> tuple[int, str, str]:
        arguments = [
            "--var",
            REFERENCE_NAME,
            "--guid",
            str(REFERENCE_GUID),
            "--external",
            str(self.external),
            "--default",
            str(self.factory),
            "--out",
            str(self.out),
        ]
        arguments.extend(extra)
        return run_cli(kit_main, arguments)

    def test_build_creates_expected_files(self) -> None:
        code, stdout, stderr = self.build()
        self.assertEqual(code, 0, stderr)
        self.assertIn("wrote kit", stdout)
        expected = {
            "README.txt",
            "SHA256SUMS",
            "kit.marker",
            "status.nsh",
            "startup.nsh",
            "restore-current.nsh",
            "apply-external.nsh",
            "apply-default.nsh",
            "mode-external.bin",
            "mode-default.bin",
        }
        self.assertEqual({path.name for path in self.out.iterdir()}, expected)
        self.assertEqual((self.out / "startup.nsh").read_bytes(), (self.out / "status.nsh").read_bytes())
        self.assertEqual((self.out / "mode-external.bin").read_bytes(), self.external.read_bytes())
        self.assertEqual((self.out / "mode-default.bin").read_bytes(), self.factory.read_bytes())

    def test_guid_is_uppercase_and_dmpstore_uses_guid(self) -> None:
        code, _, stderr = self.build()
        self.assertEqual(code, 0, stderr)
        status = (self.out / "status.nsh").read_text(encoding="ascii")
        apply_external = (self.out / "apply-external.nsh").read_text(encoding="ascii")
        self.assertIn(str(REFERENCE_GUID).upper(), status)
        self.assertIn("dmpstore -s current.bin", status)
        self.assertIn("SaSetup", status)
        self.assertIn(str(REFERENCE_GUID).upper(), apply_external)
        self.assertIn("dmpstore -l mode-external.bin", apply_external)
        self.assertIn("dmpstore -s verify-external.bin", apply_external)

    def test_startup_is_read_only_status(self) -> None:
        code, _, stderr = self.build()
        self.assertEqual(code, 0, stderr)
        startup = (self.out / "startup.nsh").read_text(encoding="ascii")
        self.assertIn("read-only dump", startup)
        self.assertNotIn("dmpstore -l", startup)
        self.assertIn("current.bin", startup)

    def test_checksums_match_mode_files(self) -> None:
        code, _, stderr = self.build()
        self.assertEqual(code, 0, stderr)
        sums = {}
        for line in (self.out / "SHA256SUMS").read_text(encoding="ascii").splitlines():
            digest, name = line.split()
            sums[name] = digest
        self.assertEqual(sums["mode-external.bin"], hashlib.sha256(self.external.read_bytes()).hexdigest())
        self.assertEqual(sums["mode-default.bin"], hashlib.sha256(self.factory.read_bytes()).hexdigest())

    def test_readme_has_no_absolute_temp_paths(self) -> None:
        code, _, stderr = self.build()
        self.assertEqual(code, 0, stderr)
        readme = (self.out / "README.txt").read_text(encoding="ascii")
        self.assertNotIn(str(self.root), readme)
        self.assertIn("does NOT contain a UEFI Shell", readme)
        self.assertIn("apply-default.nsh", readme)

    def test_external_only_kit(self) -> None:
        arguments = [
            "--var",
            REFERENCE_NAME,
            "--guid",
            str(REFERENCE_GUID),
            "--external",
            str(self.external),
            "--out",
            str(self.out),
        ]
        code, stdout, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 0, stderr)
        self.assertIn("mode-external.bin", stdout)
        self.assertFalse((self.out / "mode-default.bin").exists())
        self.assertFalse((self.out / "apply-default.nsh").exists())

    def test_existing_output_directory_is_rejected(self) -> None:
        self.out.mkdir()
        (self.out / "keep.txt").write_text("keep", encoding="ascii")
        code, _, stderr = self.build()
        self.assertEqual(code, 2)
        self.assertIn("already exists", stderr)
        self.assertEqual((self.out / "keep.txt").read_text(encoding="ascii"), "keep")

    def test_wrong_variable_name_is_rejected(self) -> None:
        arguments = [
            "--var",
            "OtherVar",
            "--guid",
            str(REFERENCE_GUID),
            "--external",
            str(self.external),
            "--out",
            str(self.out),
        ]
        code, _, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("variable name", stderr)
        self.assertFalse(self.out.exists())

    def test_wrong_guid_is_rejected(self) -> None:
        arguments = [
            "--var",
            REFERENCE_NAME,
            "--guid",
            str(uuid.uuid4()),
            "--external",
            str(self.external),
            "--out",
            str(self.out),
        ]
        code, _, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("variable GUID", stderr)
        self.assertFalse(self.out.exists())

    def test_data_size_mismatch_is_rejected(self) -> None:
        other = self.root / "other-size.bin"
        other.write_bytes(
            build_record(REFERENCE_NAME, REFERENCE_GUID, bytes(0x43F), attributes=0x7).to_bytes()
        )
        arguments = [
            "--var",
            REFERENCE_NAME,
            "--guid",
            str(REFERENCE_GUID),
            "--external",
            str(self.external),
            "--default",
            str(other),
            "--out",
            str(self.out),
        ]
        code, _, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("disagree on data size", stderr)
        self.assertFalse(self.out.exists())

    def test_attribute_mismatch_is_rejected(self) -> None:
        other = self.root / "other-attrs.bin"
        other.write_bytes(make_setup_record(attributes=0x6))
        arguments = [
            "--var",
            REFERENCE_NAME,
            "--guid",
            str(REFERENCE_GUID),
            "--external",
            str(self.external),
            "--default",
            str(other),
            "--out",
            str(self.out),
        ]
        code, _, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("disagree on variable attributes", stderr)

    def test_invalid_variable_name_is_rejected(self) -> None:
        arguments = [
            "--var",
            "Bad Name",
            "--guid",
            str(REFERENCE_GUID),
            "--external",
            str(self.external),
            "--out",
            str(self.out),
        ]
        code, _, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("must match", stderr)

    def test_no_mode_is_rejected(self) -> None:
        arguments = [
            "--var",
            REFERENCE_NAME,
            "--guid",
            str(REFERENCE_GUID),
            "--out",
            str(self.out),
        ]
        code, _, stderr = run_cli(kit_main, arguments)
        self.assertEqual(code, 2)
        self.assertIn("at least one", stderr)


if __name__ == "__main__":
    unittest.main()
