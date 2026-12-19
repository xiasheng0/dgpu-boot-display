# Contributing

Thanks for helping improve the project. This repository documents a hardware-specific configuration technique, so correctness and privacy matter more than volume.

## Ground rules

- Use and test only on hardware you own or are authorized to modify.
- Do not add firmware images, BIOS/EC/ME dumps, VBIOS, IFR text, NVRAM/setup-variable dumps, vendor utilities, or vendor logos.
- Do not add serial numbers, service tags, system UUIDs, MAC addresses, hostnames, local OS usernames, personal filesystem paths, email addresses, or photos showing any of those.
- Do not add instructions that bypass Secure Boot, firmware write protection, licensing, or access controls.
- Contributions are accepted under the repository's MIT license.
- Keep the method limited to UEFI setup variables and user-space/SDK tooling; do not add firmware flashing workflows.

If you want to report a successful or failed result, use the minimum report format in [PRIVACY.md](PRIVACY.md). A full dump is not required and will not be accepted.

## Good contributions

- A sanitized report of another firmware with the same **general** approach, including:
  - CPU/GPU family and topology;
  - whether a MUX is present;
  - setup variable name, GUID, data size;
  - field prompt, HII offset, width, option names/values;
  - which combination survived a cold boot;
  - observed external/internal behavior.
- A corrected profile in `examples/` with the expected current values and a short note on the firmware family. Do not include the full dmpstore file.
- Tests for the tools, especially parser edge cases.
- Documentation clarifications, safety improvements, or recovery instructions.

## Development

The project uses only the Python standard library and supports Python 3.9+.

```bash
python3 -m unittest discover -s tests -v
```

Before submitting:

- run the full test suite;
- check that no generated `.bin`, `.rom`, `.efi`, `.fd`, `.cap`, `.img`, `.ifr`, `.dump`, `.dmp`, or `.log` files are tracked;
- run a text search for personal paths, hostnames, email addresses, MAC addresses, and machine identifiers;
- describe the change in plain language and include the privacy impact if it touches output or logging.

## Profiles

A new profile must:

- identify the variable name, GUID, and complete data size;
- give every changed field an HII offset, width in bytes, expected current value, and new value;
- avoid overlapping fields;
- include a description of which current state it expects;
- state that the offsets are firmware-specific.

The tool intentionally refuses to apply a profile when expected values do not match. Do not remove that check.

## Tests and CI

CI runs:

- `python3 -m unittest discover -s tests -v`;
- a check that rejects tracked firmware-like file extensions.

Tests must not require real firmware, a UEFI shell, network access, or privileged operations. Use synthetic data as the existing tests do.

## Security and privacy

- Do not open a public issue containing a secret, serial number, or private log. Redact it first.
- Report accidental data exposure privately to the repository owner, then remove the data from the current tree and Git history before publishing.
- Do not attach a BIOS backup "to help diagnose" a tool bug. Describe the format or attach a synthetic minimal reproduction.

## Style

- Write clear, direct English documentation. A Chinese summary is welcome for user-facing notes.
- Use ASCII in UEFI shell scripts and keep each script CRLF-free unless a shell requires otherwise. The generated scripts currently use LF, matching the tested shells.
- Use plain, precise language. Describe the mechanism rather than relying on sensational or ambiguous labels.
- Keep commit messages factual; do not include personal details.
