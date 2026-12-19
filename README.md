# dgpu-boot-display

[English](README.md) | [中文说明](README.zh-CN.md)

**Make the external monitor on a hybrid-graphics laptop show the firmware POST screen and GRUB menu — without flashing the BIOS.**

A reversible UEFI NVRAM technique for laptops whose external display connectors are wired to the discrete GPU. The project provides the method, a tiny offline patch/verify toolkit, and a generator for a UEFI Shell USB kit.

> **Status: single-platform reference implementation.** Reference-tested on a **MECHREVO X8 Pro** (机械革命 X8 Pro) with an 11th-gen Intel Tiger Lake-H CPU and NVIDIA GA106M GPU, hybrid graphics; display-routing topology not fully characterized. Setup-variable offsets are firmware-specific. Read [DISCLAIMER.md](DISCLAIMER.md), [PRIVACY.md](PRIVACY.md), and [docs/safety.md](docs/safety.md) before touching NVRAM.
>
> This repository contains no vendor firmware, BIOS images, VBIOS, logos, or extracted vendor code.

## The problem

On many dual-GPU laptops the internal panel is wired to the integrated GPU (iGPU) and the external HDMI/DisplayPort/USB-C outputs are wired to the discrete GPU (dGPU). In hybrid mode, the firmware's pre-OS console may still use only the iGPU's GOP. The result is familiar:

- The external monitor has no signal during the vendor logo, BIOS setup, and GRUB.
- The external monitor starts working only after the OS loads the dGPU driver.
- `prime-select nvidia` or the vendor control panel can fix the OS display, but it cannot change what the firmware did before the OS started.

```mermaid
flowchart LR
    EDP["Internal eDP panel"] --> IGPU["Integrated GPU"]
    EXT["External DP / HDMI"] --> DGPU["Discrete GPU"]
    IGPU --> CONSOLE["Firmware pre-OS console<br/>OEM logo + GRUB"]
    DGPU --> CONSOLE
    CONSOLE --> OS["OS loads<br/>drivers take over"]
```

## What this project does

On firmware that exposes a **Primary Display** setting, the firmware can be told to use the dGPU as the primary boot display:

| Setting | Default mode | External mode |
|---|---|---|
| Primary Display | HG (hybrid) | PEG Slot (dGPU) |
| Internal Graphics | Auto | Auto |
| Pre-OS console | iGPU | dGPU |
| Internal panel at POST | visible | off |
| External monitor at POST | usually dark | OEM logo / GRUB |
| After the OS loads | drivers decide | dGPU owns the boot display; internal panel stays off |

The change is a normal setup-variable record in NVRAM, written with the platform's own UEFI Shell `dmpstore` command. A matching record is loaded back and verified. **No firmware region is written and no BIOS update is performed.**

A UEFI Shell kit switches between the external mode and the default mode. The setting persists across normal boots; the USB is only needed when changing modes.

## What this project does *not* do

- It does **not** flash, modify, or replace firmware/BIOS/EC/ME regions.
- It does **not** contain or redistribute firmware images, setup dumps, IFR files, or vendor utilities.
- It does **not** bypass Secure Boot, firmware write protection, licensing, or any security control.
- It does **not** promise both panels at POST. On the reference firmware, the working external mode needed `Internal Graphics = Auto`, which leaves the iGPU disabled at the firmware level.
- It does **not** claim to work on every hybrid laptop. External ports must be wired to the dGPU, and the firmware must have a usable primary-display setting.
- It does **not** change OS shutdown animations or vendor splash screens shown by the OS.
- It was tested with Linux/GRUB; the Windows Boot Manager was not tested.

If you need both panels lit *during* POST, this may not be the right approach. See [docs/findings.md](docs/findings.md) for the combinations that failed on the reference platform.

## Reference result (MECHREVO X8 Pro)

| Item | Value |
|---|---|
| Laptop | MECHREVO X8 Pro (机械革命 X8 Pro) |
| CPU / GPU | 11th-gen Intel Tiger Lake-H + NVIDIA GA106M |
| Graphics topology | hybrid graphics; external connectors dGPU-wired; internal-panel routing depends on firmware display mode |
| Setup variable | `SaSetup` |
| Variable GUID | `72C5E28C-7783-43A1-8767-FAD73FCCAFA4` |
| Data size | `0x440` bytes |
| Primary Display | HII `VarOffset 0xBA`, default `0x04` (HG) |
| Internal Graphics | HII `VarOffset 0xC0`, default `0x02` (Auto) |
| External mode | `0xBA = 0x01` (PEG), `0xC0 = 0x02` (Auto) |
| Default mode | `0xBA = 0x04` (HG), `0xC0 = 0x02` (Auto) |

Observed with the external profile:

- The external monitor showed the vendor POST logo and the GRUB menu.
- The iGPU disappeared from the OS PCI/DRM lists and the internal panel was dark.
- The next normal cold boot used the external display without the USB inserted.

Observed negatives:

