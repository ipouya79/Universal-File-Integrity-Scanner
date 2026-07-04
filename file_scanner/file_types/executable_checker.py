"""PE executable validation (exe, dll, sys, etc.)."""

from __future__ import annotations

import struct
from pathlib import Path

from file_scanner.logger import get_logger

PE_EXTENSIONS = frozenset({
    "exe", "dll", "sys", "ocx", "cpl", "drv", "scr", "com",
})


class ExecutableChecker:
    """Validates Windows PE executable structure."""

    NAME = "executable"

    def __init__(self) -> None:
        self._logger = get_logger("checker.executable")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()
        if ext not in PE_EXTENSIONS:
            return ("Unsupported Format", f"Not a PE executable: .{ext}")

        try:
            file_size = path.stat().st_size
        except OSError as e:
            return ("Unreadable", str(e))

        if file_size < 64:
            return ("Corrupted", "File too small for PE header")

        try:
            return self._validate_pe(path, file_size)
        except Exception as e:
            self._logger.debug("PE check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _validate_pe(self, path: Path, file_size: int) -> tuple[str, str]:
        """Validate PE executable structure."""
        with open(path, "rb") as f:
            # Read DOS header
            dos_header = f.read(64)
            if len(dos_header) < 64:
                return ("Corrupted", "Incomplete DOS header")

            # Check MZ signature
            if dos_header[:2] != b"MZ":
                return ("Corrupted", "Invalid MZ signature")

            # Get PE header offset
            pe_offset = struct.unpack_from("<I", dos_header, 60)[0]
            if pe_offset >= file_size:
                return ("Corrupted", f"PE offset {pe_offset} exceeds file size")

            # Read PE signature
            f.seek(pe_offset)
            pe_sig = f.read(4)
            if pe_sig != b"PE\x00\x00":
                return ("Corrupted", "Invalid PE signature")

            # Read COFF header
            coff_header = f.read(20)
            if len(coff_header) < 20:
                return ("Corrupted", "Incomplete COFF header")

            machine = struct.unpack_from("<H", coff_header, 0)[0]
            num_sections = struct.unpack_from("<H", coff_header, 2)[0]
            optional_header_size = struct.unpack_from("<H", coff_header, 16)[0]
            characteristics = struct.unpack_from("<H", coff_header, 18)[0]

            # Validate machine type
            valid_machines = {0x14c, 0x8664, 0x1c0, 0x1c4, 0x162, 0x166}
            if machine not in valid_machines:
                return ("Corrupted", f"Invalid machine type: 0x{machine:04x}")

            # Validate section count
            if num_sections == 0:
                return ("Corrupted", "No sections in PE file")
            if num_sections > 96:
                return ("Corrupted", f"Too many sections: {num_sections}")

            # Read optional header
            opt_header = f.read(optional_header_size)
            if len(opt_header) < optional_header_size:
                return ("Corrupted", "Incomplete optional header")

            # Check optional header magic
            if optional_header_size >= 2:
                opt_magic = struct.unpack_from("<H", opt_header, 0)[0]
                is_pe32_plus = opt_magic == 0x20b  # PE32+

            # Read section headers
            section_errors = []
            for i in range(num_sections):
                section_data = f.read(40)
                if len(section_data) < 40:
                    section_errors.append(f"Section {i}: incomplete header")
                    continue

                name = section_data[:8].rstrip(b"\x00").decode("ascii", errors="ignore")
                virtual_size = struct.unpack_from("<I", section_data, 8)[0]
                virtual_addr = struct.unpack_from("<I", section_data, 12)[0]
                raw_size = struct.unpack_from("<I", section_data, 16)[0]
                raw_offset = struct.unpack_from("<I", section_data, 20)[0]

                # Validate section offset
                if raw_offset > 0 and raw_offset >= file_size:
                    section_errors.append(f"Section '{name}': offset beyond EOF")
                if raw_offset > 0 and raw_offset + raw_size > file_size:
                    section_errors.append(f"Section '{name}': extends beyond EOF")

            if section_errors:
                return ("Corrupted", "; ".join(section_errors[:3]))

            # Determine type
            is_dll = bool(characteristics & 0x2000)
            pe_type = "DLL" if is_dll else "EXE"

            return ("Healthy", f"PE {pe_type}, {num_sections} sections")

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in PE_EXTENSIONS
