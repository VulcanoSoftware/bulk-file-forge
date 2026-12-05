# ⚡ Bulk File Forge 

[![Build & Release](https://github.com/VulcanoSoftware/bulk-file-forge/actions/workflows/release.yml/badge.svg)](https://github.com/VulcanoSoftware/bulk-file-forge/actions/workflows/release.yml)

A fast, cross-platform desktop tool that generates thousands of random files in seconds — built for storage benchmarking, disk stress testing, and test jobs. Pure Python with a Frutiger Aero pygame GUI — the only third-party dependency is `pygame`.

## 📦 Download

Ready-to-run binaries are built automatically on every commit:

| Platform | Binary |
| --- | --- |
| Windows x64 | `BulkFileForge-windows-x64.exe` |
| Linux x64 / ARM64 | `BulkFileForge-linux-x64` / `BulkFileForge-linux-arm64` |
| macOS Intel / Apple Silicon | `BulkFileForge-macos-x64.zip` / `BulkFileForge-macos-arm64.zip` (`.app` bundles) |

Grab them from the [Releases](https://github.com/VulcanoSoftware/bulk-file-forge/releases) page, or from the artifacts of any [Actions](https://github.com/VulcanoSoftware/bulk-file-forge/actions) run.

The **Latest Build** release always points at the newest commit, and every commit to `main` also gets its own permanent `build-<sha>` release, so older builds stay downloadable.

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
| Random bytes (secure, realistic data) | Realistic incompressible data (`os.urandom`) |
| Random bytes (fast) | Fast generation, lower entropy |
| Readable text (letters and digits) | Human-readable payload testing |
| Fake structured data (JSON / CSV / XML) | Realistic JSON / CSV / XML / log fixtures |
| Zero-filled (fastest disk stress) | Ultra-fast disk fill / stress |
| Repeating pattern (max SSD speed) | Max sustained SSD write throughput |

## ▶️ Run from Source

Requires Python 3.10+ and pygame:

```bash
pip install pygame
```

```bash
python main.py
```

Pick an output folder, set the file count and sizes, choose extensions, data mode, and naming — then hit **Generate**.