- `Primary Display = PEG` **with `Internal Graphics = Enabled`** was not stable. After a boot, the firmware had rewritten Primary Display back to HG. Do not assume this gives both displays at POST.
- External-first `ConOut`/`ConOutDev` did not change pre-OS output on the reference platform. Post-boot persistence was not established in the reference test, so treat ConOut edits as diagnostics, not a persistent boot mode.
- Both the iGPU and dGPU GOP handles can exist in the UEFI environment while the firmware still chooses only the iGPU for console output. Presence of a GOP is not enough.

The laptop model is included as a compatibility reference. Firmware version, serial numbers, system UUIDs, and other machine-specific identifiers are not published. The model name is used only to identify the tested hardware; this project is not affiliated with MECHREVO. See [examples/tigerlake-hybrid-reference/](examples/tigerlake-hybrid-reference/) for the sanitized profile.

## Requirements

- Hardware you own and are authorized to modify.
- An IFR text dump of your own firmware's setup forms, obtained with your own tools.
- A trusted EDK2 UEFI Shell build with the built-in `dmpstore` command, on a FAT32 USB stick. This repository does not redistribute a UEFI Shell or vendor boot files.
- A current variable dump taken from that UEFI Shell.
- Python 3.9 or newer on the host used to build the kit.
- A charger connected while writing NVRAM.
- A tested recovery path: original variable dump, write/readback tools, and a second boot device.

## Quick start

The commands below assume you already have an IFR text file and a way to boot a UEFI Shell. Use paths that make sense on your machine; do not copy the reference offsets without checking your own IFR.

### 1. Locate the fields in your own IFR

```bash
git clone https://github.com/xiasheng0/dgpu-boot-display.git
cd dgpu-boot-display

python3 tools/ifr_find.py setup.ifr.txt "Primary Display" "Internal Graphics"
```

Confirm the output against your hardware:

- variable name and GUID;
- HII `VarOffset`;
- field width;
- option names and integer values;
- the store's data size.

The reference profile uses `SaSetup`, GUID `72C5E28C-7783-43A1-8767-FAD73FCCAFA4`, data size `0x440`, offsets `0xBA` and `0xC0`. **These are not a universal ABI.**

### 2. Capture the current variable

In the UEFI Shell, with the USB stick as the current volume:

```text
dmpstore -s SaSetup.bin -guid 72C5E28C-7783-43A1-8767-FAD73FCCAFA4 SaSetup
```

The `-guid` option is required in the tested shells. A bare variable name caused a silent miss for a non-default store. Keep this unmodified file as your factory/default snapshot.

On the host:

```bash
python3 tools/dmpstore.py inspect SaSetup.bin --peek 0xBA --peek 0xC0
```

The tool prints the record layout, CRC state, and the two field bytes. The file must have a valid CRC and exactly one record for the profile builder.

### 3. Build the external-mode variable file

Start from the reference profile only if every identity field above matches. Otherwise copy the JSON and replace the GUID, data size, offsets, and expected/current values with the ones from your own IFR and dump.

```bash
python3 tools/apply_profile.py \
  --input SaSetup.bin \
  --profiles examples/tigerlake-hybrid-reference/profiles.json \
  --mode external \
  --output external.bin
```

The tool:

1. requires the input CRC to be valid;
2. checks variable name, GUID, and data size;
3. checks every profile field's expected current value;
4. changes only the listed fields;
5. recomputes the dmpstore CRC32;
6. reparses the result before writing it.

If the current values do not match, it stops and writes nothing. This is deliberate: it prevents accidentally overwriting a state you did not inspect. The reference `external` profile expects the factory state (`0x04`/`0x02`); if you are already in another state, capture a fresh dump and adjust the `expect` values.

### 4. Build the USB kit

```bash
python3 tools/make_usb_kit.py \
  --var SaSetup \
  --guid 72C5E28C-7783-43A1-8767-FAD73FCCAFA4 \
  --external external.bin \
  --default SaSetup.bin \
  --out usb-kit
```

Copy **the contents** of `usb-kit/` to the root of a FAT32 USB stick that already contains a UEFI Shell (not into a subdirectory). The kit's default `startup.nsh` is read-only: it dumps the current variable to `current.bin`.

To arm an external-mode write, replace `startup.nsh` with `apply-external.nsh` before booting, for example on a mounted USB stick:

```bash
cp apply-external.nsh startup.nsh
sync
```

Then power off, boot the USB stick via the firmware boot menu, and wait for:

```text
Done. Readback: verify-external.bin.
Power off, remove the USB, then cold-boot normally.
```

Power off, remove the USB stick, and cold-boot normally. The external monitor should now show the POST logo and GRUB. To check the UEFI Shell readback, reinsert the USB stick in the running OS and compare `verify-external.bin` with `mode-external.bin`:

```bash
sha256sum mode-external.bin verify-external.bin
```

Do not boot the USB stick again for inspection while `startup.nsh` is still an apply script; set it back to `status.nsh` first.

### 5. Switch back

Use a kit built with `--default` and put `apply-default.nsh` in `startup.nsh`, or restore the variable dump captured before the experiment (`restore-current.nsh` in the kit uses the read-only snapshot `current.bin`). Each mode switch needs one extra boot through the USB stick to write the variable, followed by a normal cold boot.

