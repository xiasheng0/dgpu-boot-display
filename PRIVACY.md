# Privacy and safe sharing

## Summary

- The tools in this repository are offline. They make no network requests and collect no telemetry.
- The repository does not contain serial numbers, system UUIDs, MAC addresses, hostnames, local usernames, personal filesystem paths, BIOS/IFR dumps, or NVRAM dumps.
- The repository intentionally identifies the tested laptop model (MECHREVO X8 Pro) and the maintainer's GitHub account (@xiasheng0). These are public project metadata, not leaked machine data.
- GitHub itself processes repository, issue, and account data under GitHub's terms. Publishing a public repository or opening an issue necessarily exposes the GitHub account that does so.

## What is not stored here

The project deliberately excludes:

- machine serial numbers, board serial numbers, and service tags;
- the maintainer's real name, private email address, phone number, or other private contact details;
- system/board/product UUIDs;
- MAC addresses and IP addresses;
- Windows product keys, TPM measurements, and Secure Boot certificates;
- local hostnames, OS login names, home directories, shell history, and disk identifiers;
- BIOS/firmware backups, setup-variable dumps, and IFR text files;
- firmware images, VBIOS, EC/ME images, and vendor utilities;
- photographs of boot screens that show the laptop model, a taskbar, notifications, or account names.

The tests use synthetic setup-variable records and synthetic IFR-like text. They do not require access to a real machine.

## Before posting a log, dump, or screenshot

Check the content for all of the following and remove or blur them:

- serial numbers and service tags (`dmidecode`, vendor sticker, BIOS screen);
- system UUID/board UUID/product UUID (`/sys/class/dmi/id/*`, Windows `wmic csproduct get uuid`);
- MAC addresses (`ip link`, `ipconfig /all`);
- hostname, username, and home-directory paths;
- Windows product keys, account names, and email addresses;
- disk model/serial, partition labels, and cloud-sync folders;
- network addresses and VPN/proxy details;
- firmware backups, setup-variable dumps, IFR text, and `/sys/firmware/efi/efivars` dumps;
- photographs containing a reflection, taskbar, notification, or serial-number sticker.

Do **not** upload a complete variable, IFR, or firmware dump when asking for help. The field names, offsets, option values, GUID, and data size are enough for a bug report.

## Minimum useful report

A useful, privacy-preserving report usually contains only:

```text
CPU/GPU family:
MUX present: yes/no/unknown
External ports observed on: iGPU / dGPU / unknown
Internal panel on: iGPU / dGPU
Setup variable name, GUID, data size:
Primary Display field: HII offset, option names and values
Internal Graphics field: HII offset, option names and values
Result: external POST logo / external GRUB / internal panel / OS behavior
Firmware normalization observed: yes/no/unknown
```

The reference model is MECHREVO X8 Pro. Contributors may include their own model if they choose, but must not include the service tag, serial number, or a photo of the label. Do not include unrelated DMI output "just in case".

## Git history and GitHub account

If you create a public repository, GitHub will show the repository owner and the author metadata of the commits you push. A commit author that is not linked to a GitHub account may show as unverified. Use a dedicated account or a non-personal author identity if you want separation between this project and your personal account. The initial local history prepared for this project uses a generic project author; review it before publishing.

GitHub may also display IP-derived or account metadata in audit logs, issue events, and notifications. Those are platform features, not data collected by this repository.

## Third-party tools

This project does not bundle a UEFI Shell, firmware extractor, or vendor firmware. If you use a third-party tool to obtain IFR text, review that tool's own privacy and licensing terms. Its output may contain vendor firmware text; do not paste it into this repository or an issue.

## Maintenance

If you believe personal data or vendor firmware has accidentally been committed, remove it from the current tree **and** the Git history before making the repository public, then rotate any credentials that were exposed. Deleting a file in a later commit is not enough if the earlier commit remains public.
