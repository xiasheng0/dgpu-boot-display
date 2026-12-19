# Safety and recovery

This project changes a setup variable in NVRAM. That is much less invasive than flashing firmware, but it can still leave a machine without a visible display or unable to boot until the variable is restored. **Only use it on hardware you own and are authorized to modify.** Read [DISCLAIMER.md](../DISCLAIMER.md) as well as this page.

## Risk model

What changes:

- one or more fields in a UEFI setup variable (for the reference platform, `SaSetup`);
- no BIOS, EC, ME, VBIOS, or boot-loader region is written;
- no Secure Boot or firmware signature check is bypassed.

What can go wrong:

- the chosen primary display setting is wrong for the machine;
- the internal panel is disabled (expected in the external-only mode);
- a wrong or malformed variable is not applied (most tools here refuse to create one);
- firmware normalizes the variable after boot, so the behavior differs from the readback;
- an external monitor or cable does not support the firmware mode;
- a firmware recovery mode, vendor setup default, or CMOS clear may be needed;
- firmware may have a bug or a different interpretation of the same values.

An NVRAM write is usually atomic at the variable-service level, but a power loss while writing can still corrupt a variable or the setup store. Use AC power and avoid interrupting the write.

## Before you start

- [ ] You have read the setup form definitions for **your own** firmware and verified the variable name, GUID, data size, HII `VarOffset`, field width, and option values.
- [ ] You have a current dump of the variable, and `python3 tools/dmpstore.py inspect` reports a valid CRC.
- [ ] The current dump is stored on a different device as well as the USB stick.
- [ ] Your UEFI Shell has a working `dmpstore` command. Test read-only `dmpstore -s` and `dmpstore -l` behavior first.
- [ ] You know how to choose the USB boot entry from the firmware boot menu, even with the internal display dark.
- [ ] An external monitor is connected to a port known to be wired to the dGPU.
- [ ] AC power is connected.
- [ ] You have a recovery image/device separate from the USB stick you are using for the experiment.
- [ ] You have a way to restore defaults or clear CMOS described by the vendor, or access to service support. Some modern laptops do not clear NVRAM with a simple battery removal.

For a first run, prefer a supported platform with known-good offsets. Do not copy a profile from another machine merely because the variable name or GUID is the same.

## Safe test sequence

1. Boot the UEFI Shell from the USB with the default read-only `startup.nsh`.
2. Dump the setup variable and verify its CRC on the host.
3. Test the variable-file parser and the profile tool on the dump **offline**.
4. Build a USB kit whose `startup.nsh` is explicitly armed for one mode.
5. Confirm the file names and hashes on the USB before booting it.
6. Boot the kit, allow the load/readback to complete, then power off.
7. Remove the USB, cold boot normally, and observe both screens.
8. If the internal panel is dark while the external monitor works, that is the documented external-only mode, not necessarily a fault.
9. If nothing is visible, stop and use the recovery path. Do not keep cycling modes.

A UEFI Shell screen should be visible on at least one display if the primary display is working. If not, the machine may still be able to boot a firmware recovery or a USB keyboard shortcut from the vendor; follow the vendor's documented recovery process rather than guessing.

## Recovery decision tree

### External display works, internal display is dark

Expected in external mode. Reboot through the USB kit with `apply-default.nsh`, or load the original/snapshot variable. If the kit's `startup.nsh` is still an apply script, remember that booting it again will apply that mode; arm it deliberately.

### Internal display works, external display is dark

This may simply mean the firmware is still using the iGPU as the primary console. Check the readback and whether the intended variable was written. Also verify that the external port is actually wired to the dGPU.

### Neither display shows anything

1. Power off and reconnect the external monitor; try the other external port if available.
2. Boot the USB kit and run the recovery script (`restore-current.nsh`, then an apply-default script if needed). Because the displays are dark, you may have to rely on the vendor's boot-menu path or external output during POST.
3. If the USB Shell cannot be seen and the vendor's fixed-function recovery keys do not help, consult the vendor's service documentation.
4. Loading setup defaults or clearing CMOS may help on some machines, but this is not guaranteed to clear all UEFI NVRAM on modern systems.
5. **Do not start by flashing a BIOS image**, especially from an unofficial source. A bad flash is much harder to recover from than a single variable.

### The machine boots, but the external screen behavior changes after a reboot

Firmware may normalize a setup variable after it has been used. Capture a fresh `current.bin` with the read-only script before assuming a mode is persistent. Do not use a combination only because it looked correct immediately after writing it.

## Things not to do

- Do not write guessed offsets.
- Do not use a variable dump from another machine.
- Do not put an apply script in `startup.nsh` and then boot the USB "just to check" without reading the script.
- Do not skip the GUID on `dmpstore` calls. The tested shells need it for non-default stores and can miss silently.
- Do not patch the binary by hand without recalculating the dmpstore CRC32.
- Do not disable Secure Boot or modify unrelated firmware variables to "make it work".
- Do not flash BIOS/EC/ME as a first recovery step.
- Do not share a full NVRAM, BIOS, or IFR dump when asking for help. Use the sanitized report format in [PRIVACY.md](../PRIVACY.md).

## Why the internal panel may be off

The reference external mode uses `Primary Display = PEG` with `Internal Graphics = Auto`. Under that configuration the firmware removes the iGPU from the boot path; the internal panel has no GPU to drive it. This is a deliberate trade-off for an external-only boot mode. If both panels must remain active, a different firmware setting or a hardware MUX/display topology is required; this project does not provide that.

## Scope

The project is limited to setup variables and the UEFI Shell. It does not provide firmware images, a boot-loader patcher, or a vendor service tool. If you do not have a trusted UEFI Shell and a way to restore the original variable, do not start.
