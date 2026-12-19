#!/usr/bin/env python3
"""Inspect and edit files written by the UEFI Shell ``dmpstore`` command.

The on-disk format used by EDK2's dmpstore is:

    <Name-Size> <Data-Size> <Name> <GUID> <Attributes> <Data> <CRC32>

This module implements only the variable-file format.  It never talks to
firmware, flashes anything, or writes UEFI variables by itself.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import tempfile
import uuid
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


class DmpstoreError(ValueError):
    """Raised for malformed variable files or invalid edits."""


@dataclass(frozen=True)
class VariableRecord:
    """One dmpstore variable record."""

    name: str
    guid: uuid.UUID
    attributes: int
    header: bytes
    data: bytes
    stored_crc: int
    start_offset: int = 0

    @property
    def data_size(self) -> int:
        return len(self.data)

    @property
    def data_offset(self) -> int:
        """Offset of the data inside this record (the HII VarOffset base)."""
        return len(self.header)

    @property
    def record_size(self) -> int:
        return len(self.header) + len(self.data) + 4

    @property
    def computed_crc(self) -> int:
        return zlib.crc32(self.header + self.data) & 0xFFFFFFFF

    @property
    def crc_valid(self) -> bool:
        return self.computed_crc == self.stored_crc

    @property
    def raw(self) -> bytes:
        return self.header + self.data + struct.pack("<I", self.stored_crc)

    def to_bytes(self) -> bytes:
        return self.header + self.data + struct.pack("<I", self.computed_crc)

    def with_data(self, data: bytes) -> "VariableRecord":
        if len(data) != len(self.data):
            raise DmpstoreError("replacement data changes the variable size")
        return build_record(self.name, self.guid, data, self.attributes)


def _parse_u32(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DmpstoreError(f"{label} must be an integer")
    if value < 0 or value > 0xFFFFFFFF:
        raise DmpstoreError(f"{label} is outside the 32-bit range")
    return value


def build_record(name: str, guid: uuid.UUID, data: bytes, attributes: int = 0x7) -> VariableRecord:
    """Build a valid dmpstore record from its components.

    ``attributes`` is the UEFI variable attribute bitmask.  The common NV,
    boot-service and runtime-service combination is 0x7.
    """

    if not name or "\x00" in name:
        raise DmpstoreError("variable name must be a non-empty string without NULs")
    if not isinstance(guid, uuid.UUID):
        raise DmpstoreError("guid must be a uuid.UUID")
    if not isinstance(data, (bytes, bytearray)):
        raise DmpstoreError("variable data must be bytes")
    _parse_u32(attributes, "attributes")

    name_bytes = name.encode("utf-16-le") + b"\x00\x00"
    header = (
        struct.pack("<II", len(name_bytes), len(data))
        + name_bytes
        + guid.bytes_le
        + struct.pack("<I", attributes)
    )
    crc = zlib.crc32(header + data) & 0xFFFFFFFF
    return VariableRecord(
        name=name,
        guid=guid,
        attributes=attributes,
        header=header,
        data=bytes(data),
        stored_crc=crc,
        start_offset=0,
    )


def parse_dmpstore(blob: bytes) -> list[VariableRecord]:
    """Parse one or more concatenated dmpstore records.

    CRC values are checked and retained but are not required to be valid by
    this function; callers that intend to edit a file must call
    :func:`require_valid_crc`.
    """

    records: list[VariableRecord] = []
    position = 0
    end = len(blob)

    while position < end:
        if end - position < 12:
            raise DmpstoreError(f"truncated dmpstore header at file offset 0x{position:x}")

        name_size, data_size = struct.unpack_from("<II", blob, position)
        if name_size == 0 or name_size % 2 != 0:
            raise DmpstoreError(
                f"invalid Name-Size 0x{name_size:x} at file offset 0x{position:x}"
            )

        header_size = 8 + name_size + 16 + 4
        record_size = header_size + data_size + 4
        if record_size > end - position:
            raise DmpstoreError(
                f"record at file offset 0x{position:x} extends past the end of the file"
            )

        header = blob[position : position + header_size]
        name_bytes = header[8 : 8 + name_size]
        guid_bytes = header[8 + name_size : 8 + name_size + 16]
        attributes = struct.unpack_from("<I", header, 8 + name_size + 16)[0]

        try:
            name = name_bytes.decode("utf-16-le").rstrip("\x00")
            guid = uuid.UUID(bytes_le=guid_bytes)
        except (UnicodeDecodeError, ValueError) as exc:
            raise DmpstoreError(
                f"malformed name/GUID in record at file offset 0x{position:x}: {exc}"
            ) from exc
        if not name:
            raise DmpstoreError(f"empty variable name at file offset 0x{position:x}")

        data_start = position + header_size
        data = blob[data_start : data_start + data_size]
        stored_crc = struct.unpack_from("<I", blob, data_start + data_size)[0]
        records.append(
            VariableRecord(
                name=name,
                guid=guid,
                attributes=attributes,
                header=header,
                data=data,
                stored_crc=stored_crc,
                start_offset=position,
            )
        )
        position += record_size

    if not records:
        raise DmpstoreError("no dmpstore records found")
    return records


def require_valid_crc(records: Iterable[VariableRecord]) -> None:
    for index, record in enumerate(records, 1):
        if not record.crc_valid:
            raise DmpstoreError(
                f"record {index} ({record.name}) has an invalid CRC32 "
                f"(stored 0x{record.stored_crc:08x}, computed 0x{record.computed_crc:08x})"
            )


def select_record(
    records: Sequence[VariableRecord],
    name: str | None = None,
    guid: str | uuid.UUID | None = None,
) -> tuple[int, VariableRecord]:
    """Select exactly one record, optionally by name and/or GUID."""

    wanted_guid: uuid.UUID | None
    if guid is None:
        wanted_guid = None
    elif isinstance(guid, uuid.UUID):
        wanted_guid = guid
    else:
        try:
            wanted_guid = uuid.UUID(str(guid))
        except ValueError as exc:
            raise DmpstoreError(f"invalid GUID {guid!r}") from exc

    matches = [
        (index, record)
        for index, record in enumerate(records)
        if (name is None or record.name == name)
        and (wanted_guid is None or record.guid == wanted_guid)
    ]
    if not matches:
        criteria = []
        if name is not None:
            criteria.append(f"name={name!r}")
        if wanted_guid is not None:
            criteria.append(f"guid={wanted_guid}")
        raise DmpstoreError("no matching variable record (" + ", ".join(criteria) + ")")
    if len(matches) > 1:
        raise DmpstoreError(
            f"{len(matches)} records match; specify both --name and --guid"
        )
    return matches[0]


def parse_int(value: object, label: str = "value") -> int:
    if isinstance(value, bool):
        raise DmpstoreError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError as exc:
            raise DmpstoreError(f"invalid integer for {label}: {value!r}") from exc
    raise DmpstoreError(f"{label} must be an integer or integer string")


def _encode_int(value: object, size: int, label: str) -> bytes:
    number = parse_int(value, label)
    if size < 1 or size > 8:
        raise DmpstoreError("field size must be between 1 and 8 bytes")
    if number < 0 or number >= 1 << (8 * size):
        raise DmpstoreError(f"{label} does not fit in {size} byte(s)")
    return number.to_bytes(size, "little")


def _read_int(data: bytes, offset: int, size: int) -> int:
    return int.from_bytes(data[offset : offset + size], "little")


def write_atomic(path: Path, data: bytes, force: bool = False) -> None:
    """Write a new file atomically; refuse to overwrite unless forced."""

    path = Path(path)
    if path.exists() and not force:
        raise DmpstoreError(f"output already exists: {path} (use --force to overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def read_records(path: Path) -> tuple[bytes, list[VariableRecord]]:
    blob = Path(path).read_bytes()
    return blob, parse_dmpstore(blob)


def load_single_record(path: Path) -> VariableRecord:
    _, records = read_records(path)
    require_valid_crc(records)
    if len(records) != 1:
        raise DmpstoreError(
            f"{path} contains {len(records)} variable records; expected exactly one"
        )
    return records[0]


def inspect_records(
    records: Sequence[VariableRecord], peeks: Iterable[int] = ()
) -> int:
    invalid = 0
    peek_list = list(peeks)
    for index, record in enumerate(records, 1):
        print(f"record {index}: {record.name}")
        print(f"  GUID:        {record.guid}")
        print(f"  attributes:  0x{record.attributes:08x}")
        print(f"  data size:   {record.data_size} bytes (0x{record.data_size:x})")
        print(f"  record size: {record.record_size} bytes")
        print(f"  HII VarOffset base: 0x{record.start_offset + record.data_offset:x} (file offset)")
        print(f"  data offset within record: 0x{record.data_offset:x}")
        print(
            "  CRC32:       "
            f"0x{record.stored_crc:08x} "
            f"({'valid' if record.crc_valid else 'INVALID'})"
        )
        print(f"  data SHA-256: {hashlib.sha256(record.data).hexdigest()}")
        for offset in peek_list:
            if offset < 0 or offset >= record.data_size:
                print(f"  HII offset 0x{offset:x}: out of range")
                invalid = 1
            else:
                print(
                    f"  HII offset 0x{offset:x} (file 0x{record.start_offset + record.data_offset + offset:x}): "
                    f"0x{record.data[offset]:02x}"
                )
        if not record.crc_valid:
            invalid = 1
    return invalid


def _load_and_select(
    path: Path,
    name: str | None,
    guid: str | None,
) -> tuple[list[VariableRecord], int, VariableRecord]:
    _, records = read_records(path)
    require_valid_crc(records)
    index, record = select_record(records, name=name, guid=guid)
    return records, index, record


def command_inspect(args: argparse.Namespace) -> int:
    _, records = read_records(args.path)
    peeks = [parse_int(value, "--peek") for value in args.peek]
    invalid = inspect_records(records, peeks)
    return 1 if invalid else 0


def command_patch(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    output_path = Path(args.output)
    if input_path.resolve() == output_path.resolve():
        raise DmpstoreError("refusing to overwrite the input file; choose a new output path")

    records, index, record = _load_and_select(input_path, args.name, args.guid)
    size = parse_int(args.size, "--size")
    offset = parse_int(args.hii_offset, "--hii-offset")
    value = _encode_int(args.value, size, "--value")
    expected = _encode_int(args.expect, size, "--expect")

    if offset < 0 or offset + size > record.data_size:
        raise DmpstoreError(
            f"field 0x{offset:x}+{size} is outside the 0x{record.data_size:x}-byte data area"
        )
    current = record.data[offset : offset + size]
    if current != expected:
        raise DmpstoreError(
            f"current value at HII offset 0x{offset:x} is 0x{_read_int(record.data, offset, size):x}, "
            f"not expected 0x{_read_int(expected, 0, size):x}; refusing to patch"
        )

    new_data = bytearray(record.data)
    new_data[offset : offset + size] = value
    updated = record.with_data(bytes(new_data))

    serialized = [
        (item.with_data(new_data) if position == index else item).to_bytes()
        for position, item in enumerate(records)
    ]
    blob = b"".join(serialized)

    check = parse_dmpstore(blob)
    require_valid_crc(check)
    if len(check) != len(records) or check[index].data[offset : offset + size] != value:
        raise DmpstoreError("internal validation of the patched file failed")

    write_atomic(output_path, blob, force=args.force)
    print(f"{record.name} ({record.guid})")
    print(
        f"  HII offset 0x{offset:x}: "
        f"0x{_read_int(current, 0, size):x} -> 0x{_read_int(value, 0, size):x}"
    )
    print(f"  wrote: {output_path} ({len(blob)} bytes)")
    print(f"  SHA-256: {hashlib.sha256(blob).hexdigest()}")
    return 0


def _construct_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect or patch EDK2 dmpstore variable files.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect = subparsers.add_parser("inspect", help="show records and CRC status")
    inspect.add_argument("path", type=Path)
    inspect.add_argument(
        "--peek",
        action="append",
        default=[],
        metavar="HII_OFFSET",
        help="print one byte at this HII VarOffset (repeatable)",
    )
    inspect.set_defaults(func=command_inspect)

    patch = subparsers.add_parser("patch", help="change one integer field")
    patch.add_argument("input", type=Path)
    patch.add_argument("output", type=Path)
    patch.add_argument("--hii-offset", required=True, help="HII VarOffset, e.g. 0xBA")
    patch.add_argument("--size", default="1", help="field width in bytes (default: 1)")
    patch.add_argument("--value", required=True, help="new integer value")
    patch.add_argument("--expect", required=True, help="current integer value")
    patch.add_argument("--name", help="variable name (required for multi-record files)")
    patch.add_argument("--guid", help="variable GUID (required for multi-record files)")
    patch.add_argument("--force", action="store_true", help="overwrite an existing output file")
    patch.set_defaults(func=command_patch)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _construct_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (DmpstoreError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
