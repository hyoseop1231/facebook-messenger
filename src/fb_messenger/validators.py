"""Input validation for file paths and data integrity.

Provides security-focused validation utilities to prevent path traversal
attacks, enforce file size limits, and validate ZIP file integrity.
All file path inputs from CLI or configuration should be validated
through these functions before use.
"""

from __future__ import annotations

import zipfile
from typing import TYPE_CHECKING

from fb_messenger.logging_config import get_logger

if TYPE_CHECKING:
    from pathlib import Path

logger = get_logger(__name__)

# Default maximum file size: 100 MB
DEFAULT_MAX_FILE_SIZE_MB: int = 100


class PathValidationError(ValueError):
    """Raised when a file path fails validation."""


class FileSizeError(ValueError):
    """Raised when a file exceeds the maximum allowed size."""


def safe_resolve(path: Path, base_dir: Path) -> Path:
    """Resolve a path and verify it is within the allowed base directory.

    Prevents path traversal attacks by resolving symlinks and relative
    components (../) and checking that the result is within base_dir.

    Args:
        path: The input path to validate (may be relative or absolute).
        base_dir: The allowed base directory. The resolved path must
            be equal to or a descendant of this directory.

    Returns:
        The fully resolved, validated path.

    Raises:
        PathValidationError: If the resolved path escapes base_dir.
    """
    resolved = path.resolve()
    base_resolved = base_dir.resolve()

    try:
        resolved.relative_to(base_resolved)
    except ValueError as exc:
        logger.warning(
            "path_traversal_blocked",
            input_path=str(path),
            resolved=str(resolved),
            base_dir=str(base_resolved),
        )
        msg = f"Path '{path}' resolves outside the allowed directory '{base_dir}'"
        raise PathValidationError(msg) from exc

    return resolved


def validate_file_exists(path: Path, *, description: str = "File") -> Path:
    """Validate that a file exists and is a regular file.

    Args:
        path: The file path to check.
        description: Human-readable label for error messages.

    Returns:
        The validated path.

    Raises:
        FileNotFoundError: If the path does not exist.
        PathValidationError: If the path exists but is not a file.
    """
    if not path.exists():
        msg = f"{description} not found: {path}"
        raise FileNotFoundError(msg)

    if not path.is_file():
        msg = f"{description} is not a regular file: {path}"
        raise PathValidationError(msg)

    return path


def validate_file_size(
    path: Path,
    max_size_mb: int = DEFAULT_MAX_FILE_SIZE_MB,
) -> Path:
    """Check that a file does not exceed the maximum allowed size.

    Args:
        path: Path to the file to check.
        max_size_mb: Maximum allowed file size in megabytes.

    Returns:
        The validated path.

    Raises:
        FileSizeError: If the file size exceeds the limit.
        FileNotFoundError: If the file does not exist.
    """
    if not path.exists():
        msg = f"File not found: {path}"
        raise FileNotFoundError(msg)

    size_bytes = path.stat().st_size
    max_bytes = max_size_mb * 1024 * 1024

    if size_bytes > max_bytes:
        size_mb = size_bytes / (1024 * 1024)
        logger.warning(
            "file_size_exceeded",
            path=str(path),
            size_mb=round(size_mb, 1),
            max_mb=max_size_mb,
        )
        msg = f"File '{path.name}' is {size_mb:.1f} MB, exceeding the {max_size_mb} MB limit"
        raise FileSizeError(msg)

    return path


def validate_zip_file(path: Path) -> Path:
    """Validate that a file is a valid ZIP archive.

    Args:
        path: Path to the ZIP file to validate.

    Returns:
        The validated path.

    Raises:
        PathValidationError: If the file is not a valid ZIP archive.
        FileNotFoundError: If the file does not exist.
    """
    validate_file_exists(path, description="ZIP file")

    if not zipfile.is_zipfile(path):
        msg = f"Not a valid ZIP archive: {path}"
        raise PathValidationError(msg)

    return path


def validate_output_path(path: Path, base_dir: Path) -> Path:
    """Validate and prepare an output file path.

    Ensures the output path is within the allowed base directory and
    creates parent directories as needed.

    Args:
        path: The desired output file path.
        base_dir: The allowed output base directory.

    Returns:
        The validated output path with parent directories created.

    Raises:
        PathValidationError: If the path escapes base_dir.
    """
    validated = safe_resolve(path, base_dir)
    validated.parent.mkdir(parents=True, exist_ok=True)
    return validated


def validate_json_path(
    path: Path,
    base_dir: Path | None = None,
    max_size_mb: int = DEFAULT_MAX_FILE_SIZE_MB,
) -> Path:
    """Validate a JSON file path with optional base directory and size checks.

    Combines path traversal prevention, existence check, and file size
    validation in a single call.

    Args:
        path: Path to the JSON file.
        base_dir: Optional allowed base directory for path traversal check.
        max_size_mb: Maximum allowed file size in megabytes.

    Returns:
        The validated path.

    Raises:
        PathValidationError: If any validation fails.
        FileNotFoundError: If the file does not exist.
        FileSizeError: If the file exceeds the size limit.
    """
    if base_dir is not None:
        path = safe_resolve(path, base_dir)

    validate_file_exists(path, description="JSON file")
    validate_file_size(path, max_size_mb=max_size_mb)

    if path.suffix.lower() != ".json":
        logger.warning("unexpected_extension", path=str(path), expected=".json")

    return path
