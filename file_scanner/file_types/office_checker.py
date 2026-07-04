"""Office document validation (docx, xlsx, pptx, odt, ods, odp)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from file_scanner.logger import get_logger

OFFICE_EXTENSIONS = frozenset({
    "docx", "xlsx", "pptx", "odt", "ods", "odp",
    "docm", "xlsm", "pptm",
})


class OfficeChecker:
    """Validates Office documents (OOXML and ODF formats)."""

    NAME = "office"

    def __init__(self) -> None:
        self._logger = get_logger("checker.office")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()
        if ext not in OFFICE_EXTENSIONS:
            return ("Unsupported Format", f"Not an Office document: .{ext}")

        # All modern Office formats are ZIP-based
        if ext in ("odt", "ods", "odp"):
            return self._check_odf(path, ext)

        return self._check_ooxml(path, ext)

    def _check_ooxml(self, path: Path, ext: str) -> tuple[str, str]:
        """Validate Office Open XML (ZIP-based) document."""
        try:
            with zipfile.ZipFile(path, "r") as zf:
                # Verify ZIP integrity
                bad = zf.testzip()
                if bad is not None:
                    return ("Corrupted", f"CRC mismatch in ZIP entry: {bad}")

                entries = set(zf.namelist())

                # Validate required entries based on type
                if ext in ("docx", "docm"):
                    required = {"[Content_Types].xml", "word/document.xml"}
                elif ext in ("xlsx", "xlsm"):
                    required = {"[Content_Types].xml", "xl/workbook.xml"}
                elif ext in ("pptx", "pptm"):
                    required = {"[Content_Types].xml", "ppt/presentation.xml"}
                else:
                    required = {"[Content_Types].xml"}

                missing = required - entries
                if missing:
                    return ("Corrupted", f"Missing required entries: {missing}")

                # Verify XML files are parseable
                for entry_name in entries:
                    if entry_name.endswith(".xml") or entry_name.endswith(".rels"):
                        try:
                            data = zf.read(entry_name)
                            if not data or len(data) < 10:
                                return ("Corrupted", f"Empty or tiny XML: {entry_name}")
                            # Quick well-formedness check
                            if b"<" not in data[:100]:
                                return ("Corrupted", f"Invalid XML content: {entry_name}")
                        except Exception:
                            return ("Corrupted", f"Cannot read entry: {entry_name}")

                return ("Healthy", f"OOXML {ext.upper()}, {len(entries)} entries")

        except zipfile.BadZipFile as e:
            return ("Corrupted", f"Bad ZIP: {e}")
        except Exception as e:
            self._logger.debug("Office check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_odf(self, path: Path, ext: str) -> tuple[str, str]:
        """Validate ODF document (also ZIP-based)."""
        try:
            with zipfile.ZipFile(path, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    return ("Corrupted", f"CRC mismatch: {bad}")

                entries = set(zf.namelist())

                if ext == "odt":
                    required = {"content.xml", "meta.xml", "styles.xml"}
                elif ext == "ods":
                    required = {"content.xml", "meta.xml", "styles.xml"}
                elif ext == "odp":
                    required = {"content.xml", "meta.xml", "styles.xml"}
                else:
                    required = set()

                missing = required - entries
                if missing:
                    return ("Corrupted", f"Missing ODF entries: {missing}")

                return ("Healthy", f"ODF {ext.upper()}, {len(entries)} entries")

        except zipfile.BadZipFile as e:
            return ("Corrupted", f"Bad ZIP: {e}")
        except Exception as e:
            self._logger.debug("ODF check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in OFFICE_EXTENSIONS
