# Findings: MECHREVO X8 Pro reference

These results were collected on one reference laptop, a MECHREVO X8 Pro. They are evidence for the method, not a compatibility matrix. The laptop model is disclosed; the firmware version, timestamps, serial numbers, DMI UUIDs, and full variable dumps are intentionally omitted. No vendor firmware or extracted form text is included in this repository.

## Reference platform

| Property | Value |
|---|---|
| Laptop | MECHREVO X8 Pro (机械革命 X8 Pro) |
| CPU family | 11th-gen Intel Tiger Lake-H |
| Discrete GPU | NVIDIA GA106M |
| Graphics topology | hybrid graphics; external connectors dGPU-wired; internal-panel routing depends on firmware display mode |
| Internal panel | eDP; iGPU-driven in the default hybrid state |
| External output tested | DisplayPort on the dGPU |
| Firmware setup store | `SaSetup`, GUID `72C5E28C-7783-43A1-8767-FAD73FCCAFA4`, data size `0x440` |

The model name is used only to identify the tested hardware; this project is not affiliated with MECHREVO. The test was not a controlled study across firmware versions.

## Setup fields identified

| IFR prompt | HII VarOffset | Width | Options observed |
|---|---:|---:|---|
| Primary Display | `0xBA` | 8 bits | Auto=3, IGFX=0, PEG Slot=1, PCH PCI=2, HG=4 |
| Internal Graphics | `0xC0` | 8 bits | Auto=2, Disabled=0, Enabled=1 |

Other fields near these offsets (`0xBC` and `0xBE`) were separate 16-bit delay settings and were not changed.

The setup record's data offset in the dmpstore file was `0x2C`; the HII offsets above are relative to that data start. The dmpstore file length was `0x470` bytes.

The field identities were confirmed against a locally extracted IFR text. They are reproduced here as interoperability facts; no IFR or firmware binary is distributed.

## Tests

### A. Default mode

State: `Primary Display = HG (0x04)`, `Internal Graphics = Auto (0x02)`.

- The internal panel showed the normal firmware boot path.
- The external monitor had no firmware POST output; it worked only after the OS loaded the discrete GPU driver.
- This is the normal hybrid state and the baseline for comparison.

### B. External mode

State: `Primary Display = PEG Slot (0x01)`, `Internal Graphics = Auto (0x02)`.

- On the next cold boot, the external monitor showed the firmware POST logo and the GRUB menu.
- The internal panel remained dark.
- In the running OS, the iGPU was absent from the PCI list and the DRM device set; the external output was the only display.
- The next normal boot used the same external-only state without the USB inserted.

This is the recommended mode for external-monitor boot on the reference platform.

### C. PEG primary with iGPU forced on

State: `Primary Display = PEG Slot (0x01)`, `Internal Graphics = Enabled (0x01)`.

- The variable write itself succeeded.
- After the boot, the readback showed `Primary Display = HG (0x04)` and `Internal Graphics = Enabled (0x01)`.
- The firmware had normalized the primary-display value. This combination was not trusted as a dual-display POST mode.
- It also made the variable no longer match the `expect` values in the reference `default` profile.

A post-boot readback alone does not prove what the firmware used during the early boot; see the qualification in [method.md](method.md#8-what-the-firmware-may-do-after-the-write). The combination was nevertheless not a stable configuration.

### D. Console device paths

The `ConOut` and `ConOutDev` variables were changed to list the dGPU GOP path first, then the iGPU path. Readback after the write matched the new files while still in the UEFI Shell. On the next cold boot, pre-OS output was unchanged: the internal panel lit and the external monitor stayed dark before the OS. Post-boot persistence of the edited console order was not established in this reference test.

The console-device order is therefore not a proven persistent boot-display switch on this firmware; treat it as a diagnostic, not the control point.

### E. GOP handles

In a read-only UEFI Shell capture on the reference machine, both of these GraphicsOutput/SimpleTextOut handles were present:

- the iGPU handle, associated with the internal panel;
- the dGPU handle, associated with the external DisplayPort.

The firmware still used the iGPU for the default console. A dGPU GOP being present did not by itself make it the primary pre-OS display.

## What this suggests

- The useful control point on this firmware is the Primary Display policy, not the GOP handle list.
- The external-only mode necessarily removed the iGPU from the boot configuration. The tested firmware did not provide a stable "PEG primary plus iGPU enabled" combination.
- The "PEG + iGPU Enabled" normalization is evidence for why profiles must check the current state and why a post-write readback is not enough.
- A persistent dual-console setup on other firmware may require a different control point. That is outside the tested scope.

## Not tested

- Windows boot behavior.
- Resume/suspend and hot-plug behavior.
- The vendor recovery environment.
- Display-routing topology beyond the reference observations, including any MUX or display-mode behavior not isolated in the reference test.
- Other firmware versions or laptop models.
- OS shutdown animations.

## Reporting a result

If you report a result, use the format in [PRIVACY.md](../PRIVACY.md). Useful details are:

- CPU/GPU family and whether a MUX is present;
- graphics topology as seen by `lspci` and DRM;
- variable name, GUID, data size, and the two field offsets/options confirmed in your own IFR;
- which combination survived a cold boot;
- visual behavior on both panels.

Do not include serial numbers, DMI UUIDs, MAC addresses, BIOS dumps, IFR dumps, or full variable dumps. A full variable dump can contain machine-specific data and is also unnecessary to reproduce the finding.
