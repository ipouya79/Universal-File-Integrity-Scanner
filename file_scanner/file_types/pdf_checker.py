"""PDF format validation."""

from __future__ import annotations

import re
from pathlib import Path

from file_scanner.logger import get_logger

PDF_EXTENSIONS = frozenset({"pdf"})


class PdfChecker:
    """Validates PDF files by checking structure and cross-reference table."""

    NAME = "pdf"

    def __init__(self) -> None:
        self._logger = get_logger("checker.pdf")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()
        if ext not in PDF_EXTENSIONS:
            return ("Unsupported Format", f"Not a PDF: .{ext}")

        try:
            file_size = path.stat().st_size
        except OSError as e:
            return ("Unreadable", str(e))

        if file_size < 5:
            return ("Corrupted", "File too small for PDF")

        try:
            return self._validate_pdf(path, file_size)
        except Exception as e:
            self._logger.debug("PDF check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _validate_pdf(self, path: Path, file_size: int) -> tuple[str, str]:
        """Full PDF structure validation."""
        with open(path, "rb") as f:
            # Check PDF header
            header = f.read(8)
            if not header.startswith(b"%PDF"):
                return ("Corrupted", "Invalid PDF header")

            # Check for version
            version = header[:8].decode("ascii", errors="ignore").strip()
            if not re.match(r"%PDF-\d\.\d", version):
                return ("Corrupted", f"Invalid PDF version: {version}")

            # Check for encryption
            f.seek(0)
            content = f.read(min(1024, file_size))
            if b"/Encrypt" in content:
                return ("Healthy", f"{version} (encrypted)")

            # Read the last 1024 bytes for EOF marker
            read_size = min(1024, file_size)
            f.seek(max(0, file_size - read_size))
            tail = f.read()

            # Check for %%EOF
            if b"%%EOF" not in tail:
                return ("Corrupted", "Missing %%EOF marker")

            # Check for xref table
            has_xref = b"/xref" in tail or b"startxref" in tail
            # Also check in beginning
            f.seek(0)
            head = f.read(min(4096, file_size))
            has_xref = has_xref or b"/xref" in head or b"startxref" in head

            # Check for linearized PDF
            is_linearized = b"Linearized" in content

            # Count pages
            pages = self._count_pages(path, file_size)

            # Try reading full structure with pypdf if available
            try:
                return self._pypdf_check(path, version)
            except ImportError:
                pass

            info_parts = [version]
            if is_linearized:
                info_parts.append("linearized")
            if pages > 0:
                info_parts.append(f"{pages} pages")

            return ("Healthy", ", ".join(info_parts))

    def _count_pages(self, path: Path, file_size: int) -> int:
        """Estimate page count by scanning for /Type /Page entries."""
        try:
            import re
            with open(path, "rb") as f:
                count = 0
                while True:
                    chunk = f.read(256 * 1024)
                    if not chunk:
                        break
                    count += len(re.findall(rb"/Type\s*/Page[^s]", chunk))
                return count
        except Exception:
            return 0

    def _pypdf_check(self, path: Path, version: str) -> tuple[str, str]:
        """Validate using pypdf library."""
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            pages = len(reader.pages)
            is_encrypted = reader.is_encrypted

            if is_encrypted:
                return ("Healthy", f"{version}, {pages} pages, encrypted")

            # Try to read first page
            if pages > 0:
                reader.pages[0].extract_text()

            return ("Healthy", f"{version}, {pages} pages")

        except ImportError:
            raise
        except Exception as e:
            return ("Corrupted", f"pypdf error: {e}")

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in PDF_EXTENSIONS
