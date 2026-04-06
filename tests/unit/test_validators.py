"""Unit tests for input validation."""

from __future__ import annotations

import zipfile
from typing import TYPE_CHECKING

import pytest

from fb_messenger.validators import (
    FileSizeError,
    PathValidationError,
    safe_resolve,
    validate_file_exists,
    validate_file_size,
    validate_json_path,
    validate_output_path,
    validate_zip_file,
)

if TYPE_CHECKING:
    from pathlib import Path


class TestSafeResolve:
    def test_valid_path(self, tmp_path: Path) -> None:
        child = tmp_path / "subdir" / "file.txt"
        child.parent.mkdir(parents=True)
        child.touch()
        result = safe_resolve(child, tmp_path)
        assert result == child.resolve()

    def test_path_traversal_blocked(self, tmp_path: Path) -> None:
        malicious = tmp_path / ".." / ".." / "etc" / "passwd"
        with pytest.raises(PathValidationError, match="resolves outside"):
            safe_resolve(malicious, tmp_path)

    def test_relative_path_within_base(self, tmp_path: Path) -> None:
        child = tmp_path / "data" / "file.json"
        child.parent.mkdir(parents=True)
        child.touch()
        result = safe_resolve(child, tmp_path)
        assert result.is_absolute()


class TestValidateFileExists:
    def test_existing_file(self, tmp_path: Path) -> None:
        f = tmp_path / "test.txt"
        f.write_text("content")
        result = validate_file_exists(f)
        assert result == f

    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            validate_file_exists(tmp_path / "missing.txt")

    def test_directory_not_file(self, tmp_path: Path) -> None:
        d = tmp_path / "dir"
        d.mkdir()
        with pytest.raises(PathValidationError, match="not a regular file"):
            validate_file_exists(d)


class TestValidateFileSize:
    def test_within_limit(self, tmp_path: Path) -> None:
        f = tmp_path / "small.txt"
        f.write_text("x" * 100)
        result = validate_file_size(f, max_size_mb=1)
        assert result == f

    def test_exceeds_limit(self, tmp_path: Path) -> None:
        f = tmp_path / "large.bin"
        f.write_bytes(b"x" * (2 * 1024 * 1024))  # 2 MB
        with pytest.raises(FileSizeError, match="exceeding"):
            validate_file_size(f, max_size_mb=1)

    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            validate_file_size(tmp_path / "missing.bin")


class TestValidateZipFile:
    def test_valid_zip(self, tmp_path: Path) -> None:
        zp = tmp_path / "test.zip"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("data.txt", "hello")
        result = validate_zip_file(zp)
        assert result == zp

    def test_invalid_zip(self, tmp_path: Path) -> None:
        f = tmp_path / "not_a.zip"
        f.write_text("this is not a zip")
        with pytest.raises(PathValidationError, match="Not a valid ZIP"):
            validate_zip_file(f)

    def test_missing_zip(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            validate_zip_file(tmp_path / "missing.zip")


class TestValidateOutputPath:
    def test_valid_output(self, tmp_path: Path) -> None:
        out = tmp_path / "output" / "data.json"
        result = validate_output_path(out, tmp_path)
        assert result.parent.exists()

    def test_traversal_blocked(self, tmp_path: Path) -> None:
        out = tmp_path / ".." / "outside" / "data.json"
        with pytest.raises(PathValidationError):
            validate_output_path(out, tmp_path)


class TestValidateJsonPath:
    def test_valid_json(self, tmp_path: Path) -> None:
        f = tmp_path / "data.json"
        f.write_text('{"key": "value"}')
        result = validate_json_path(f, base_dir=tmp_path)
        assert result == f.resolve()

    def test_non_json_extension(self, tmp_path: Path) -> None:
        f = tmp_path / "data.txt"
        f.write_text("content")
        # Should still work but log warning
        result = validate_json_path(f, base_dir=tmp_path)
        assert result == f.resolve()

    def test_too_large(self, tmp_path: Path) -> None:
        f = tmp_path / "big.json"
        f.write_bytes(b"x" * (2 * 1024 * 1024))
        with pytest.raises(FileSizeError):
            validate_json_path(f, max_size_mb=1)
