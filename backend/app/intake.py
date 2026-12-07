"""Validate uploaded files and expand ZIPs safely (type, size, count, zip bombs)."""

import io
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import PurePosixPath

ALLOWED = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class Limits:
    max_file_bytes: int
    max_files: int
    max_zip_entries: int
    max_zip_bytes: int


@dataclass
class Intake:
    name: str
    ext: str
    data: bytes


@dataclass
class IntakeResult:
    accepted: list[Intake] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)  # (name, reason)


def clean_name(raw: str) -> str:
    base = PurePosixPath(raw.replace("\\", "/")).name
    return _CTRL.sub("", base).strip()[:200] or "file"


def _ext(name: str) -> str:
    return PurePosixPath(name.lower()).suffix


def _looks_right(ext: str, data: bytes) -> str | None:
    """Return a reason if the content does not match the extension, else None."""
    if ext == ".pdf":
        return None if b"%PDF-" in data[:1024] else "not a real PDF file"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if "word/document.xml" not in z.namelist():
                return "not a Word (.docx) document"
            if any(i.flag_bits & 1 for i in z.infolist()):
                return "password-protected"
    except zipfile.BadZipFile:
        return "not a real Word (.docx) document"
    return None


def _read_capped(stream, cap: int) -> bytes | None:
    data = stream.read(cap + 1)
    return None if len(data) > cap else data


def intake(files: list[tuple[str, bytes]], limits: Limits) -> IntakeResult:
    """`files` are (filename, bytes) with bytes already capped by the caller."""
    out = IntakeResult()

    def add(name: str, ext: str, data: bytes, label: str | None = None) -> None:
        label = label or name
        if len(out.accepted) >= limits.max_files:
            out.rejected.append((label, f"more than {limits.max_files} files in one upload"))
        elif len(data) > limits.max_file_bytes:
            out.rejected.append((label, f"larger than {limits.max_file_bytes // 1_000_000} MB"))
        elif not data:
            out.rejected.append((label, "empty file"))
        elif (why := _looks_right(ext, data)) is not None:
            out.rejected.append((label, why))
        else:
            out.accepted.append(Intake(name, ext, data))

    for raw_name, data in files:
        name = clean_name(raw_name)
        ext = _ext(name)
        if ext in ALLOWED:
            add(name, ext, data)
        elif ext == ".zip":
            _expand_zip(name, data, limits, add, out)
        else:
            out.rejected.append((name, "only PDF, DOCX and ZIP files are accepted"))
    return out


def _expand_zip(name, data, limits, add, out) -> None:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        out.rejected.append((name, "not a valid ZIP file"))
        return
    with z:
        entries = [i for i in z.infolist() if not i.is_dir()]
        if len(entries) > limits.max_zip_entries:
            out.rejected.append((name, f"ZIP holds more than {limits.max_zip_entries} files"))
            return
        if sum(i.file_size for i in entries) > limits.max_zip_bytes:
            out.rejected.append((name, "ZIP expands to more than the allowed total size"))
            return
        total = 0
        for info in entries:
            entry = clean_name(info.filename)
            label = f"{name}: {entry}"
            if info.filename.startswith("__MACOSX/") or entry.startswith("."):
                continue
            ext = _ext(entry)
            if info.flag_bits & 1:
                out.rejected.append((label, "password-protected"))
            elif ext == ".zip":
                out.rejected.append((label, "ZIP files inside ZIP files are not accepted"))
            elif ext not in ALLOWED:
                out.rejected.append((label, "only PDF and DOCX files are accepted"))
            else:
                # Do not trust the header's size: read with a hard cap.
                try:
                    with z.open(info) as fh:
                        body = _read_capped(fh, limits.max_file_bytes)
                except (
                    zipfile.BadZipFile,
                    zlib.error,
                    RuntimeError,
                    NotImplementedError,
                    EOFError,
                ):
                    out.rejected.append((label, "could not be read (corrupt entry)"))
                    continue
                if body is None:
                    out.rejected.append(
                        (label, f"larger than {limits.max_file_bytes // 1_000_000} MB")
                    )
                    continue
                total += len(body)
                if total > limits.max_zip_bytes:
                    out.rejected.append((label, "ZIP expands to more than the allowed total size"))
                    return
                add(entry, ext, body, label)
