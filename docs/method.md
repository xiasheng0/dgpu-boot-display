# Method

This page explains the full workflow behind the tools. It is written for a reader who can boot a UEFI Shell and analyze their own firmware's setup forms. It is not a universal recipe: the setup variable and offsets must be confirmed on the target machine.

## 1. Confirm the display topology

A hybrid laptop can route the internal panel and the external connectors in several ways:

- internal panel on the iGPU, external connectors on the dGPU;
- both on the iGPU;
- both on the dGPU;
- through a hardware MUX that changes the routing.

This project targets cases where the external connectors are dGPU-wired and the firmware primary-display policy controls the pre-OS console. If the platform has a MUX or a firmware display-mode switch, characterize that behavior separately; it may override the setup field. Check the topology rather than assuming from the laptop's marketing name:

```bash
lspci -nnk | grep -A3 -E 'VGA|3D'
```

With the external monitor connected in the OS, inspect the DRM connectors:

```bash
for status in /sys/class/drm/card*-*/status; do
    printf '%s ' "$status"
    cat "$status"
done
```

If the external connector belongs to the iGPU, changing a "Primary Display" setup field may not help. If the platform has a hardware MUX, vendor-specific graphics-mode behavior may override the setup field.

Boot-stage behavior is different from OS-stage behavior. A monitor that works after the NVIDIA/AMD driver loads is not proof that the firmware initializes its GOP during POST. The vendor logo and GRUB are drawn before those drivers exist.

## 2. Identify the setup fields

The exact IFR text depends on the firmware and extractor. Use your own firmware's setup form definitions and search for the display-related prompts. The helper searches text produced by a form extractor; it does not extract firmware containers:

```bash
python3 tools/ifr_find.py setup.ifr.txt "Primary Display" "Internal Graphics"
```

For the reference platform the relevant output is:

| Prompt | Type | VarStore | HII VarOffset | Field width | Options |
|---|---|---|---:|---:|---|
| Primary Display | OneOf | `SaSetup` (`VarStoreId 0x6`) | `0xBA` | 8 bits | Auto=3, IGFX=0, PEG Slot=1, PCH PCI=2, HG=4 |
| Internal Graphics | OneOf | `SaSetup` (`VarStoreId 0x6`) | `0xC0` | 8 bits | Auto=2, Disabled=0, Enabled=1 |

The store identity is part of the field's identity:

- variable name: `SaSetup`
- vendor GUID: `72C5E28C-7783-43A1-8767-FAD73FCCAFA4`
- data size: `0x440` bytes

The same prompt name in another firmware may have different offsets, widths, or option numbers. Do not copy a profile unless all of these match.

Some useful fields are not displayed in the vendor UI. Finding them in the HII form definition means they are still ordinary setup variables; it does not mean a firmware protection has been bypassed.

## 3. Capture the current variable

Use the UEFI Shell command (the UEFI Shell and `dmpstore` are not included in this repository):

```text
dmpstore -s SaSetup.bin -guid 72C5E28C-7783-43A1-8767-FAD73FCCAFA4 SaSetup
```

On the tested shell, omitting `-guid` made a request for the non-default `SaSetup` store return no result. Keep the unmodified file as your baseline.

Validate it on the host:

```bash
python3 tools/dmpstore.py inspect SaSetup.bin --peek 0xBA --peek 0xC0
```

The important parts of the output are the record count, variable name/GUID, data size, CRC state, and the bytes at the HII offsets. "Data offset" in the output is the file offset where HII offset 0 begins; it is not the same as an HII `VarOffset`.

## 4. Understand the dmpstore file format

EDK2's `dmpstore` saves variables using a sequence of variable records. From the EDK2 change that added the format:

```text
<File>     := <Variable>+
<Variable> := <Name-Size> <Data-Size> <Name> <GUID> <Attributes> <Data> <Crc32>
```

