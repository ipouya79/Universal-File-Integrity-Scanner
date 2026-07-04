"""Worker pool for parallel file scanning."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional

from file_scanner.binary_reader import BinaryReader
from file_scanner.config import ScannerConfig
from file_scanner.hash import Hasher
from file_scanner.logger import get_logger
from file_scanner.progress import ProgressDisplay, ScanStats
from file_scanner.report import FileResult, ReportGenerator
from file_scanner.resume import ResumeState
from file_scanner.scanner import FileDiscovery, FileEntry
from file_scanner.file_types.registry import CheckerRegistry


class ScanWorker:
    """Processes individual files using the appropriate checker."""

    def __init__(
        self,
        config: ScannerConfig,
        registry: CheckerRegistry,
        hasher: Hasher,
    ) -> None:
        self.config = config
        self.registry = registry
        self.hasher = hasher
        self._logger = get_logger("worker")

    def process(self, entry: FileEntry) -> FileResult:
        """Scan a single file and return the result."""
        start = time.monotonic()
        path = entry.path

        try:
            status, details, checker_name = self.registry.check_file(path)
        except Exception as e:
            self._logger.debug("Unexpected error checking %s: %s", path, e)
            status = "Unknown Error"
            details = f"Unexpected: {e}"
            checker_name = "error"

        duration = time.monotonic() - start

        # Compute hash if configured
        hash_value = ""
        if self.config.hash_mode.value != "none":
            hash_value = self.hasher.hash_file(path) or ""

        error_msg = ""
        if status not in ("Healthy", "Unsupported Format"):
            error_msg = details

        return FileResult(
            path=str(path),
            file_type=entry.extension,
            size=entry.size,
            status=status,
            error=error_msg,
            details=details,
            duration=duration,
            hash_value=hash_value,
        )


class ScanOrchestrator:
    """Coordinates parallel file scanning with progress tracking."""

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config
        self._logger = get_logger("orchestrator")
        self._stop_event = threading.Event()
        self._report: ReportGenerator | None = None

    def run(self) -> ScanStats:
        """Execute the full scan pipeline."""
        config = self.config

        # Initialize components
        reader = BinaryReader(config)
        registry = CheckerRegistry(config, reader)
        hasher = Hasher(config)
        worker = ScanWorker(config, registry, hasher)
        resume = ResumeState(config)
        report = ReportGenerator(config)
        self._report = report

        # Discover files
        discovery = FileDiscovery(config)
        self._logger.info("Counting files...")
        total_files = discovery.count_files_fast()
        self._logger.info("Found %d files to scan", total_files)

        if total_files == 0:
            self._logger.warning("No files found to scan")
            return ScanStats(0)

        stats = ScanStats(total_files)
        progress = ProgressDisplay(stats, config)

        # Resume support
        if config.resume:
            resume.start()

        self._logger.info(
            "Starting scan with %d workers, chunk size %d MB",
            config.workers, config.chunk_size // (1024 * 1024),
        )

        try:
            self._execute_scan(
                discovery, worker, stats, progress, resume, report
            )
        except KeyboardInterrupt:
            self._logger.info("Scan interrupted by user")
            self._stop_event.set()
        except Exception as e:
            self._logger.error("Scan failed: %s", e, exc_info=True)
        finally:
            # Always save resume state and generate reports
            if config.resume:
                resume.save()
            report.generate_all(stats)
            progress.finalize()

        return stats

    def _execute_scan(
        self,
        discovery: FileDiscovery,
        worker: ScanWorker,
        stats: ScanStats,
        progress: ProgressDisplay,
        resume: ResumeState,
        report: ReportGenerator,
    ) -> None:
        """Run the thread pool scan."""
        config = self.config
        batch_size = 1000  # Results batch size for report writing
        result_batch: List[FileResult] = []

        progress.init_display()

        with ThreadPoolExecutor(max_workers=config.workers) as executor:
            futures = {}

            for entry in discovery.discover():
                if self._stop_event.is_set():
                    break

                # Skip already completed files
                if resume.is_completed(str(entry.path)):
                    stats.increment("healthy", 0)  # Count as scanned
                    continue

                future = executor.submit(worker.process, entry)
                futures[future] = entry

                # Submit in batches to avoid memory buildup
                if len(futures) >= config.workers * 4:
                    result_batch = self._collect_results(
                        futures, stats, progress, resume, report, result_batch, batch_size
                    )

            # Collect remaining
            self._collect_results(
                futures, stats, progress, resume, report, result_batch, batch_size
            )

        # Final batch
        if result_batch:
            report.add_results_bulk(result_batch)

    def _collect_results(
        self,
        futures: dict,
        stats: ScanStats,
        progress: ProgressDisplay,
        resume: ResumeState,
        report: ReportGenerator,
        batch: List[FileResult],
        batch_size: int,
    ) -> List[FileResult]:
        """Collect completed futures and update progress."""
        for future in as_completed(futures):
            if self._stop_event.is_set():
                break

            try:
                result = future.result(timeout=self.config.timeout * 2)
            except Exception as e:
                self._logger.debug("Future failed: %s", e)
                continue

            entry = futures[future]
            stats.increment(result.status, result.size)
            progress.update()

            # Resume tracking
            if self.config.resume:
                resume.mark_completed(str(entry.path))
                if resume.should_save():
                    resume.save()
                    resume.reset_save_timer()

            batch.append(result)
            if len(batch) >= batch_size:
                report.add_results_bulk(batch)
                batch = []

        # Clear processed futures
        futures.clear()
        return batch

    def get_corrupted_paths(self) -> list[str]:
        """Return list of corrupted file paths from the last scan."""
        if hasattr(self, "_report") and self._report is not None:
            return sorted(self._report.get_corrupted_paths())
        return []

    def stop(self) -> None:
        """Signal the scanner to stop."""
        self._stop_event.set()
