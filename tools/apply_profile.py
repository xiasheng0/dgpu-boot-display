#!/usr/bin/env python3
"""Apply a named field profile to a dmpstore variable file.

This is deliberately stricter than a generic binary patcher: every edited
field has an expected current value, the record's name/GUID/data size are
checked, and the result is reparsed before it is written.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from dmpstore import (
    DmpstoreError,
    VariableRecord,
    load_single_record,
    parse_dmpstore,
    parse_int,
    require_valid_crc,
    write_atomic,
)


class ProfileError(DmpstoreError):
    """Raised when a profile file or a mode is invalid."""


@dataclass(frozen=True)
class FieldChange:
    label: str
    offset: int
    size: int
    expected: int
    value: int


@dataclass(frozen=True)
class Mode:
    name: str
    description: str
    fields: tuple[FieldChange, ...]


@dataclass(frozen=True)
class ProfileSet:
    variable: str
    guid: uuid.UUID
    data_size: int
    modes: dict[str, Mode]
    path: Path


def _required(mapping: dict[str, Any], key: str, context: str) -> Any:
    if key not in mapping:
        raise ProfileError(f"{context}: missing required key {key!r}")
    return mapping[key]


def _parse_field(raw: Any, context: str) -> FieldChange:
    if not isinstance(raw, dict):
        raise ProfileError(f"{context}: field entry must be an object")
    label = str(raw.get("label", context))
    offset = parse_int(_required(raw, "hii_offset", context), f"{context}.hii_offset")
    size = parse_int(_required(raw, "size", context), f"{context}.size")
    expected = parse_int(_required(raw, "expect", context), f"{context}.expect")
    value = parse_int(_required(raw, "value", context), f"{context}.value")
    if size < 1 or size > 8:
        raise ProfileError(f"{context}: field size must be between 1 and 8 bytes")
    limit = 1 << (8 * size)
    if offset < 0:
        raise ProfileError(f"{context}: hii_offset must not be negative")
    if expected < 0 or expected >= limit:
        raise ProfileError(f"{context}: expect does not fit in {size} byte(s)")
    if value < 0 or value >= limit:
        raise ProfileError(f"{context}: value does not fit in {size} byte(s)")
    return FieldChange(label=label, offset=offset, size=size, expected=expected, value=value)


def load_profile_set(path: Path) -> ProfileSet:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProfileError(f"{path}: invalid JSON: {exc}") from exc
    except OSError as exc:
        raise ProfileError(f"{path}: cannot read profiles: {exc}") from exc

    if not isinstance(raw, dict):
        raise ProfileError(f"{path}: top-level value must be an object")
    if raw.get("schema_version") != 1:
        raise ProfileError(f"{path}: schema_version must be 1")

    variable = _required(raw, "variable", str(path))
    guid_text = _required(raw, "guid", str(path))
    data_size = parse_int(_required(raw, "data_size", str(path)), "data_size")
    if not isinstance(variable, str) or not variable:
        raise ProfileError(f"{path}: variable must be a non-empty string")
    if not isinstance(guid_text, str):
        raise ProfileError(f"{path}: guid must be a string")
    try:
        guid = uuid.UUID(guid_text)
    except ValueError as exc:
        raise ProfileError(f"{path}: invalid GUID: {exc}") from exc
    if data_size <= 0:
        raise ProfileError(f"{path}: data_size must be positive")

    modes_raw = _required(raw, "modes", str(path))
    if not isinstance(modes_raw, dict) or not modes_raw:
        raise ProfileError(f"{path}: modes must be a non-empty object")

    modes: dict[str, Mode] = {}
    for name, mode_raw in modes_raw.items():
        if not isinstance(name, str) or not name:
            raise ProfileError(f"{path}: mode names must be non-empty strings")
        if not isinstance(mode_raw, dict):
            raise ProfileError(f"{path}: mode {name!r} must be an object")
        description = str(mode_raw.get("description", ""))
        fields_raw = _required(mode_raw, "fields", f"{path}: mode {name!r}")
        if not isinstance(fields_raw, list) or not fields_raw:
            raise ProfileError(f"{path}: mode {name!r} must contain a non-empty fields list")
        fields = tuple(
            _parse_field(field, f"{path}: mode {name!r} field {index}")
            for index, field in enumerate(fields_raw, 1)
        )

        ordered = sorted(fields, key=lambda field: field.offset)
        for previous, current in zip(ordered, ordered[1:]):
            if previous.offset + previous.size > current.offset:
                raise ProfileError(f"{path}: mode {name!r} has overlapping fields")

        modes[name] = Mode(name=name, description=description, fields=fields)

    return ProfileSet(variable=variable, guid=guid, data_size=data_size, modes=modes, path=Path(path))


def check_record(record: VariableRecord, profiles: ProfileSet) -> None:
    if record.name != profiles.variable:
        raise ProfileError(
            f"variable name mismatch: file has {record.name!r}, profile expects {profiles.variable!r}"
        )
    if record.guid != profiles.guid:
        raise ProfileError(
            f"variable GUID mismatch: file has {record.guid}, profile expects {profiles.guid}"
        )
    if record.data_size != profiles.data_size:
        raise ProfileError(
            f"data size mismatch: file has {record.data_size} bytes, profile expects {profiles.data_size}"
        )


def apply_mode(record: VariableRecord, mode: Mode) -> tuple[bytes, list[tuple[FieldChange, int, int]]]:
    data = bytearray(record.data)
    transitions: list[tuple[FieldChange, int, int]] = []
    for field in mode.fields:
        if field.offset + field.size > record.data_size:
            raise ProfileError(
                f"field {field.label!r} at HII offset 0x{field.offset:x}+{field.size} "
                f"is outside the {record.data_size}-byte data area"
            )
        current = int.from_bytes(data[field.offset : field.offset + field.size], "little")
        if current != field.expected:
            raise ProfileError(
                f"field {field.label!r} at HII offset 0x{field.offset:x}: "
                f"current value is {current} (0x{current:x}), expected {field.expected} "
                f"(0x{field.expected:x}); refusing to apply"
            )
        data[field.offset : field.offset + field.size] = field.value.to_bytes(field.size, "little")
        transitions.append((field, current, field.value))
    return bytes(data), transitions


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Apply a named profile from a profile JSON file to a dmpstore variable file.",
    )
    parser.add_argument("--profiles", type=Path, required=True, help="profile JSON file")
    parser.add_argument("--input", type=Path, help="current dmpstore variable file")
    parser.add_argument("--mode", help="mode name from the profile file")
    parser.add_argument("--output", type=Path, help="new dmpstore variable file")
    parser.add_argument("--force", action="store_true", help="overwrite an existing output file")
    parser.add_argument("--list", action="store_true", help="list modes and exit")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        profiles = load_profile_set(args.profiles)
        if args.list:
            print(f"{profiles.path}: {profiles.variable} ({profiles.guid})")
            for name in sorted(profiles.modes):
                mode = profiles.modes[name]
                print(f"  {name}: {mode.description or '(no description)'}")
            return 0
        if args.input is None or args.mode is None or args.output is None:
            parser.error("--input, --mode, and --output are required unless --list is used")
        if args.mode not in profiles.modes:
            raise ProfileError(
                f"unknown mode {args.mode!r}; available: " + ", ".join(sorted(profiles.modes))
            )
        input_path = Path(args.input)
        output_path = Path(args.output)
        if input_path.resolve() == output_path.resolve():
            raise ProfileError("refusing to overwrite the input file; choose a new output path")

        record = load_single_record(input_path)
        check_record(record, profiles)
        mode = profiles.modes[args.mode]
        new_data, transitions = apply_mode(record, mode)
        updated = record.with_data(new_data)

        # Reparse the complete output before writing it.  This catches
        # accidental header/CRC mistakes in the code rather than on the laptop.
        blob = updated.to_bytes()
        verify = parse_dmpstore(blob)
        require_valid_crc(verify)
        if len(verify) != 1:
            raise ProfileError("internal validation failed: expected one output record")
        if verify[0].data != new_data:
            raise ProfileError("internal validation failed: output data mismatch")

        write_atomic(output_path, blob, force=args.force)
        print(f"variable: {updated.name} ({updated.guid})")
        print(f"data size: {updated.data_size} bytes")
        print(f"mode: {mode.name}")
        for field, old, new in transitions:
            print(
                f"  {field.label}: HII 0x{field.offset:x} "
                f"0x{old:x} -> 0x{new:x}"
            )
        print(f"output: {output_path} ({len(blob)} bytes)")
        print(f"CRC32: 0x{updated.computed_crc:08x} (valid)")
        print(f"SHA-256: {hashlib.sha256(blob).hexdigest()}")
        return 0
    except (DmpstoreError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
