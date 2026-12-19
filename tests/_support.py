"""Shared test fixtures.  No real firmware or machine data is used here."""

from __future__ import annotations

import io
import sys
import uuid
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Callable, Sequence

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from dmpstore import build_record  # noqa: E402

REFERENCE_NAME = "SaSetup"
REFERENCE_GUID = uuid.UUID("72C5E28C-7783-43A1-8767-FAD73FCCAFA4")
REFERENCE_DATA_SIZE = 0x440
PRIMARY_OFFSET = 0xBA
INTERNAL_OFFSET = 0xC0


def make_setup_data(primary: int = 4, internal: int = 2, size: int = REFERENCE_DATA_SIZE) -> bytes:
    data = bytearray((index * 73 + 19) & 0xFF for index in range(size))
    data[PRIMARY_OFFSET] = primary
    data[INTERNAL_OFFSET] = internal
    return bytes(data)


def make_setup_record(
    primary: int = 4,
    internal: int = 2,
    name: str = REFERENCE_NAME,
    guid: uuid.UUID = REFERENCE_GUID,
    attributes: int = 0x7,
    size: int = REFERENCE_DATA_SIZE,
) -> bytes:
    return build_record(
        name=name,
        guid=guid,
        data=make_setup_data(primary=primary, internal=internal, size=size),
        attributes=attributes,
    ).to_bytes()


def make_generic_record(
    data: bytes = b"\x01\x02\x03\x04",
    name: str = "TestSetup",
    guid: uuid.UUID | None = None,
    attributes: int = 0x7,
) -> bytes:
    return build_record(
        name=name,
        guid=guid or uuid.uuid4(),
        data=data,
        attributes=attributes,
    ).to_bytes()


def run_cli(main: Callable[[Sequence[str] | None], int], arguments: Sequence[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(list(arguments))
    return code, stdout.getvalue(), stderr.getvalue()


def synthetic_ifr() -> str:
    return """Program version: test, Extraction mode: UEFI
FormSet Guid: 00000000-0000-0000-0000-000000000001, Title: "Test", Help: "Test"
\tVarStore Guid: 11111111-2222-3333-4444-555555555555, VarStoreId: 0x2, Size: 0x40, Name: "TestSetup"
\tVarStore Guid: AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE, VarStoreId: 0x7, Size: 0x10, Name: "OtherSetup"
\tForm FormId: 0x1, Title: "Main"
\t\tOneOf Prompt: "Primary Display", Help: "Choose the primary display.", QuestionFlags: 0x10, QuestionId: 0x1, VarStoreId: 0x2, VarOffset: 0xBA, Flags: 0x10, Size: 8, Min: 0x0, Max: 0x4, Step: 0x0
\t\t\tOneOfOption Option: "Auto" Value: 3
\t\t\tOneOfOption Option: "PEG Slot" Value: 1, Default, MfgDefault
\t\tEnd
\t\tOneOf Prompt: "Multi-line Test", Help: "first line
second line
third line", QuestionFlags: 0x10, QuestionId: 0x2, VarStoreId: 0x2, VarOffset: 0x30, Flags: 0x10, Size: 16, Min: 0x0, Max: 0xFFFF, Step: 0x0
\t\t\tOneOfOption Option: "Zero" Value: 0
\t\t\tOneOfOption Option: "One" Value: 1
\t\tEnd
\t\tNumeric Prompt: "Other Setting", Help: "A number in another store.", QuestionFlags: 0x10, QuestionId: 0x3, VarStoreId: 0x7, VarOffset: 0x4, Flags: 0x10, Size: 8, Min: 0x0, Max: 0xFF, Step: 0x1
\t\tEnd
\tEnd
End
"""


def write_minimal_profile(path: Path, primary_expect: int, internal_expect: int) -> None:
    """Write a minimal two-mode profile used by a few unit tests."""

    path.write_text(
        f"""{{
  "schema_version": 1,
  "variable": "{REFERENCE_NAME}",
  "guid": "{REFERENCE_GUID}",
  "data_size": {REFERENCE_DATA_SIZE},
  "modes": {{
    "external": {{
      "description": "test external mode",
      "fields": [
        {{"label": "Primary Display", "hii_offset": "0xBA", "size": 1, "expect": {primary_expect}, "value": 1}},
        {{"label": "Internal Graphics", "hii_offset": "0xC0", "size": 1, "expect": {internal_expect}, "value": 2}}
      ]
    }},
    "default": {{
      "description": "test default mode",
      "fields": [
        {{"label": "Primary Display", "hii_offset": "0xBA", "size": 1, "expect": 1, "value": 4}},
        {{"label": "Internal Graphics", "hii_offset": "0xC0", "size": 1, "expect": 2, "value": 2}}
      ]
    }}
  }}
}}
""",
        encoding="utf-8",
    )
