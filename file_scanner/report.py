"""Report generation (CSV, JSON, summary, corrupted files list)."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional, Set

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger
from file_scanner.progress import ScanStats


# Statuses considered "corrupted" for the corrupted files list
CORRUPTED_STATUSES = frozenset({
    "Corrupted",
    "Unreadable",
    "Partially Readable",
    "Decode Error",
    "CRC Error",
    "Integrity Check Failed",
})


@dataclass
class FileResult:
    """Result of scanning a single file."""
    path: str
    file_type: str
    size: int
    status: str
    error: str = ""
    details: str = ""
    duration: float = 0.0
    hash_value: str = ""

    @property
    def is_corrupted(self) -> bool:
        """Check if this file's status indicates corruption."""
        return self.status in CORRUPTED_STATUSES


class ReportGenerator:
    """Generates CSV, JSON, summary, and corrupted files list from scan results."""

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config
        self._logger = get_logger("report")
        self._results: List[FileResult] = []
        self._output_dir = config.output_dir

    def add_result(self, result: FileResult) -> None:
        """Add a scan result."""
        self._results.append(result)

    def add_results_bulk(self, results: List[FileResult]) -> None:
        """Add multiple scan results at once."""
        self._results.extend(results)

    def generate_all(self, stats: ScanStats) -> None:
        """Generate all report files."""
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._generate_csv()
        self._generate_json()
        self._generate_summary(stats)
        if self.config.generate_corrupted_list:
            self._generate_corrupted_list()
        self._logger.info("Reports generated in %s", self._output_dir)

    def get_corrupted_paths(self) -> Set[str]:
        """Get all corrupted file paths from current results."""
        return {r.path for r in self._results if r.is_corrupted}

    def _generate_csv(self) -> None:
        """Generate CSV report."""
        csv_path = self._output_dir / "report.csv"
        try:
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Path", "Type", "Size", "Status", "Error",
                    "Details", "Duration", "Hash",
                ])
                for r in self._results:
                    writer.writerow([
                        r.path, r.file_type, r.size, r.status,
                        r.error, r.details, f"{r.duration:.3f}", r.hash_value,
                    ])
            self._logger.info("CSV report: %s (%d rows)", csv_path, len(self._results))
        except OSError as e:
            self._logger.error("Failed to write CSV: %s", e)

    def _generate_json(self) -> None:
        """Generate JSON report."""
        json_path = self._output_dir / "report.json"
        try:
            data = {
                "total_files": len(self._results),
                "results": [asdict(r) for r in self._results],
            }
            json_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self._logger.info("JSON report: %s", json_path)
        except OSError as e:
            self._logger.error("Failed to write JSON: %s", e)

    def _generate_corrupted_list(self) -> None:
        """Generate corrupted_files.txt with resume support (no duplicates)."""
        list_path = self._output_dir / self.config.corrupted_list_file
        try:
            # Load existing entries from previous runs
            existing: Set[str] = set()
            if list_path.exists():
                existing = {
                    line.strip()
                    for line in list_path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                }

            # Add newly discovered corrupted files
            new_corrupted = {r.path for r in self._results if r.is_corrupted}
            all_corrupted = sorted(existing | new_corrupted)

            list_path.write_text(
                "\n".join(all_corrupted) + ("\n" if all_corrupted else ""),
                encoding="utf-8",
            )

            added = len(all_corrupted) - len(existing)
            if added > 0:
                self._logger.info(
                    "Corrupted files list: %s (%d new, %d total)",
                    list_path, added, len(all_corrupted),
                )
            else:
                self._logger.info(
                    "Corrupted files list: %s (%d entries)", list_path, len(all_corrupted)
                )
        except OSError as e:
            self._logger.error("Failed to write corrupted files list: %s", e)

    def _generate_summary(self, stats: ScanStats) -> None:
        """Generate human-readable summary."""
        summary_path = self._output_dir / "summary.txt"
        try:
            from file_scanner.utils import format_duration, format_size, format_speed
            lines = [
                "=" * 60,
                "  FILE INTEGRITY SCAN SUMMARY",
                "=" * 60,
                "",
                f"  Total files scanned:  {stats.scanned_files:,}",
                f"  Scan duration:        {format_duration(stats.elapsed)}",
                f"  Average speed:        {format_speed(stats.speed)}",
                "",
                "  Results:",
                f"    Healthy:            {stats.healthy:,}",
                f"    Corrupted:          {stats.corrupted:,}",
                f"    Unreadable:         {stats.unreadable:,}",
                f"    Partially Readable: {stats.partial:,}",
                f"    Permission Denied:  {stats.permission_denied:,}",
                f"    Timeout:            {stats.timeout:,}",
                f"    Unsupported Format: {stats.unsupported:,}",
                f"    Unknown Error:      {stats.unknown_error:,}",
                "",
                "=" * 60,
            ]
            summary_path.write_text("\n".join(lines), encoding="utf-8")
            self._logger.info("Summary: %s", summary_path)
        except OSError as e:
            self._logger.error("Failed to write summary: %s", e)
