from __future__ import annotations

import re
import unittest
from pathlib import Path

from _support import ROOT

FORBIDDEN_SUFFIXES = {
    ".bin",
    ".rom",
    ".fd",
    ".efi",
    ".cap",
    ".img",
    ".ifr",
    ".raw",
    ".dump",
    ".dmp",
}
SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".pytest_cache",
    "usb-kit",
    "bios-dumps",
    "var-dumps",
}

# Construct patterns as fragments so this test's own source does not look like
# a host-specific path to the scanner.
HOME_PATTERNS = [
    re.compile(r"/home/" + r"[^/\s]+" + r"/"),
    re.compile(r"/Users/" + r"[^/\s]+" + r"/"),
    re.compile(r"[A-Za-z]:" + r"\\Users\\" + r"[^\\\s]+" + r"\\"),
]
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
MAC = re.compile(r"(?i)\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b")
SERIAL_FIELD = re.compile(
    r"(?i)(serial(?:\s*(?:number|no\.?))?|service\s+tag)\s*[:=]\s*[A-Za-z0-9-]{4,}"
)
MAX_TEXT_BYTES = 1024 * 1024


class RepositoryHygieneTests(unittest.TestCase):
    def iter_files(self):
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT)
            if any(part in SKIP_DIRS for part in relative.parts):
                continue
            yield path, relative

    def test_no_firmware_or_dump_extensions(self) -> None:
        bad = [
            str(relative)
            for path, relative in self.iter_files()
            if path.suffix.lower() in FORBIDDEN_SUFFIXES
        ]
        self.assertEqual(bad, [], f"firmware/dump-like files must not be committed: {bad}")

    def test_text_is_under_size_limit(self) -> None:
        oversized = [
            str(relative)
            for path, relative in self.iter_files()
            if path.stat().st_size > MAX_TEXT_BYTES
        ]
        self.assertEqual(oversized, [], f"large unexpected files: {oversized}")

    def test_no_personal_paths_emails_macs_or_serial_fields(self) -> None:
        findings: list[str] = []
        for path, relative in self.iter_files():
            if path == Path(__file__):
                continue
            if path.stat().st_size > MAX_TEXT_BYTES:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for label, pattern in (
                ("home path", HOME_PATTERNS[0]),
                ("Mac user path", HOME_PATTERNS[1]),
                ("Windows user path", HOME_PATTERNS[2]),
                ("email address", EMAIL),
                ("MAC address", MAC),
                ("serial-number field", SERIAL_FIELD),
            ):
                for match in pattern.finditer(text):
                    line_number = text.count("\n", 0, match.start()) + 1
                    findings.append(f"{relative}:{line_number}: {label}")
        self.assertEqual(findings, [], "potential identifying content:\n" + "\n".join(findings))


if __name__ == "__main__":
    unittest.main()