After switching, replace `startup.nsh` with `status.nsh` again so the next USB boot is read-only.

## Why not just edit GRUB or use the OS display settings?

`GRUB_GFXMODE`, `prime-select`, and NVIDIA control-panel settings run after the firmware has already chosen a boot display. If the dGPU GOP is not the active console, GRUB cannot create a picture on a connector the firmware did not initialize.

This project changes the variable the firmware reads *before* it initializes the pre-OS console. That is why the vendor logo and GRUB both move to the external monitor on the reference platform.

## Why not `ConOut`?

`ConOut` and `ConOutDev` are UEFI console variables, not the primary-display policy. In the reference test, an external-first console order did not change pre-OS output on the next cold boot, and post-boot persistence was not established. Treat those edits as diagnostics, not a persistent boot mode. Use the primary-display setting for the boot-time switch.

## Safety and recovery

Read [docs/safety.md](docs/safety.md) and keep the original variable dump. Before writing anything:

- verify the readback workflow works on your shell;
- have a way to boot the USB even if the internal panel is dark;
- connect AC power;
- write one variable at a time and observe a full cold boot.

If the display configuration is wrong, boot the USB kit and load the original or snapshot variable, or use the firmware's setup defaults/CMOS clear as a last resort. Do not start by flashing a BIOS image.

## Privacy

This repository is static and offline:

- no telemetry, analytics, network calls, or accounts;
- no serial numbers, machine UUIDs, MAC addresses, hostnames, local usernames, or personal paths in the repository;
- no BIOS/IFR/NVRAM dumps;
- the tested laptop model (MECHREVO X8 Pro) and the maintainer's GitHub handle are disclosed by choice; firmware version and machine identifiers are not.

See [PRIVACY.md](PRIVACY.md) for the checklist used when sharing logs or issues. GitHub itself processes repository and issue data under its own terms.

## Contributing

Sanitized platform reports, corrected profiles, and tool improvements are welcome. Do **not** upload firmware images, IFR text, variable dumps, or logs containing machine identifiers. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Maintainer

The reference test and this repository are maintained by [@xiasheng0](https://github.com/xiasheng0).

## Repository layout

```text
docs/                         Method, safety notes, sanitized reference findings
examples/                     A sanitized reference profile for the tested model
tools/dmpstore.py             Read/inspect/patch dmpstore variable files
tools/apply_profile.py        Apply and validate a named mode profile
tools/ifr_find.py             Search a text IFR dump for setup fields
tools/make_usb_kit.py         Generate the UEFI Shell USB kit
tests/                        Offline unit tests (no firmware needed)
.github/workflows/tests.yml   CI: unit tests and binary-file guard
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests use synthetic variable records and do not access firmware. They also check that no common binary firmware formats or obvious personal identifiers are present in the tree.

## Related work

These projects are references for tools, evidence organization, or adjacent firmware work. They are not dependencies of this repository, and none is presented as a same-problem solution for external-monitor POST output.

| Project | What to use it for | Boundary |
|---|---|---|
| [LongSoft/UEFITool](https://github.com/LongSoft/UEFITool) | Inspecting UEFI firmware images and extracting setup modules from your own dump | Firmware inspection tooling; it does not choose a boot-display policy |
| [LongSoft/IFRExtractor-RS](https://github.com/LongSoft/IFRExtractor-RS) | Turning UEFI IFR data into readable setup-form text so fields such as Primary Display can be located | Extraction only; offsets still have to be confirmed on the target firmware |
| [datasone/setup_var.efi](https://github.com/datasone/setup_var.efi) | A UEFI Shell variable read/write tool in the same problem space as `dmpstore` workflows | General variable tooling; this project uses guarded profiles and readback checks |
| [ElDavoo/tongfang-gm7mg7p-re](https://github.com/ElDavoo/tongfang-gm7mg7p-re) | Same-board TongFang GM7MG7P reverse-engineering notes and evidence organization | EC/Control Center focused; not an external-boot-display solution |
| [NicoPi-dev/msi-gp76-bios-hidden-options](https://github.com/NicoPi-dev/msi-gp76-bios-hidden-options) | A worked example of mapping AMI Aptio V hidden setup options from IFR data | Different vendor and goal; useful as a documentation pattern |
| [joaovcolussi/samsung-galaxy-book2-bios-unlock-undervolt](https://github.com/joaovcolussi/samsung-galaxy-book2-bios-unlock-undervolt) | A no-flash `setup_var` workflow with staged NVRAM edits and recorded results | Different machine and goal; useful as a safety/result-reporting pattern |
| [acidanthera/OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) | Bootloader-side GOP console context, including `ProvideConsoleGop` | Bootloader route; this project changes the firmware setup policy instead |

## License

MIT — see [LICENSE](LICENSE). This is an independent interoperability research project and is not affiliated with, endorsed by, or supported by any laptop, GPU, or firmware vendor. See [DISCLAIMER.md](DISCLAIMER.md).
