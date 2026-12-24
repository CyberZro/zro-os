# CyberZro OS

A Linux desktop for AI work, security testing and coding on one PC. It is built on [Aurora](https://getaurora.dev) (KDE Plasma) with the NVIDIA driver included.

| Part | What it does |
|---|---|
| **Zro** | The built-in assistant. Runs on your Claude plan, starts five helper agents when needed, and switches to a local model at your monthly limit. |
| **Command Center** | One window for Zro, approvals, client cases, security tools, the daily report, apps and backups. Press Meta+Z. |
| **Approvals** | Zro reads freely. It asks before it changes, sends, spends or deletes. Risky actions need your password. |
| **Client cases** | A separate encrypted folder and key per client, with evidence hashes and deletion after 90 days. |
| **Security toolboxes** | AI, web and API, network, cloud, forensics, wireless and robotics, each in its own container. Kali, BlackArch and Parrot open as full systems. |
| **VPN** | WireGuard with a kill switch that also covers startup. |
| **Backups** | Encrypted copies to two drives and one cloud bucket. |

## Guides

1. [Install](docs/install.md)
2. [Daily use](docs/daily-use.md)
3. [Backups and recovery](docs/recovery.md)
4. [What was tested, and known limits](docs/testing.md)

## How it is put together

- `Containerfile` and `build_files/` turn Aurora into CyberZro OS. If a check fails, nothing is published.
- `system_files/` is copied into the system as is. The tools are in `usr/lib/zro/zro`, the Command Center in `usr/share/zro/command-center`.
- `.github/workflows/build.yml` tests and publishes the system on every change, and each Monday and Thursday.
- `infra/aws-backup.yaml` creates the cloud backup bucket.
- `tests/` runs with `bash tests/link.sh && python3 -m pytest -q tests/`.

Code is under the Apache 2.0 license. Archivo is under the SIL Open Font License. The CyberZro name and marks are not covered by either license.
