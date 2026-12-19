#!/usr/bin/env python3
"""Locate setup fields in a text IFR dump.

The input is text produced by a firmware-form extractor from the *user's own*
firmware.  This tool only searches that text; it does not parse firmware
containers or provide extraction tools.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence


VARSTORE_RE = re.compile(
    r'^\s*VarStore(?:Efi)?\s+Guid:\s*([0-9A-Fa-f-]{36}),\s*'
    r'VarStoreId:\s*(0x[0-9A-Fa-f]+),\s*.*?'
    r'Size:\s*(0x[0-9A-Fa-f]+|\d+),\s*Name:\s*"([^"]*)"'
)
FIELD_START_RE = re.compile(
    r'^(?P<indent>\s*)(?P<kind>OneOf|Numeric|CheckBox)\s+Prompt:\s*"(?P<prompt>[^"]*)"'
)
VARSTORE_ID_RE = re.compile(r'VarStoreId:\s*(0x[0-9A-Fa-f]+)')
VAROFFSET_RE = re.compile(r'VarOffset:\s*(0x[0-9A-Fa-f]+)')
FIELD_SIZE_RE = re.compile(r'(?<![\w])Size:\s*(\d+)')
OPTION_RE = re.compile(
    r'OneOfOption\s+Option:\s*"([^"]*)"\s+Value:\s*(0x[0-9A-Fa-f]+|\d+)'
)
END_RE = re.compile(r'^\s*End\s*$')


@dataclass(frozen=True)
class VarStore:
    var_store_id: int
    name: str
    guid: uuid.UUID
    size: int
    line: int


@dataclass(frozen=True)
class Setting:
    prompt: str
    kind: str
    var_store_id: int
    var_offset: int
    bits: int
    options: tuple[tuple[str, int], ...]
    line: int


@dataclass(frozen=True)
class LocatedSetting:
    setting: Setting
    var_store: VarStore | None

    @property
    def var_store_name(self) -> str:
        return self.var_store.name if self.var_store else "<unknown>"

    @property
    def guid(self) -> str:
        return str(self.var_store.guid) if self.var_store else "<unknown>"

    @property
    def var_store_size(self) -> int | None:
        return self.var_store.size if self.var_store else None


def _leading_whitespace(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def _first_int(text: str) -> int:
    return int(text, 0)


def parse_varstores(lines: Sequence[str]) -> dict[int, VarStore]:
    stores: dict[int, VarStore] = {}
    for line_number, line in enumerate(lines, 1):
        match = VARSTORE_RE.match(line)
        if not match:
            continue
        guid_text, id_text, size_text, name = match.groups()
        try:
            guid = uuid.UUID(guid_text)
        except ValueError:
            continue
        var_store_id = _first_int(id_text)
        stores[var_store_id] = VarStore(
            var_store_id=var_store_id,
            name=name,
            guid=guid,
            size=_first_int(size_text),
            line=line_number,
        )
    return stores


def _metadata_on_line(line: str) -> tuple[int, int, int] | None:
    id_match = VARSTORE_ID_RE.search(line)
    offset_match = VAROFFSET_RE.search(line)
    size_match = FIELD_SIZE_RE.search(line)
    if not (id_match and offset_match and size_match):
        return None
    return (
        _first_int(id_match.group(1)),
        _first_int(offset_match.group(1)),
        int(size_match.group(1), 10),
    )


def parse_settings(lines: Sequence[str]) -> list[Setting]:
    settings: list[Setting] = []
    total = len(lines)

    for index, line in enumerate(lines):
        start = FIELD_START_RE.match(line)
        if not start:
            continue
        indent = start.group("indent")
        metadata: tuple[int, int, int] | None = None
        metadata_line = index

        # A field header can include a multi-line Help string.  The metadata
        # (VarStoreId, VarOffset, Size) follows the closing quote.
        for probe in range(index, min(total, index + 200)):
            if probe != index and _leading_whitespace(lines[probe]) == indent:
                candidate = FIELD_START_RE.match(lines[probe])
                if candidate or END_RE.match(lines[probe]):
                    break
            metadata = _metadata_on_line(lines[probe])
            if metadata is not None:
                metadata_line = probe
                break
        if metadata is None:
            continue

        var_store_id, var_offset, bits = metadata
        options: list[tuple[str, int]] = []
        for probe in range(metadata_line + 1, total):
            option_line = lines[probe]
            if _leading_whitespace(option_line) == indent and END_RE.match(option_line):
                break
            if _leading_whitespace(option_line) == indent:
                if FIELD_START_RE.match(option_line):
                    break
                if option_line.lstrip().startswith("OneOf "):
                    break
            option_match = OPTION_RE.search(option_line)
            if option_match:
                option_name, value_text = option_match.groups()
                options.append((option_name, _first_int(value_text)))

        settings.append(
            Setting(
                prompt=start.group("prompt"),
                kind=start.group("kind"),
                var_store_id=var_store_id,
                var_offset=var_offset,
                bits=bits,
                options=tuple(options),
                line=index + 1,
            )
        )
    return settings


def load_ifr(path: Path) -> tuple[list[str], dict[int, VarStore], list[Setting]]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
            text = handle.read()
    except OSError as exc:
        raise OSError(f"cannot read IFR text: {exc}") from exc
    # Split only on LF.  IFR text can contain stray CR bytes inside quoted
    # help strings; treating those as new lines would make reported line
    # numbers disagree with ordinary text editors.
    lines = text.split("\n")
    return lines, parse_varstores(lines), parse_settings(lines)


def find(
    settings: Iterable[Setting],
    stores: dict[int, VarStore],
    queries: Sequence[str],
    *,
    exact: bool = False,
) -> list[LocatedSetting]:
    needles = [query.casefold() for query in queries]
    matches: list[LocatedSetting] = []
    for setting in settings:
        prompt = setting.prompt.casefold()
        if exact:
            wanted = any(prompt == needle for needle in needles)
        else:
            wanted = any(needle in prompt for needle in needles)
        if wanted:
            matches.append(LocatedSetting(setting=setting, var_store=stores.get(setting.var_store_id)))
    return matches


def _format_options(options: Sequence[tuple[str, int]]) -> str:
    if not options:
        return ""
    return "\n" + "\n".join(f"    {name} = {value}" for name, value in options)


def _print_varstores(stores: dict[int, VarStore]) -> None:
    for var_store_id in sorted(stores):
        store = stores[var_store_id]
        print(
            f"0x{var_store_id:04x}  {store.name}  {store.guid}  "
            f"size 0x{store.size:x}"
        )


def _as_json(matches: Sequence[LocatedSetting]) -> str:
    records = []
    for match in matches:
        setting = match.setting
        records.append(
            {
                **asdict(setting),
                "options": [{"name": name, "value": value} for name, value in setting.options],
                "var_store_name": match.var_store_name,
                "guid": match.guid,
                "var_store_size": match.var_store_size,
                "bytes": (setting.bits + 7) // 8,
            }
        )
    return json.dumps({"matches": records}, indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search a text IFR dump for setup fields by Prompt text.",
    )
    parser.add_argument("ifr", type=Path, help="text IFR file from your own firmware")
    parser.add_argument("queries", nargs="*", help="case-insensitive Prompt substrings")
    parser.add_argument("--exact", action="store_true", help="match the full Prompt, case-insensitively")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--varstores", action="store_true", help="list all VarStore definitions")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.queries and not args.varstores:
        parser.error("give at least one query or use --varstores")
    try:
        _, stores, settings = load_ifr(args.ifr)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.varstores:
        _print_varstores(stores)
        if not args.queries:
            return 0

    matches = find(settings, stores, args.queries, exact=args.exact)
    if args.json:
        print(_as_json(matches))
    else:
        for match in matches:
            setting = match.setting
            print(f"{setting.prompt}  [line {setting.line}, {setting.kind}]")
            print(
                f"  varstore: {match.var_store_name} (id 0x{setting.var_store_id:x}, "
                f"GUID {match.guid})"
            )
            print(f"  HII VarOffset: 0x{setting.var_offset:x}")
            print(f"  width: {setting.bits} bits ({(setting.bits + 7) // 8} byte(s))")
            if setting.options:
                print("  options:" + _format_options(setting.options))
            print()
    if not matches:
        print("no matching fields", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
