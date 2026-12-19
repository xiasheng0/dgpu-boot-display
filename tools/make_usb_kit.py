#!/usr/bin/env python3
"""Build a small UEFI Shell USB kit for switching one setup variable."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Sequence

from dmpstore import (
    DmpstoreError,
    VariableRecord,
    load_single_record,
)

MARKER_NAME = "kit.marker"
VALID_VARIABLE = re.compile(r"[A-Za-z0-9_]+")


class KitError(DmpstoreError):
    """Raised when kit inputs or the output directory are invalid."""


def _load_mode_file(path: Path, variable: str, guid: uuid.UUID) -> tuple[VariableRecord, bytes]:
    blob = Path(path).read_bytes()
    record = load_single_record(Path(path))
    if record.name != variable:
        raise KitError(
            f"{path}: variable name is {record.name!r}, expected {variable!r}"
        )
    if record.guid != guid:
        raise KitError(f"{path}: variable GUID is {record.guid}, expected {guid}")
    return record, blob


def _guid_text(guid: uuid.UUID) -> str:
    return str(guid).upper()


def _find_block(target: str, variable: str, guid: uuid.UUID, action: list[str], after: list[str]) -> str:
    guid_text = _guid_text(guid)
    lines = [
        "@echo -off",
        "echo dgpu-boot-display USB kit",
        "for %a in fs0 fs1 fs2 fs3 fs4 fs5 fs6 fs7 fs8 fs9",
        f"  if exist %a:\\{target} then",
        "    %a:",
        "    goto found",
        "  endif",
        "endfor",
        "echo Kit file not found: " + target,
        "goto done",
        ":found",
        *action,
        f"dmpstore -s {after[0]} -guid {guid_text} {variable}",
        *after[1:],
        ":done",
        "",
    ]
    return "\n".join(lines)


def _status_script(variable: str, guid: uuid.UUID) -> str:
    return _find_block(
        MARKER_NAME,
        variable,
        guid,
        ["echo Action: read-only dump. No variables are written."],
        ["current.bin", "echo Done. current.bin contains the current value."],
    )


def _apply_script(mode: str, variable: str, guid: uuid.UUID) -> str:
    return _find_block(
        f"mode-{mode}.bin",
        variable,
        guid,
        [
            f"echo Action: apply {mode} mode.",
            f"dmpstore -l mode-{mode}.bin -guid {_guid_text(guid)}",
        ],
        [
            f"verify-{mode}.bin",
            f"echo Done. Readback: verify-{mode}.bin.",
            "echo Power off, remove the USB, then cold-boot normally.",
        ],
    )


def _restore_current_script(variable: str, guid: uuid.UUID) -> str:
    lines = [
        "@echo -off",
        "echo dgpu-boot-display USB kit",
        "for %a in fs0 fs1 fs2 fs3 fs4 fs5 fs6 fs7 fs8 fs9",
        f"  if exist %a:\\{MARKER_NAME} then",
        "    %a:",
        "    goto found",
        "  endif",
        "endfor",
        "echo Kit file not found: " + MARKER_NAME,
        "goto done",
        ":found",
        "if not exist current.bin then",
        "  echo current.bin is missing. Run a read-only dump first.",
        "  goto done",
        "endif",
        "echo Action: restore the snapshot in current.bin.",
        f"dmpstore -l current.bin -guid {_guid_text(guid)}",
        f"dmpstore -s verify-current.bin -guid {_guid_text(guid)} {variable}",
        "echo Done. Readback: verify-current.bin.",
        "echo Power off, remove the USB, then cold-boot normally.",
        ":done",
        "",
    ]
    return "\n".join(lines)


def _kit_readme(
    variable: str,
    guid: uuid.UUID,
    modes: list[str],
    mode_hashes: dict[str, str],
) -> str:
    lines = [
        "dgpu-boot-display USB kit",
        "==========================",
        "",
        f"Variable: {variable}",
        f"GUID:     {_guid_text(guid)}",
        "",
        "This kit contains UEFI Shell scripts and NVRAM variable files.",
        "It does NOT contain a UEFI Shell, dmpstore, vendor firmware, or a BIOS image.",
        "Put these files in the root of a FAT32 USB stick that already has a UEFI Shell",
        "whose dmpstore command is available.",
        "",
        "The default startup.nsh is read-only: it dumps the current variable to current.bin.",
        "",
        "To apply a mode, copy the corresponding script over startup.nsh before booting:",
    ]
    for mode in modes:
        lines.append(f"  apply-{mode}.nsh  ->  startup.nsh")
    lines += [
        "",
        "After the UEFI Shell prints Done: power off, remove the USB, then cold-boot",
        "normally. Do not leave an apply script as startup.nsh for a recovery boot.",
        "",
        "To restore the value captured by the read-only dump, run restore-current.nsh.",
        "The verify-*.bin files are readbacks produced after a write. Compare them with",
        "their source mode-*.bin files on the host using SHA-256.",
        "",
        "Mode binaries and SHA-256:",
    ]
    for mode in modes:
        lines.append(f"  mode-{mode}.bin  {mode_hashes[mode]}")
    lines += [
        "",
        "This kit changes setup variables in NVRAM only. Read the repository",
        "DISCLAIMER.md and docs/safety.md before using it. Offsets and available",
        "modes are firmware-specific; do not copy a kit to another machine.",
        "",
    ]
    return "\n".join(lines)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate a UEFI Shell USB kit for one setup variable.",
    )
    parser.add_argument("--var", required=True, help="UEFI variable name, e.g. SaSetup")
    parser.add_argument("--guid", required=True, help="variable vendor GUID")
    parser.add_argument("--external", type=Path, help="dmpstore file for the external-display mode")
    parser.add_argument(
        "--default",
        dest="default_file",
        type=Path,
        help="dmpstore file for the default mode",
    )
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if not VALID_VARIABLE.fullmatch(args.var):
            raise KitError(
                "variable name must match [A-Za-z0-9_]+. Quote-free UEFI Shell names are required."
            )
        try:
            guid = uuid.UUID(args.guid)
        except ValueError as exc:
            raise KitError(f"invalid GUID: {exc}") from exc
        if args.external is None and args.default_file is None:
            raise KitError("at least one of --external or --default is required")

        records: dict[str, VariableRecord] = {}
        blobs: dict[str, bytes] = {}
        if args.external is not None:
            records["external"], blobs["external"] = _load_mode_file(
                args.external, args.var, guid
            )
        if args.default_file is not None:
            records["default"], blobs["default"] = _load_mode_file(
                args.default_file, args.var, guid
            )

        data_sizes = {record.data_size for record in records.values()}
        if len(data_sizes) != 1:
            raise KitError(f"mode files disagree on data size: {sorted(data_sizes)}")
        attributes = {record.attributes for record in records.values()}
        if len(attributes) != 1:
            raise KitError(f"mode files disagree on variable attributes: {sorted(attributes)}")
        # If the variable exists, its current value is not necessarily in this
        # file; the mode binaries are expected to be complete records.

        modes = list(records)
        mode_hashes = {name: _sha256(blobs[name]) for name in modes}

        out_dir = Path(args.out)
        if out_dir.exists():
            raise KitError(f"output directory already exists: {out_dir}")
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(
            tempfile.mkdtemp(prefix=f".{out_dir.name}.", dir=str(out_dir.parent))
        )
        try:
            (temporary / MARKER_NAME).write_text(
                "dgpu-boot-display UEFI kit\n", encoding="ascii"
            )
            (temporary / "status.nsh").write_text(
                _status_script(args.var, guid), encoding="ascii"
            )
            (temporary / "startup.nsh").write_text(
                _status_script(args.var, guid), encoding="ascii"
            )
            (temporary / "restore-current.nsh").write_text(
                _restore_current_script(args.var, guid), encoding="ascii"
            )
            for mode in modes:
                (temporary / f"mode-{mode}.bin").write_bytes(blobs[mode])
                (temporary / f"apply-{mode}.nsh").write_text(
                    _apply_script(mode, args.var, guid), encoding="ascii"
                )
            (temporary / "README.txt").write_text(
                _kit_readme(args.var, guid, modes, mode_hashes), encoding="ascii"
            )
            checksum_lines = [
                f"{mode_hashes[mode]}  mode-{mode}.bin" for mode in modes
            ]
            (temporary / "SHA256SUMS").write_text(
                "\n".join(checksum_lines) + "\n", encoding="ascii"
            )
            os.chmod(temporary, 0o755)
            os.replace(temporary, out_dir)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise

        print(f"wrote kit: {out_dir}")
        print(f"variable: {args.var} ({_guid_text(guid)})")
        for mode in modes:
            print(f"  mode-{mode}.bin: {mode_hashes[mode]}")
        print("default startup.nsh: read-only status script")
        return 0
    except (DmpstoreError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
