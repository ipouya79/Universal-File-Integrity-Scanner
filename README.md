# Universal File Integrity Scanner

A production-quality, cross-platform file integrity scanner that detects corrupted, unreadable, damaged, truncated, or structurally invalid files across millions of files and multi-terabyte drives.

## Features

- **Format-aware validation**: Validates files according to their format (images, video, audio, archives, PDFs, Office documents, SQLite, executables)
- **Generic streaming**: Every file is fully streamed byte-by-byte, even unknown formats
- **Parallel processing**: Multi-threaded scanning with auto-detected optimal worker count
- **Memory efficient**: Streaming architecture, never loads entire files into RAM
- **Resume support**: Interrupted scans continue automatically from where they left off
- **Professional progress UI**: Real-time progress bar with ETA, speed, and statistics
- **Comprehensive reporting**: CSV, JSON, and summary text reports
- **Configurable hashing**: Optional MD5, SHA256, or CRC32 computation
- **Cross-platform**: Works on Windows, Linux, and macOS

## Installation

```bash
# Clone or download the project
cd Universal-File-Integrity-Scanner

# Install dependencies
pip install -r requirements.txt

# Optional: install FFmpeg for video/audio validation
# Windows: download from https://ffmpeg.org/download.html and add to PATH
# Linux: sudo apt install ffmpeg
# macOS: brew install ffmpeg
```

## Quick Start

```bash
# Scan a directory
python main.py "E:\Pouya SD"

# Scan with SHA256 hashing
python main.py /mnt/data --hash sha256

# Scan only images
python main.py ./photos --extensions jpg,png,gif
```

## CLI Usage

```
python main.py <target> [options]

Positional:
  target                  Directory or file to scan

Options:
  --workers, -w INT       Worker threads (0 = auto-detect, default: 0)
  --hash, -H {none,md5,sha256,crc32}
                          Hash algorithm (default: none)
  --resume / --no-resume  Enable/disable resume (default: enabled)
  --output, -o PATH       Output folder (default: scan_results)
  --timeout, -t FLOAT     Per-file timeout in seconds (default: 30)
  --chunk-size INT        Read chunk size in MB (default: 4)
  --extensions, -e LIST   Comma-separated extensions to scan
  --verbose, -v           Enable debug logging
  --config, -c PATH       Load config from JSON file

Corrupted File Management:
  --no-corrupted-list     Disable automatic corrupted_files.txt generation
  --move-corrupted DEST   Move corrupted files to DEST (preserves structure)
  --copy-corrupted DEST   Copy corrupted files to DEST (preserves structure)
  --delete-corrupted      Delete corrupted files (requires confirmation)
  --quarantine            Move corrupted to .Quarantine in output directory
```

## Examples

```bash
# Full scan of SD card
python main.py "E:\Pouya SD" --verbose

# Scan with 8 workers and SHA256
python main.py /mnt/backup -w 8 --hash sha256

# Scan only video files with longer timeout
python main.py ./media --extensions mp4,mkv,avi --timeout 120

# Output to custom folder
python main.py ./data -o /tmp/scan_results

# Scan a single file
python main.py important.pdf

# Move corrupted files to recovery folder
python main.py "E:\Pouya SD" --move-corrupted "E:\Recovered"

# Quarantine corrupted files
python main.py "E:\Pouya SD" --quarantine

# Delete corrupted files (with confirmation prompt)
python main.py "E:\Pouya SD" --delete-corrupted
```

## Supported Formats

### Images
jpg, jpeg, png, gif, bmp, webp, tiff, heif, heic, ico, ppm, pgm

### Video
mp4, mkv, avi, mov, wmv, flv, mpeg, mpg, webm, m4v, ts, vob, 3gp, mts

### Audio
mp3, aac, wav, ogg, opus, flac, m4a, wma, ape, alac, aiff, mid, midi

### Archives
zip, tar, gz, tgz, bz2, xz, 7z, rar

