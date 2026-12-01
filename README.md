# ⚡ Bulk File Forge

**Bulk Random File Generator — Pro Engine**

A blazing-fast, cross-platform desktop tool for generating thousands of random files in seconds. Built for storage benchmarking, disk stress testing, test-fixture seeding, and filesystem QA — wrapped in a sleek cyberpunk-styled Tkinter GUI with live throughput telemetry.

---

## ✨ Features

- **🚀 High-throughput engine** — multithreaded generation (1–128 worker threads, auto-tuned to your CPU) with 8 MB chunked writes and a 16 MB shared ring buffer.
- **🧬 Six data modes**
  - Fast OS Cryptographic Bytes (`os.urandom`)
  - Pseudo-Random Bytes (Mersenne Twister)
  - Readable ASCII Alphanumeric Text
  - Structured Fake Data (JSON / CSV / XML / syslog-style logs)
  - Sparse / Zero-Filled (ultra-fast disk stress)
  - Repeating Random Pattern (max SSD throughput)
- **📏 Flexible sizing** — fixed size or min/max random range in Bytes, KB, MB, or GB, with a live estimated-total readout.
- **🏷️ Naming patterns** — `Prefix + Index (file_0001)`, `UUIDv4`, `Random Alphanumeric`, or `Timestamp + Index`, with a custom prefix.
- **🗂️ Extension presets** — one-click `.bin`, `.txt`, `.json`, `.csv`, `.log`, `.dat`, `.xml` pills, plus comma-separated custom extensions.
- **📁 Batch subfolders** — automatically split output into `batch_0001`, `batch_0002`, … with a configurable max files per folder.
- **📊 Live telemetry** — neon progress bar, MB/s throughput sparkline, file/data counters, and elapsed time, all updated in real time.
- **⚡ Quick presets** — one-click workloads like `10k × 512KB`, `100 × 100MB`, and `1 × 10GB Stress`.
- **🛑 Safe cancellation** — stop a run mid-flight without corrupting partial batches.
- **🎨 Polished UI** — rounded cards, hover transitions, and a dark cyberpunk theme rendered with pure Tkinter Canvas.

## 🖥️ Requirements

- Python **3.10+** (uses `str | None` type hints and `random.randbytes`)
- Tkinter (bundled with the standard Python installer on Windows and macOS; on Debian/Ubuntu: `sudo apt install python3-tk`)

No third-party packages required — the entire app runs on the Python standard library.

## 🚀 Usage

```bash
python main.py
```

1. Pick an **output directory** (defaults to `~/BulkRandomFiles`).
2. Choose the **number of files** and a **size mode** (fixed or min/max range).
3. Select the **extensions** to generate.
4. Pick a **data mode** and **naming pattern**.
5. Optionally enable **batch subfolders** and tune the **worker thread count**.
6. Hit **Generate** and watch the live telemetry.

### Example workloads

| Goal | Suggested setup |
| --- | --- |
| Fill / wipe a drive quickly | `Sparse / Zero-Filled`, 1–128 threads, large fixed size |
| Benchmark sustained SSD write speed | `Repeating Random Pattern`, 10 GB+ files |
| Seed test fixtures for a parser | `Structured Fake Data` with `.json` / `.csv` / `.xml` |
| Create realistic anonymous payloads | `Readable ASCII` or `os.urandom` with mixed extensions |

## 📦 Building a Standalone Binary

You can package the app into a single executable with [PyInstaller](https://pyinstaller.org/):

```bash
pip install pyinstaller
pyinstaller --clean --noconfirm --onefile --windowed --name BulkFileForge main.py
```

The binary lands in `dist/BulkFileForge` (`.exe` on Windows).

### Automated builds

This repo ships with a GitHub Actions workflow (`.github/workflows/release.yml`) that builds native binaries for **Windows (x64)**, **Linux (x64)**, and **macOS (Intel + Apple Silicon)**.

To cut a release:

```bash
git tag v1.0.0
git push origin v1.0.0
```

The workflow compiles the app on every OS, attaches the binaries to a GitHub Release, and can also be triggered manually from the **Actions** tab via *Run workflow*.

## 🗂️ Project Structure

```
bulk-file-forge/
├── main.py                            # Entire application (GUI + generation engine)
├── .github/workflows/release.yml      # Cross-platform binary build & release pipeline
└── README.md
```

## 🤝 Contributing

Issues and pull requests are welcome! Ideas worth exploring:

- Pause/resume support for long-running generations
- Checksummed manifests of generated files
- Configurable structured-data templates
- CLI headless mode for CI usage

## 📄 License

All rights reserved © VulcanoSoftware. Add a `LICENSE` file to change or clarify distribution terms.
