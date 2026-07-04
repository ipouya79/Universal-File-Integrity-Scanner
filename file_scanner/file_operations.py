"""Corrupted file operations: move, copy, delete, quarantine."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import List

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger


class CorruptedFileOperations:
    """Handles move, copy, delete, and quarantine of corrupted files."""

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config
        self._logger = get_logger("corrupted_ops")
        self._target = Path(config.target_path)
        self._actions_log_path = config.output_dir / config.actions_log_file

    def _log_action(
        self,
        action: str,
        original: str,
        destination: str = "",
        result: str = "success",
        error: str = "",
    ) -> None:
        """Write an action to corrupted_actions.log."""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        parts = [
            f"[{timestamp}]",
            f"Action: {action}",
            f"Source: {original}",
        ]
        if destination:
            parts.append(f"Destination: {destination}")
        parts.append(f"Result: {result}")
        if error:
            parts.append(f"Error: {error}")

        line = " | ".join(parts) + "\n"

        try:
            self._actions_log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._actions_log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError as e:
            self._logger.error("Failed to write actions log: %s", e)

        if result == "success":
            self._logger.info("%s: %s -> %s", action, original, destination or "(deleted)")
        else:
            self._logger.warning("%s failed for %s: %s", action, original, error)

    def _resolve_destination(self, original: str, dest_root: str) -> Path:
        """Map an original file path to a destination preserving directory structure."""
        try:
            src = Path(original)
            # Compute relative path from scan target
            relative = src.relative_to(self._target)
            dest = Path(dest_root) / relative
        except ValueError:
            # If relative_to fails, use just the filename
            dest = Path(dest_root) / Path(original).name
        return dest

    def _safe_dest(self, dest: Path) -> Path:
        """Ensure we never overwrite an existing file."""
        if not dest.exists():
            return dest
        stem = dest.stem
        suffix = dest.suffix
        parent = dest.parent
        counter = 1
        while True:
            candidate = parent / f"{stem}_{counter}{suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

    def move_files(self, corrupted_paths: List[str], dest_root: str) -> int:
        """Move corrupted files to destination, preserving directory structure.

        Returns the number of successfully moved files.
        """
        moved = 0
        dest_root_path = Path(dest_root)

        for src_path_str in corrupted_paths:
            src = Path(src_path_str)
            if not src.exists():
                self._log_action("move", src_path_str, result="skipped", error="File not found")
                continue

            dest = self._resolve_destination(src_path_str, dest_root)
            dest = self._safe_dest(dest)

            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                self._log_action("move", src_path_str, str(dest))
                moved += 1
            except Exception as e:
                self._log_action("move", src_path_str, str(dest), result="failed", error=str(e))

        self._logger.info("Moved %d / %d corrupted files", moved, len(corrupted_paths))
        return moved

    def copy_files(self, corrupted_paths: List[str], dest_root: str) -> int:
        """Copy corrupted files to destination, preserving directory structure.

        Returns the number of successfully copied files.
        """
        copied = 0

        for src_path_str in corrupted_paths:
            src = Path(src_path_str)
            if not src.exists():
                self._log_action("copy", src_path_str, result="skipped", error="File not found")
                continue

            dest = self._resolve_destination(src_path_str, dest_root)
            dest = self._safe_dest(dest)

            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(dest))
                self._log_action("copy", src_path_str, str(dest))
                copied += 1
            except Exception as e:
                self._log_action("copy", src_path_str, str(dest), result="failed", error=str(e))

        self._logger.info("Copied %d / %d corrupted files", copied, len(corrupted_paths))
        return copied

    def delete_files(self, corrupted_paths: List[str]) -> int:
        """Delete corrupted files after confirmation.

        Returns the number of successfully deleted files.
        """
        if not corrupted_paths:
            self._logger.info("No corrupted files to delete")
            return 0

        # Confirmation prompt
        print(f"\nWARNING: About to delete {len(corrupted_paths)} corrupted file(s):")
        for p in corrupted_paths[:20]:
            print(f"  {p}")
        if len(corrupted_paths) > 20:
            print(f"  ... and {len(corrupted_paths) - 20} more")

        confirm = input("\nType 'YES' to confirm deletion: ").strip()
        if confirm != "YES":
            self._logger.info("Deletion cancelled by user")
            print("Deletion cancelled.")
            return 0

        deleted = 0
        for src_path_str in corrupted_paths:
            src = Path(src_path_str)
            if not src.exists():
                self._log_action("delete", src_path_str, result="skipped", error="File not found")
                continue

            try:
                src.unlink()
                self._log_action("delete", src_path_str)
                deleted += 1
            except Exception as e:
                self._log_action("delete", src_path_str, result="failed", error=str(e))

        self._logger.info("Deleted %d / %d corrupted files", deleted, len(corrupted_paths))
        return deleted

    def quarantine_files(self, corrupted_paths: List[str]) -> int:
        """Move corrupted files into a hidden Quarantine folder inside the output directory.

        Preserves original folder structure relative to the scan target.
        Returns the number of successfully quarantined files.
        """
        quarantine_root = self.config.output_dir / ".Quarantine"
        quarantined = 0

        for src_path_str in corrupted_paths:
            src = Path(src_path_str)
            if not src.exists():
                self._log_action("quarantine", src_path_str, result="skipped", error="File not found")
                continue

            dest = self._resolve_destination(src_path_str, str(quarantine_root))
            dest = self._safe_dest(dest)

            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                self._log_action("quarantine", src_path_str, str(dest))
                quarantined += 1
            except Exception as e:
                self._log_action("quarantine", src_path_str, str(dest), result="failed", error=str(e))

        self._logger.info("Quarantined %d / %d corrupted files", quarantined, len(corrupted_paths))
        return quarantined
