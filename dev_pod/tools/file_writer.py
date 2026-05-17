"""File writer utility for generated project files.

Creates directory structures and writes files to the output project directory.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from config import Config

logger = logging.getLogger(__name__)


class FileWriter:
    """Writes generated files to the output project directory."""

    def __init__(self, project_name: str, project_id: str, config: Optional[Config] = None) -> None:
        """Initialize the file writer and create the project directory.

        Args:
            project_name: Human-readable project name.
            project_id: Unique project identifier.
            config: Optional Config instance.
        """
        if config is None:
            config = Config()

        # Sanitize project name for filesystem
        safe_name = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in project_name
        ).strip("_")

        self.project_dir = os.path.abspath(
            os.path.join(config.OUTPUT_DIR, f"{safe_name}_{project_id}")
        )

        os.makedirs(self.project_dir, exist_ok=True)
        logger.info("FileWriter initialized: %s", self.project_dir)

    def write_file(self, relative_path: str, content: str) -> str:
        """Write content to a file within the project directory.

        Creates any necessary parent directories.

        Args:
            relative_path: Path relative to the project root (forward slashes).
            content: File content to write.

        Returns:
            Absolute path to the written file.
        """
        # Normalize path separators
        relative_path = relative_path.replace("\\", "/")

        # Security: prevent path traversal
        if ".." in relative_path:
            raise ValueError(f"Path traversal not allowed: {relative_path}")

        abs_path = os.path.join(self.project_dir, relative_path)

        # Create parent directories
        parent_dir = os.path.dirname(abs_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        # Write the file
        with open(abs_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

        logger.info("Wrote file: %s (%d chars)", relative_path, len(content))
        return abs_path

    def write_files(self, files: dict[str, str]) -> list[str]:
        """Write multiple files at once.

        Args:
            files: Mapping of relative path -> content.

        Returns:
            List of absolute paths written.
        """
        paths: list[str] = []
        for path, content in files.items():
            abs_path = self.write_file(path, content)
            paths.append(abs_path)
        return paths

    def read_file(self, relative_path: str) -> Optional[str]:
        """Read a file from the project directory.

        Args:
            relative_path: Path relative to the project root.

        Returns:
            File content string, or None if file doesn't exist.
        """
        abs_path = os.path.join(self.project_dir, relative_path)
        if not os.path.isfile(abs_path):
            return None
        with open(abs_path, "r", encoding="utf-8") as f:
            return f.read()

    def list_files(self) -> list[str]:
        """List all files in the project directory recursively.

        Returns:
            List of relative file paths.
        """
        files: list[str] = []
        for root, _dirs, filenames in os.walk(self.project_dir):
            for fname in filenames:
                abs_path = os.path.join(root, fname)
                rel_path = os.path.relpath(abs_path, self.project_dir)
                files.append(rel_path.replace("\\", "/"))
        return sorted(files)

    def get_project_dir(self) -> str:
        """Return the absolute path to the project directory."""
        return self.project_dir