### Documents
pdf, docx, xlsx, pptx, odt, ods, odp, docm, xlsm, pptm

### Databases
db, sqlite, sqlite3, db3, sdb, s3db

### Executables
exe, dll, sys, ocx, cpl, drv, scr, com

### All Other Files
Every file is fully streamed regardless of extension.

## Configuration

Create a `scanner_config.json` file:

```json
{
  "target_path": "",
  "workers": 8,
  "chunk_size": 4194304,
  "timeout": 30.0,
  "hash_mode": "sha256",
  "output_folder": "scan_results",
  "log_level": "INFO",
  "retry_count": 2,
  "resume": true,
  "enabled_validators": [
    "generic", "image", "video", "audio",
    "archive", "pdf", "office", "sqlite", "executable"
  ]
}
```

Use it: `python main.py /path --config scanner_config.json`

## Output Files

After scanning, the output folder contains:

- **report.csv** - Full results in CSV format (Path, Type, Size, Status, Error, Details, Duration, Hash)
- **report.json** - Full results in JSON format
- **summary.txt** - Human-readable summary with statistics
- **corrupted_files.txt** - One corrupted file path per line (sorted, deduplicated)
- **corrupted_actions.log** - Log of move/copy/delete/quarantine operations
- **scan.log** - Detailed log with timestamps and errors
- **scan_progress.json** - Resume state for interrupted scans

## Status Categories

| Status | Description |
|--------|-------------|
| Healthy | File is fully readable and structurally valid |
| Corrupted | File has structural damage, CRC errors, or decode failures |
| Unreadable | File cannot be read (disk errors, bad sectors) |
| Partially Readable | Only part of the file could be read (truncation) |
| Permission Denied | Insufficient permissions to read the file |
| Timeout | File took too long to process |
| Unsupported Format | No validator available for this file type |
| Unknown Error | Unexpected error during validation |

## Performance Tips

1. **Use SSDs**: Scanning on SSD is significantly faster than HDD
2. **Increase workers for SSDs**: `--workers 16` for fast storage
3. **Reduce workers for HDDs**: `--workers 2` to avoid seek thrashing
4. **Increase timeout for large videos**: `--timeout 120`
5. **Use extension filtering**: `--extensions jpg,png` to skip irrelevant files
6. **Disable hashing**: Keep `--hash none` unless you need checksums
7. **Use resume**: If scanning millions of files, resume ensures progress is saved

## Architecture

```
file_scanner/
    main.py              CLI entry point and argument parsing
    config.py            Configuration management
    scanner.py           File discovery and directory traversal
    worker.py            Thread pool orchestration and worker logic
    binary_reader.py     Streaming binary reader (never loads full files)
    hash.py              Configurable hash computation
    progress.py          Terminal progress display with ETA
    logger.py            Logging configuration
    report.py            CSV, JSON, and summary report generation
    resume.py            Interrupt/resume state persistence
    utils.py             Formatting and utility functions
    file_types/
        registry.py      Checker registry and dispatch
        generic_checker.py    Full-stream validation for any file
        image_checker.py      Pillow-based image validation
        video_checker.py      FFmpeg-based video decode validation
        audio_checker.py      FFmpeg-based audio decode validation
        archive_checker.py    ZIP/TAR/RAR/7z structure validation
        pdf_checker.py        PDF structure and xref validation
        office_checker.py     OOXML/ODF document validation
        sqlite_checker.py     SQLite PRAGMA integrity_check
        executable_checker.py PE header and section validation
```

## Limitations

- **RAR validation** requires external `unrar` tool for full verification
- **7z validation** only checks header magic; full validation requires `py7zr`
- **Video validation** requires FFmpeg installed and in PATH
- **Very large ZIP files** (>4GB) may require significant memory for CRC validation
- **Encrypted files** are reported but cannot be content-validated
- **Compressed files** (gzip, bz2) are fully streamed through decompression

## License

MIT License
