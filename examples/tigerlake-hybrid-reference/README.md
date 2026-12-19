# Reference profile: MECHREVO X8 Pro (Tiger Lake-H + NVIDIA)

This folder is a sanitized record of the platform on which the method was tested: a MECHREVO X8 Pro. It contains **no firmware, IFR text, or dmpstore dumps**, and it should not be applied to another machine without confirming every identity field.

## Platform summary

- laptop: MECHREVO X8 Pro (机械革命 X8 Pro)
- 11th-gen Intel Tiger Lake-H CPU family
- NVIDIA GA106M discrete GPU
- hybrid graphics; display-routing topology not fully characterized
- internal eDP panel iGPU-driven in the default hybrid state
- external DisplayPort on the dGPU
- setup variable `SaSetup`
- variable GUID `72C5E28C-7783-43A1-8767-FAD73FCCAFA4`
- setup data size `0x440` bytes
- HII offsets: `Primary Display 0xBA`, `Internal Graphics 0xC0`

The laptop model is recorded as a compatibility reference. Firmware version, serial numbers, and machine identifiers are not recorded here. The model name is used only for identification; this project is not affiliated with MECHREVO.

## Fields

| Prompt | VarOffset | Options |
|---|---:|---|
| Primary Display | `0xBA` | Auto=3, IGFX=0, PEG Slot=1, PCH PCI=2, HG=4 |
| Internal Graphics | `0xC0` | Auto=2, Disabled=0, Enabled=1 |

The working external mode uses:

```text
Primary Display     = PEG Slot (1)
Internal Graphics   = Auto (2)
```

## Modes in `profiles.json`

| Mode | Expected current fields | New fields | Result |
|---|---|---|---|
| `external` | Primary=4, Internal=2 | Primary=1, Internal=2 | external POST/GRUB; internal panel off |
| `default` | Primary=1, Internal=2 | Primary=4, Internal=2 | factory-style default; internal panel available |

The two modes are a state-specific pair. `external` expects the tested factory state; `default` expects the tested external state. The tool refuses to apply either one if the actual fields differ. If you are in another state (for example, `Internal Graphics=Enabled`), restore a known dump or build a profile for that state after inspecting your own dump.

## Using it

Follow the steps in the top-level [README](../../README.md). In short:

```bash
python3 tools/apply_profile.py \
  --input SaSetup.bin \
  --profiles examples/tigerlake-hybrid-reference/profiles.json \
  --mode external \
  --output external.bin
```

Then build and use the USB kit. The actual binary dumps are generated from your machine, not from this repository.

## Evidence summary

- External mode: external monitor showed the vendor POST logo and GRUB; iGPU disappeared from the OS; internal panel dark.
- Default mode: internal panel worked; external monitor was only usable after the OS driver loaded.
- Failed variant: `Primary=PEG` with `Internal=Enabled` was normalized back to `Primary=HG` after a boot.
- Negative result: external-first `ConOut`/`ConOutDev` read back correctly in a UEFI Shell but did not change pre-OS output on the next cold boot; post-boot persistence was not established.

The detailed, sanitized write-up is in [docs/findings.md](../../docs/findings.md). This is a single-platform result; it is not a guarantee for other firmware.
