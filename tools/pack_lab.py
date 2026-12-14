#!/usr/bin/env python3
"""Build and validate the Windows lab package."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple


EXPECTED_HEX_SHA256 = (
    "a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f"
)
RELEASE_HEX = Path("evidence/release/heart_flow.hex")
BASELINE_HEX_HASHES = Path("evidence/runs/20261214T144047Z/hex-sha256.txt")
BASELINE_SOURCE_HASHES = Path("evidence/runs/20261214T144047Z/source-sha256.txt")

PACKAGE_DIRS = (
    "hardware",
    "docs",
    "report",
    "firmware",
    "tools",
    "tests",
    "evidence",
    "proteus",
    "captures",
)
EVIDENCE_SECTIONS = ("controls", "lcd", "patterns", "timing", "release")
FIRMWARE_DIRS = ("firmware/src", "firmware/include")
ROOT_FILES = {"README.md", "START.html", "heart_flow.hex", "SHA256SUMS.txt", "留证目录说明.txt"}
OPTIONAL_EMPTY_PACKAGE_DIRS = {"captures", "proteus"}
SCREENSHOT_EXTENSIONS = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".webp"}
DIAGRAM_EXTENSIONS = SCREENSHOT_EXTENSIONS | {
    ".drawio",
    ".pdf",
    ".svg",
    ".vsdx",
}
WORD_EXTENSIONS = {".doc", ".docx"}
ACCEPTANCE_MARKERS = ("accept", "验收", "validation", "checklist", "template")
EXCLUDED_DIRS = {
    "__pycache__",
    ".cache",
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".serena",
    ".venv",
    "build",
    "dist",
    "node_modules",
    "venv",
}
PRIVATE_MARKERS = ("加密", "encrypted", "private", "privacy", "secret", "隐私")
GENERATED_ROOT_FILES = {"HeartFlow51.zip"}
LAB_GENERATED_ROOT_FILES = {"HeartFlow51.zip", "SHA256SUMS.txt", "heart_flow.hex"}


class PackagingError(RuntimeError):
    """Raised when the package cannot meet its layout or integrity contract."""


@dataclass(frozen=True)
class PackageFile:
    archive_path: str
    source_path: Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_private_name(name: str) -> bool:
    lowered = name.casefold()
    return any(marker in lowered for marker in PRIVATE_MARKERS)


def _is_excluded_name(name: str) -> bool:
    lowered = name.casefold()
    return (
        name.startswith(".")
        or name.startswith("._")
        or name.startswith("~$")
        or lowered in {"desktop.ini", "thumbs.db"}
        or _is_private_name(name)
    )


def _is_excluded_dir(name: str) -> bool:
    return name.casefold() in EXCLUDED_DIRS or _is_excluded_name(name)


def _iter_regular_files(base: Path) -> Iterable[Path]:
    if not base.is_dir() or base.is_symlink():
        return
    for current, directories, filenames in os.walk(base, followlinks=False):
        directories[:] = sorted(
            name
            for name in directories
            if not _is_excluded_dir(name) and not (Path(current) / name).is_symlink()
        )
        for name in sorted(filenames):
            path = Path(current) / name
            if _is_excluded_name(name) or path.is_symlink() or not path.is_file():
                continue
            yield path


def _safe_archive_path(name: str, allow_directory: bool = False) -> str:
    if not name or name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name):
        raise PackagingError("unsafe archive path: %r" % name)
    if "\\" in name:
        raise PackagingError("archive paths must use '/': %r" % name)
    raw_name = name[:-1] if allow_directory and name.endswith("/") else name
    parts = raw_name.split("/")
    if not raw_name or any(part in {"", ".", ".."} for part in parts):
        raise PackagingError("unsafe archive path: %r" % name)
    if any(_is_excluded_name(part) or _is_excluded_dir(part) for part in parts):
        raise PackagingError("forbidden archive path: %r" % name)
    return PurePosixPath(raw_name).as_posix()


def _archive_path_allowed(name: str) -> bool:
    if name in GENERATED_ROOT_FILES or name.startswith("dist/"):
        return False
    parts = name.split("/")
    if parts[0] == "firmware":
        return name in {"firmware", "firmware/src", "firmware/include"} or (
            name == "firmware/Makefile"
        ) or (
            len(parts) > 2 and parts[1] in {"src", "include"}
        )
    return True


def _add_entry(entries: Dict[str, PackageFile], archive_path: str, source_path: Path) -> None:
    archive_path = _safe_archive_path(archive_path)
    if not _archive_path_allowed(archive_path):
        return
    if source_path.is_symlink() or not source_path.is_file():
        raise PackagingError("source is not a regular file: %s" % source_path)

    existing = entries.get(archive_path)
    if existing is None:
        entries[archive_path] = PackageFile(archive_path, source_path)
        return
    if sha256_file(existing.source_path) == sha256_file(source_path):
        return
    raise PackagingError(
        "conflicting sources for %s: %s and %s"
        % (archive_path, existing.source_path, source_path)
    )


def _add_tree(entries: Dict[str, PackageFile], source_dir: Path, archive_dir: str = "") -> None:
    for source_path in _iter_regular_files(source_dir):
        relative = source_path.relative_to(source_dir).as_posix()
        archive_path = "/".join(part for part in (archive_dir, relative) if part)
        if not archive_dir and relative in LAB_GENERATED_ROOT_FILES:
            continue
        if _archive_path_allowed(archive_path):
            _add_entry(entries, archive_path, source_path)


def _normalise_checksum_path(name: str) -> str:
    name = name.strip()
    if name.startswith("*"):
        name = name[1:]
    if not name or name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name):
        raise PackagingError("unsafe checksum path: %r" % name)
    name = name.replace("\\", "/")
    parts = name.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise PackagingError("unsafe checksum path: %r" % name)
    return PurePosixPath(name).as_posix()


def _read_checksum_file(path: Path) -> Dict[str, str]:
    checksums: Dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise PackagingError("cannot read checksum file %s: %s" % (path, exc)) from exc

    for line_number, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = stripped.split(None, 1)
        if len(fields) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", fields[0]):
            raise PackagingError("invalid checksum line %s:%d" % (path, line_number))
        relative = _normalise_checksum_path(fields[1])
        if relative in checksums:
            raise PackagingError("duplicate checksum path %s:%d" % (path, line_number))
        checksums[relative] = fields[0].lower()
    return checksums


def _baseline_errors(root: Path) -> List[str]:
    errors: List[str] = []
    release_hex = root / RELEASE_HEX
    if not release_hex.is_file():
        errors.append("missing verified firmware: %s" % RELEASE_HEX.as_posix())
    elif sha256_file(release_hex) != EXPECTED_HEX_SHA256:
        errors.append("firmware SHA-256 mismatch: %s" % RELEASE_HEX.as_posix())

    baseline_hex = root / BASELINE_HEX_HASHES
    try:
        hex_hashes = _read_checksum_file(baseline_hex)
    except PackagingError as exc:
        errors.append(str(exc))
    else:
        recorded = hex_hashes.get("firmware/build/heart_flow.ihx")
        if recorded != EXPECTED_HEX_SHA256:
            errors.append(
                "firmware baseline does not record the expected SHA-256: %s"
                % BASELINE_HEX_HASHES.as_posix()
            )

    baseline_sources = root / BASELINE_SOURCE_HASHES
    try:
        source_hashes = _read_checksum_file(baseline_sources)
    except PackagingError as exc:
        errors.append(str(exc))
    else:
        for relative, expected in sorted(source_hashes.items()):
            source = root / Path(*relative.split("/"))
            if not source.is_file():
                errors.append("missing baseline source: %s" % relative)
            elif sha256_file(source) != expected:
                errors.append("baseline source changed: %s" % relative)
    return errors


def _references_lab(root: Path) -> bool:
    candidates: List[Path] = []
    for relative in (Path("README.md"), Path("START.html")):
        path = root / relative
        if path.is_file():
            candidates.append(path)
    candidates.extend(_iter_regular_files(root / "docs"))
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if re.search(r"(?:^|[\s'(\"])(?:\.\./)?lab[\\/]", text, re.IGNORECASE):
            return True
    return False


def collect_manifest(root: Path, keep_lab: bool = False) -> Dict[str, PackageFile]:
    entries: Dict[str, PackageFile] = {}

    for filename in ("README.md", "START.html"):
        source = root / filename
        if source.is_file():
            _add_entry(entries, filename, source)
    for source in sorted(root.iterdir() if root.is_dir() else []):
        if source.is_file() and source.suffix.casefold() == ".csv" and not _is_excluded_name(source.name):
            _add_entry(entries, source.name, source)

    release_hex = root / RELEASE_HEX
    if release_hex.is_file():
        _add_entry(entries, "heart_flow.hex", release_hex)

    for directory in PACKAGE_DIRS:
        source_dir = root / directory
        if source_dir.is_dir():
            _add_tree(entries, source_dir, directory)

    lab_dir = root / "lab"
    if lab_dir.is_dir():
        _add_tree(entries, lab_dir)
        if keep_lab:
            _add_tree(entries, lab_dir, "lab")

    return entries


def _directory_names(file_names: Iterable[str], extra: Iterable[str] = ()) -> Set[str]:
    directories = set(extra)
    for name in file_names:
        parts = name.split("/")[:-1]
        for index in range(1, len(parts) + 1):
            directories.add("/".join(parts[:index]))
    return directories


def _acceptance_csv(name: str) -> bool:
    lowered = name.casefold()
    return lowered.endswith(".csv") and any(marker in lowered for marker in ACCEPTANCE_MARKERS)


def _layout_errors(
    file_names: Set[str],
    directory_names: Set[str],
    source_root: Optional[Path] = None,
) -> List[str]:
    errors: List[str] = []
    allowed_roots = set(PACKAGE_DIRS) | {"lab"}

    for name in sorted(file_names | directory_names):
        top_level = name.split("/", 1)[0]
        if top_level in allowed_roots or name in ROOT_FILES or (
            "/" not in name and name.casefold().endswith(".csv")
        ):
            continue
        errors.append("unexpected archive path: %s" % name)

    def has_file(name: str) -> bool:
        return name in file_names

    def has_directory(name: str) -> bool:
        return name in directory_names or any(
            candidate.startswith(name + "/") for candidate in file_names
        )

    for filename in ("START.html", "README.md", "heart_flow.hex"):
        if not has_file(filename):
            errors.append("missing top-level file: %s" % filename)
    if not has_file("SHA256SUMS.txt"):
        errors.append("missing top-level file: SHA256SUMS.txt")

    for directory in PACKAGE_DIRS:
        if not has_directory(directory):
            errors.append("missing top-level directory: %s/" % directory)
    for directory in FIRMWARE_DIRS:
        if not has_directory(directory):
            errors.append("missing firmware directory: %s/" % directory)

    if not has_file("firmware/Makefile"):
        errors.append("missing firmware/Makefile")
    for name in sorted(file_names):
        if name == "firmware/Makefile":
            continue
        if name.startswith("firmware/") and not (
            name.startswith("firmware/src/") or name.startswith("firmware/include/")
        ):
            errors.append("unexpected firmware path: %s" % name)

    if not has_file("hardware/README.md"):
        errors.append("missing hardware/README.md")
    if not any(
        name.startswith("hardware/")
        and Path(name).suffix.casefold() in DIAGRAM_EXTENSIONS
        for name in file_names
    ):
        errors.append("missing hardware diagram under hardware/")
    if not any(
        name.startswith("report/") and Path(name).suffix.casefold() in WORD_EXTENSIONS
        for name in file_names
    ):
        errors.append("missing Word report under report/")
    if not any(_acceptance_csv(name) for name in file_names):
        errors.append("missing CSV acceptance template")

    for section in EVIDENCE_SECTIONS:
        if "evidence/%s/README.md" % section not in file_names:
            errors.append("missing evidence/%s/README.md" % section)
    if "evidence/patterns/index.html" not in file_names:
        errors.append("missing evidence/patterns/index.html")
    if not any(
        name.startswith("evidence/")
        and Path(name).suffix.casefold() in SCREENSHOT_EXTENSIONS
        for name in file_names
    ):
        errors.append("missing process screenshot under evidence/")

    if source_root is not None:
        for directory in PACKAGE_DIRS + FIRMWARE_DIRS:
            root_dir = source_root / Path(*directory.split("/"))
            lab_dir = source_root / "lab" / Path(*directory.split("/"))
            if (
                directory in OPTIONAL_EMPTY_PACKAGE_DIRS
                and not root_dir.is_dir()
                and not lab_dir.is_dir()
            ):
                continue
            if not root_dir.is_dir() and not lab_dir.is_dir():
                errors.append("missing source directory: %s/" % directory)

    return errors


def _manifest_errors(root: Path, entries: Dict[str, PackageFile]) -> List[str]:
    file_names = set(entries) | {"SHA256SUMS.txt"}
    directory_names = _directory_names(file_names, PACKAGE_DIRS)
    for directory in PACKAGE_DIRS + FIRMWARE_DIRS:
        root_dir = root / Path(*directory.split("/"))
        lab_dir = root / "lab" / Path(*directory.split("/"))
        if root_dir.is_dir() or lab_dir.is_dir():
            directory_names.add(directory)
    errors = _layout_errors(file_names, directory_names, root)
    return errors


def _format_errors(errors: Sequence[str]) -> str:
    unique: List[str] = []
    for error in errors:
        if error not in unique:
            unique.append(error)
    return "package validation failed:\n" + "\n".join("- " + error for error in unique)


def _stage_files(entries: Dict[str, PackageFile], stage: Path) -> Set[str]:
    file_names: Set[str] = set()
    for archive_path in sorted(entries):
        entry = entries[archive_path]
        target = stage.joinpath(*archive_path.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(entry.source_path, target)
        file_names.add(archive_path)

    checksum_path = stage / "SHA256SUMS.txt"
    with checksum_path.open("w", encoding="utf-8", newline="\n") as handle:
        for archive_path in sorted(file_names):
            digest = sha256_file(stage.joinpath(*archive_path.split("/")))
            handle.write("%s  %s\n" % (digest, archive_path))
    file_names.add("SHA256SUMS.txt")
    return file_names


def _write_zip(stage: Path, output: Path, file_names: Set[str], directory_names: Set[str]) -> None:
    with output.open("w+b") as stream:
        with zipfile.ZipFile(
            stream,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
        ) as archive:
            for directory in sorted(directory_names):
                archive.writestr(directory + "/", b"")
            for archive_path in sorted(file_names):
                archive.write(
                    stage.joinpath(*archive_path.split("/")),
                    arcname=archive_path,
                )
        stream.flush()
        os.fsync(stream.fileno())


def _safe_extract_target(root: Path, archive_path: str) -> Path:
    target = (root / Path(*archive_path.split("/"))).resolve()
    root_resolved = root.resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise PackagingError("archive path escapes extraction directory: %s" % archive_path) from exc
    return target


def _extract_archive(archive: zipfile.ZipFile, destination: Path) -> Tuple[Set[str], Set[str]]:
    file_names: Set[str] = set()
    directory_names: Set[str] = set()
    for info in archive.infolist():
        is_directory = info.is_dir() or info.filename.endswith("/")
        name = _safe_archive_path(info.filename, allow_directory=is_directory)
        if name in file_names or name in directory_names:
            raise PackagingError("duplicate archive path: %s" % name)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise PackagingError("symbolic links are not allowed in archives: %s" % name)
        if not _archive_path_allowed(name):
            raise PackagingError("forbidden archive path: %s" % name)

        target = _safe_extract_target(destination, name)
        if is_directory:
            directory_names.add(name)
            target.mkdir(parents=True, exist_ok=True)
            continue

        file_names.add(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info, "r") as source, target.open("wb") as output:
            shutil.copyfileobj(source, output)

    return file_names, directory_names


def validate_archive(archive_path: Path, extract_to: Optional[Path] = None) -> None:
    """Extract an archive safely and verify every listed file checksum and layout."""
    archive_path = Path(archive_path)
    if not archive_path.is_file():
        raise PackagingError("archive does not exist: %s" % archive_path)

    with zipfile.ZipFile(archive_path, "r") as archive:
        if extract_to is None:
            with tempfile.TemporaryDirectory(prefix="heartflow51-unpack-") as temporary:
                _validate_extracted(archive, Path(temporary))
        else:
            destination = Path(extract_to)
            if destination.exists() and any(destination.iterdir()):
                raise PackagingError("extraction directory is not empty: %s" % destination)
            destination.mkdir(parents=True, exist_ok=True)
            _validate_extracted(archive, destination)


def _validate_extracted(archive: zipfile.ZipFile, destination: Path) -> None:
    file_names, directory_names = _extract_archive(archive, destination)
    errors = _layout_errors(file_names, _directory_names(file_names, directory_names))

    checksum_path = destination / "SHA256SUMS.txt"
    if "SHA256SUMS.txt" not in file_names:
        return_errors = errors + ["missing top-level file: SHA256SUMS.txt"]
        raise PackagingError(_format_errors(return_errors))
    try:
        checksums = _read_checksum_file(checksum_path)
    except PackagingError as exc:
        raise PackagingError(str(exc)) from exc

    expected_files = set(checksums)
    actual_files = file_names - {"SHA256SUMS.txt"}
    if expected_files != actual_files:
        missing = sorted(actual_files - expected_files)
        extra = sorted(expected_files - actual_files)
        if missing:
            errors.append("missing checksums: %s" % ", ".join(missing))
        if extra:
            errors.append("checksums reference missing files: %s" % ", ".join(extra))
    for relative, expected in sorted(checksums.items()):
        path = destination.joinpath(*relative.split("/"))
        if path.is_file() and sha256_file(path) != expected:
            errors.append("archive checksum mismatch: %s" % relative)

    if errors:
        raise PackagingError(_format_errors(errors))


def build_package(
    root: Path,
    output: Optional[Path] = None,
    keep_lab: bool = False,
) -> Path:
    """Build, validate, and atomically replace the requested package."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise PackagingError("project root does not exist: %s" % root)

    entries = collect_manifest(root, keep_lab=keep_lab or _references_lab(root))
    errors = _baseline_errors(root) + _manifest_errors(root, entries)
    if errors:
        raise PackagingError(_format_errors(errors))

    output = (root / "dist" / "HeartFlow51.zip") if output is None else Path(output)
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    temporary_output: Optional[Path] = None
    try:
        file_descriptor, temporary_name = tempfile.mkstemp(
            prefix=".%s-" % output.stem,
            suffix=".tmp",
            dir=str(output.parent),
        )
        os.close(file_descriptor)
        temporary_output = Path(temporary_name)
        with tempfile.TemporaryDirectory(prefix="heartflow51-stage-") as temporary_stage:
            stage = Path(temporary_stage)
            file_names = _stage_files(entries, stage)
            directory_names = _directory_names(file_names, PACKAGE_DIRS)
            _write_zip(stage, temporary_output, file_names, directory_names)
        validate_archive(temporary_output)
        os.replace(temporary_output, output)
        temporary_output = None
    finally:
        if temporary_output is not None:
            try:
                temporary_output.unlink()
            except FileNotFoundError:
                pass
    return output


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="project root, defaulting to the repository containing this script",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="package path, defaulting to dist/HeartFlow51.zip under --root",
    )
    parser.add_argument(
        "--keep-lab",
        action="store_true",
        help="retain lab/ in addition to flattening its contents into the package root",
    )
    parser.add_argument(
        "--validate",
        type=Path,
        metavar="ARCHIVE",
        help="safely unpack and validate an existing archive instead of building one",
    )
    parser.add_argument(
        "--extract-to",
        type=Path,
        metavar="DIRECTORY",
        help="optional empty directory for --validate extraction",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    try:
        if args.validate is not None:
            validate_archive(args.validate, args.extract_to)
            print("validated %s" % args.validate)
        else:
            output = build_package(args.root, args.output, args.keep_lab)
            print("created %s" % output)
    except (OSError, PackagingError, zipfile.BadZipFile) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
