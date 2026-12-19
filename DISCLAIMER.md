# Disclaimer and responsible use

This is an independent interoperability research project. It is not affiliated with, endorsed by, sponsored by, or supported by any laptop, GPU, firmware, BIOS, or software vendor. Product names, including MECHREVO X8 Pro, are used only to identify hardware types; all trademarks remain the property of their owners.

## No warranty

The code, documentation, and examples are provided **"as is"**, without warranty of any kind, express or implied, including but not limited to the implied warranties of merchantability, fitness for a particular purpose, and non-infringement.

Changing firmware-adjacent settings can disable a display, prevent booting, or require recovery. You use this repository at your own risk.

## Limitation of liability

To the maximum extent permitted by applicable law, the authors and contributors are not liable for any direct, indirect, incidental, special, consequential, or punitive damages, or for any loss of data, hardware damage, lost time, warranty issues, or business interruption, arising from the use of or reliance on this repository.

## Your responsibility

You are responsible for:

- using the method only on hardware you own or are authorized to modify;
- verifying the variable name, GUID, size, offsets, and option values on your own firmware;
- keeping backups and a tested recovery path;
- complying with applicable laws, firmware licensing terms, warranty terms, and the rules of any network or organization you are part of;
- deciding whether the modification is appropriate for your device.

Firmware modification may void a manufacturer's warranty. Local law in some jurisdictions may restrict or regulate firmware modification, reverse engineering, or anti-circumvention. Nothing in this repository is legal advice; consult a qualified professional if you need legal guidance.

## No firmware or vendor code

This repository does not distribute firmware images, BIOS/UEFI region dumps, VBIOS, EC/ME images, IFR extracts, vendor setup databases, vendor logos, or vendor utilities. Third-party tools or links, if present, are references only and are not bundled or endorsed. If you contribute, do not add such material.

## No security bypass

The tools operate on ordinary setup variables through a UEFI Shell's `dmpstore` command. They do not:

- bypass Secure Boot or signed firmware checks;
- modify firmware write protection or firmware regions;
- defeat licensing, DRM, or access controls;
- provide offensive security tooling.

Do not use this project to defeat a security control or to modify hardware you are not authorized to service.

## Scope

The tested behavior is described in [docs/findings.md](docs/findings.md) and is limited to one reference platform (MECHREVO X8 Pro). Nothing here promises broad compatibility. Hardware with a display MUX, different external-port routing, or different firmware can behave differently.

## Third-party links

Links to EDK2 documentation or other upstream material are provided for technical context. Those projects have their own licenses and maintenance policies. This repository does not control or guarantee them.

## Privacy

See [PRIVACY.md](PRIVACY.md). Do not post serial numbers, system UUIDs, MAC addresses, firmware dumps, IFR dumps, or full NVRAM dumps in issues or pull requests.

## No professional advice

Nothing here is legal, security, or repair advice for a specific device. If you are unsure, stop and use the manufacturer's supported recovery and service options.
