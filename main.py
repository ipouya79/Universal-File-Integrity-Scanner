"""Main entry point for the Universal File Integrity Scanner."""

from __future__ import annotations

import argparse
import signal
import sys
from pathlib import Path

from file_scanner.config import HashMode, LogLevel, ScannerConfig
from file_scanner.file_operations import CorruptedFileOperations
from file_scanner.logger import setup_logger
from file_scanner.worker import ScanOrchestrator


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="file_scanner",
        description="Universal File Integrity Scanner - detect corrupted files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py "E:\\Pouya SD"
  python main.py /mnt/data --hash sha256 --workers 8
  python main.py ./photos --extensions jpg,png --resume
  python main.py "D:\\Backup" --output results --timeout 60 --verbose
        """,
    )

    parser.add_argument(
        "target",
        help="Directory or file to scan",
    )
    parser.add_argument(
        "--workers", "-w",
        type=int,
        default=0,
        help="Number of worker threads (0 = auto-detect)",
    )
    parser.add_argument(
        "--hash", "-H",
        choices=["none", "md5", "sha256", "crc32"],
        default="none",
        help="Hash algorithm to use (default: none)",
    )
    parser.add_argument(
        "--resume", "-r",
        action="store_true",
        default=True,
        help="Enable resume support (default: True)",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Disable resume support",
    )
    parser.add_argument(
        "--output", "-o",
        default="scan_results",
        help="Output folder for reports (default: scan_results)",
    )
    parser.add_argument(
        "--timeout", "-t",
        type=float,
        default=30.0,
        help="Timeout per file in seconds (default: 30)",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=4,
        help="Read chunk size in MB (default: 4)",
    )
    parser.add_argument(
        "--extensions", "-e",
        type=str,
        default="",
        help="Comma-separated list of extensions to scan (default: all)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose/debug logging",
    )
    parser.add_argument(
        "--no-corrupted-list",
        action="store_true",
        help="Disable automatic generation of corrupted_files.txt",
    )
    parser.add_argument(
        "--move-corrupted",
        type=str,
        default="",
        metavar="DEST",
        help="Move corrupted files to DEST preserving directory structure",
    )
    parser.add_argument(
        "--copy-corrupted",
        type=str,
        default="",
        metavar="DEST",
        help="Copy corrupted files to DEST preserving directory structure",
    )
    parser.add_argument(
        "--delete-corrupted",
        action="store_true",
        help="Delete corrupted files (requires confirmation)",
    )
    parser.add_argument(
        "--quarantine",
        action="store_true",
        help="Move corrupted files into .Quarantine folder in output directory",
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="",
        help="Path to configuration JSON file",
    )

    return parser.parse_args()


def build_config(args: argparse.Namespace) -> ScannerConfig:
    """Build ScannerConfig from command-line arguments."""
    # Start from config file if provided
    if args.config:
        config_path = Path(args.config)
        if config_path.exists():
            config = ScannerConfig.load(config_path)
        else:
            print(f"Warning: Config file not found: {args.config}", file=sys.stderr)
            config = ScannerConfig()
    else:
        config = ScannerConfig()

    # Override with CLI args
    config.target_path = args.target

    if args.workers > 0:
        config.workers = args.workers

    config.hash_mode = HashMode(args.hash)
    config.resume = not args.no_resume
    config.output_folder = args.output
    config.timeout = args.timeout
    config.chunk_size = args.chunk_size * 1024 * 1024  # Convert MB to bytes

    if args.extensions:
        config.extensions = [e.strip() for e in args.extensions.split(",") if e.strip()]

    if args.verbose:
        config.log_level = LogLevel.DEBUG

    if args.no_corrupted_list:
        config.generate_corrupted_list = False

    config.move_corrupted = args.move_corrupted
    config.copy_corrupted = args.copy_corrupted
    config.delete_corrupted = args.delete_corrupted
    config.quarantine = args.quarantine

    return config


def main() -> int:
    """Main entry point."""
    args = parse_args()
    config = build_config(args)

    # Validate target
    target = Path(config.target_path)
    if not target.exists():
        print(f"Error: Target path does not exist: {config.target_path}", file=sys.stderr)
        return 1

    # Setup logger
    logger = setup_logger(config)
    logger.info("=" * 60)
    logger.info("Universal File Integrity Scanner")
    logger.info("=" * 60)
    logger.info("Target: %s", config.target_path)
    logger.info("Workers: %d", config.workers)
    logger.info("Hash: %s", config.hash_mode.value)
    logger.info("Chunk size: %d MB", config.chunk_size // (1024 * 1024))
    logger.info("Timeout: %.1fs", config.timeout)
    logger.info("Resume: %s", config.resume)
    logger.info("Output: %s", config.output_folder)

    # Setup signal handler
    orchestrator = ScanOrchestrator(config)

    def signal_handler(sig, frame):
        logger.info("Received signal %s, stopping...", sig)
        orchestrator.stop()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Run scan
    stats = orchestrator.run()

    # Execute corrupted file operations if requested
    corrupted_paths = orchestrator.get_corrupted_paths()
    if corrupted_paths and (
        config.move_corrupted or config.copy_corrupted
        or config.delete_corrupted or config.quarantine
    ):
        ops = CorruptedFileOperations(config)

        if config.move_corrupted:
            ops.move_files(corrupted_paths, config.move_corrupted)

        if config.copy_corrupted:
            ops.copy_files(corrupted_paths, config.copy_corrupted)

        if config.quarantine:
            ops.quarantine_files(corrupted_paths)

        if config.delete_corrupted:
            ops.delete_files(corrupted_paths)

    # Return exit code
    if stats.corrupted > 0 or stats.unknown_error > 0:
        return 2  # Issues found
    return 0


if __name__ == "__main__":
    sys.exit(main())
