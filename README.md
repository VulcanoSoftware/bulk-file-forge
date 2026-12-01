# ⚡ Bulk File Forge

A fast, cross-platform desktop tool that generates thousands of random files in seconds — for storage benchmarking, disk stress testing, and test fixtures. Pure Python (Tkinter GUI), no third-party dependencies.

## Features

- Multithreaded generation engine (up to 128 worker threads)
- Data modes: `os.urandom`, Mersenne Twister, readable ASCII, structured fake data (JSON/CSV/XML/logs), zero-filled, repeating pattern
- Fixed or random file sizes in Bytes / KB / MB / GB
- Naming patterns: prefix + index, UUIDv4, random alphanumeric, timestamp
- Extension presets (`.bin`, `.txt`, `.json`, `.csv`, `.log`, `.dat`, `.xml`) or custom ones
- Optional batch subfolders with a max files-per-folder limit
- Live progress bar, MB/s sparkline, and stats
- Cancel a run safely at any time

## Requirements

- Python 3.10+
- Tkinter (bundled with Python; on Debian/Ubuntu: `sudo apt install python3-tk`)

## Usage

```bash
python main.py
```

Pick an output folder, set the file count and sizes, choose extensions, data mode, and naming — then hit **Generate**.

## Build a Binary

```bash
pip install pyinstaller
pyinstaller --clean --noconfirm --onefile --windowed --name BulkFileForge main.py
```

Or let GitHub Actions do it: the workflow (`.github/workflows/release.yml`) builds binaries for Windows, Linux, and macOS on every commit, and attaches them to a GitHub Release when a `v*` tag is pushed:

```bash
git tag v1.0.0
git push origin v1.0.0
```
