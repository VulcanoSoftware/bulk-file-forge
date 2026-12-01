# ⚡ Bulk File Forge

[![Build & Release](https://github.com/VulcanoSoftware/bulk-file-forge/actions/workflows/release.yml/badge.svg)](https://github.com/VulcanoSoftware/bulk-file-forge/actions/workflows/release.yml)

A fast, cross-platform desktop tool that generates thousands of random files in seconds — built for storage benchmarking, disk stress testing, and test fixtures. Pure Python (Tkinter GUI), zero third-party dependencies.

## 📦 Download

Ready-to-run binaries are built automatically on every commit:

| Platform | Binary |
| --- | --- |
| Windows x64 | `BulkFileForge-windows-x64.exe` |
| Linux x64 / ARM64 | `BulkFileForge-linux-x64` / `BulkFileForge-linux-arm64` |
| macOS Intel / Apple Silicon | `BulkFileForge-macos-x64` / `BulkFileForge-macos-arm64` |

Grab them from the [Releases](https://github.com/VulcanoSoftware/bulk-file-forge/releases) page, or from the artifacts of any [Actions](https://github.com/VulcanoSoftware/bulk-file-forge/actions) run.

## ✨ Features

- **Multithreaded engine** — up to 128 worker threads, auto-tuned to your CPU
- **Six data modes** — see the table below
- **Flexible sizing** — fixed or min/max random range in Bytes / KB / MB / GB
- **Naming patterns** — prefix + index, UUIDv4, random alphanumeric, timestamp
- **Extensions** — presets (`.bin`, `.txt`, `.json`, `.csv`, `.log`, `.dat`, `.xml`) or custom ones
- **Batch subfolders** — optional split with a max files-per-folder limit
- **Live telemetry** — progress bar, MB/s sparkline, and real-time stats
- **Safe cancel** — stop a run at any point without leaving broken batches

### Data modes

| Mode | Best for |
| --- | --- |
| Fast OS Cryptographic Bytes | Realistic incompressible data (`os.urandom`) |
| Pseudo-Random Bytes | Fast generation, lower entropy |
| Readable ASCII Alphanumeric Text | Human-readable payload testing |
| Structured Fake Data | Realistic JSON / CSV / XML / log fixtures |
| Sparse / Zero-Filled | Ultra-fast disk fill / stress |
| Repeating Random Pattern | Max sustained SSD write throughput |

## ▶️ Run from Source

Requires Python 3.10+ (Tkinter is bundled with Python; on Debian/Ubuntu: `sudo apt install python3-tk`).

```bash
python main.py
```

Pick an output folder, set the file count and sizes, choose extensions, data mode, and naming — then hit **Generate**.

## ⚙️ Releases

Cutting a release is one command — the workflow builds all five binaries and attaches them to the release automatically:

```bash
git tag v1.0.0
git push origin v1.0.0
```