Source: [EDK2 commit 7e63fc9de941fd4e7d075feb5267f5cf96a80d45](https://github.com/tianocore/edk2/commit/7e63fc9de941fd4e7d075feb5267f5cf96a80d45).

For the seven-character name `SaSetup` the header is 0x2C bytes:

| File offset | Field |
|---:|---|
| `0x00` | `Name-Size` (little-endian 32-bit; includes the UTF-16 NUL) |
| `0x04` | `Data-Size` (little-endian 32-bit) |
| `0x08` | name, UTF-16LE |
| then | 16-byte UEFI GUID |
| then | 4-byte variable attributes |
| then | variable data |
| end | CRC32, little-endian |

The CRC32 covers every byte of the record except the final CRC field itself. `tools/dmpstore.py` computes it with `zlib.crc32`, appends it little-endian, and re-parses the result before writing.

The tools require exactly one record for profile application. A dump captured for one variable normally satisfies this. If a file contains multiple records, capture one variable at a time.

## 5. Describe a mode in a profile

A profile is JSON with one variable identity and one or more named modes:

```json
{
  "schema_version": 1,
  "variable": "SaSetup",
  "guid": "72C5E28C-7783-43A1-8767-FAD73FCCAFA4",
  "data_size": 1088,
  "modes": {
    "external": {
      "description": "PEG primary, iGPU Auto",
      "fields": [
        {"label": "Primary Display", "hii_offset": "0xBA", "size": 1, "expect": 4, "value": 1},
        {"label": "Internal Graphics", "hii_offset": "0xC0", "size": 1, "expect": 2, "value": 2}
      ]
    }
  }
}
```

Notes:

- `size` is in **bytes**. IFR prints the width in bits; an IFR `Size: 8` field is one byte.
- `hii_offset` is the HII `VarOffset`, relative to the start of the variable data.
- Values are little-endian integers of the given width.
- `expect` is checked against the current byte(s) before anything is changed.
- Fields must not overlap.
- `data_size` is the complete setup-store size, not the file length.
- The profile checks name, GUID, and data size before applying any field.

The reference profile is at [examples/tigerlake-hybrid-reference/profiles.json](../examples/tigerlake-hybrid-reference/profiles.json). Its two modes are intended as a state-specific pair:

- `external` starts from the tested default state (`Primary Display=4`, `Internal Graphics=2`) and writes `1`/`2`;
- `default` starts from the tested external state (`1`/`2`) and writes `4`/`2`.

If the current state is neither of those, the tool deliberately stops. There is no "force apply" that bypasses the expected values. Restore a known dump first or create a profile for the actual state after inspecting it.

## 6. Build the variable file

```bash
python3 tools/apply_profile.py \
  --input SaSetup.bin \
  --profiles profiles.json \
  --mode external \
  --output external.bin
```

The tool performs the edits, recalculates the record CRC32, validates the complete output, and only then writes it. It refuses to overwrite the input file or an existing output without `--force`. The output is a normal dmpstore file, not a firmware image.

## 7. Generate the USB kit

```bash
python3 tools/make_usb_kit.py \
  --var SaSetup \
  --guid 72C5E28C-7783-43A1-8767-FAD73FCCAFA4 \
  --external external.bin \
  --default SaSetup.bin \
  --out usb-kit
```

The input files must have valid CRCs, one record each, matching variable names/GUIDs, and the same data size and attributes. The kit contains:

```text
README.txt              instructions for this specific kit
SHA256SUMS              hashes of mode-external.bin and mode-default.bin
kit.marker              volume marker used by the scripts
status.nsh              read-only dump to current.bin
startup.nsh             initially a copy of status.nsh
apply-external.nsh      load mode-external.bin, then dump verify-external.bin
apply-default.nsh       load mode-default.bin, then dump verify-default.bin
restore-current.nsh     load current.bin, then dump verify-current.bin
mode-external.bin       dmpstore variable file
mode-default.bin        dmpstore variable file
```

Copy the **contents** into the root of a FAT32 USB stick that already contains a UEFI Shell. This repository does not provide the shell, `dmpstore`, or vendor boot files. Use a trusted build of the EDK2 shell; verify where it came from.

The scripts find their own volume by looking for `kit.marker` or the relevant `mode-*.bin` file. The default `startup.nsh` is read-only.

### Arming a write

The scripts cannot "execute by themselves" without being made the startup script. Before booting for a mode switch, replace `startup.nsh` with the desired apply script. For example, on the host with the USB mounted:

```bash
cp apply-external.nsh startup.nsh
sync
```

Then boot the USB through the firmware boot menu.

After the script prints `Done`, remove the USB and cold-boot normally. The readback file is on the USB. On the host:

```bash
sha256sum mode-external.bin verify-external.bin
```

If the two files differ, do not assume the mode was written. Check the UEFI Shell output and the `-guid` argument.

### Returning the kit to read-only default

After a mode switch, replace `startup.nsh` with `status.nsh` again. If you boot the USB again while an apply script is still installed as `startup.nsh`, it will write again. That second write is not a verification step.

## 8. What the firmware may do after the write

A firmware may consume a setup value during its current boot and then normalize or rewrite it before the OS starts. This happened on the reference platform for one combination:

- `Primary Display=PEG` and `Internal Graphics=Enabled` was accepted by `dmpstore`,
- after a boot, the readback had `Primary Display=HG` and `Internal Graphics=Enabled`.

Two conclusions follow:

1. A post-boot variable readback is not the same as a boot-time visual observation. The firmware could have used a value at POST and rewritten it later.
2. Do not assume a combination is stable until it survives at least one cold boot and is observed.

The working external mode uses `Primary Display=PEG` and `Internal Graphics=Auto`. Its effect was also visible in the next normal boot: the iGPU was absent and the external display was the only display.

## 9. Why not adjust the console or GRUB instead?

`ConOut` and `ConOutDev` change which console devices the UEFI environment knows about. On the reference platform, an external-first console order read back correctly in the UEFI Shell but did not change pre-OS output on the next cold boot; post-boot persistence was not established. A persistent primary-display policy is the better target.

GRUB's `terminal_output`, `GRUB_GFXMODE`, and `GRUB_VIDEO_ADAPTORS` settings run after the firmware has initialized video. They cannot make a display connector work if the firmware never brought up the corresponding GOP/display path.

OS-level settings such as `prime-select nvidia` are later still. They affect the running OS driver stack and are not a substitute for the firmware setting.

## 10. Mode switching

The setting itself persists across normal restarts. Switching modes is a two-step operation:

1. boot the USB kit and load the other dmpstore file;
2. cold-boot normally.

A GRUB menu entry cannot simply use `dmpstore`: GRUB runs after UEFI boot services are gone. A custom UEFI application or shell workflow is required. This repository supplies the shell workflow, not a custom boot-manager driver. Keeping the USB kit read-only by default makes it usable for recovery without accidentally rewriting the variable.

`restore-current.nsh` restores the last `current.bin` snapshot. It is useful when you took a snapshot immediately before an experiment. The original dump (`SaSetup.bin`) is still the best long-term baseline.

## 11. Shutdown and OS splash screens

The firmware primary-display setting affects POST and the pre-OS console. It does not control the OS shutdown animation or the vendor splash displayed by an OS component. In the external-only mode the display remains on the dGPU until the OS turns it off, but the exact shutdown image is outside this project's scope and was not tested.

## 12. Compatibility

The reference finding is a single data point. Firmware families differ:

- field names and option values may differ;
- the same variable name can have different offsets;
- data size can change between firmware versions;
- some firmware may normalize the field;
- machines with a MUX may have different display routing;
- external ports may be wired differently.

The reference test was performed on a MECHREVO X8 Pro. Before reporting success on another machine, record the field names, offsets, option values, firmware family, and the model only if you are comfortable making it public. Do not include serial numbers, DMI UUIDs, or full variable dumps.
