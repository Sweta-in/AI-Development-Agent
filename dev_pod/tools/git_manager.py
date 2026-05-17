"""Git management for generated projects.

Initializes repos, commits each phase, and provides log/diff access.
Uses GitPython for all git operations.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class GitManager:
    """Manages git operations for a generated project directory."""

    def __init__(self, project_dir: str) -> None:
        """Initialize or open a git repo at the given directory.

        Args:
            project_dir: Absolute path to the project directory.
        """
        self.project_dir = project_dir

        try:
            import git

            if os.path.isdir(os.path.join(project_dir, ".git")):
                self.repo = git.Repo(project_dir)
                logger.info("Opened existing git repo: %s", project_dir)
            else:
                os.makedirs(project_dir, exist_ok=True)
                self.repo = git.Repo.init(project_dir)
                # Create initial .gitignore
                gitignore_path = os.path.join(project_dir, ".gitignore")
                if not os.path.exists(gitignore_path):
                    with open(gitignore_path, "w", encoding="utf-8") as f:
                        f.write(
                            "__pycache__/\n"
                            "*.pyc\n"
                            ".env\n"
                            ".venv/\n"
                            "venv/\n"
                            "*.egg-info/\n"
                            "dist/\n"
                            "build/\n"
                            ".pytest_cache/\n"
                            ".coverage\n"
                            "htmlcov/\n"
                            ".report.json\n"
                        )
                # Initial commit
                self.repo.index.add([".gitignore"])
                self.repo.index.commit("chore: initial commit with .gitignore")
                logger.info("Initialized new git repo: %s", project_dir)

            self._available = True
        except ImportError:
            logger.warning("GitPython not installed — git operations disabled")
            self.repo = None
            self._available = False
        except Exception as exc:
            logger.warning("Git init failed: %s — git operations disabled", exc)
            self.repo = None
            self._available = False

    def commit_phase(self, phase: str, message: str) -> Optional[str]:
        """Stage all changes and commit with a conventional commit message.

        Args:
            phase: The pipeline phase (e.g. "ba", "sa", "dev").
            message: Descriptive commit message.

        Returns:
            Commit hash string, or None if git is unavailable.
        """
        if not self._available or self.repo is None:
            logger.info("Git unavailable — skipping commit for phase '%s'", phase)
            return None

        try:
            # Stage all changes
            self.repo.git.add(A=True)

            # Check if there are changes to commit
            if not self.repo.is_dirty(untracked_files=True):
                logger.info("No changes to commit for phase '%s'", phase)
                return None

            # Build conventional commit message
            commit_msg = f"feat({phase}): {message}"

            commit = self.repo.index.commit(commit_msg)
            commit_hash = commit.hexsha[:8]

            logger.info(
                "Git commit: %s — %s (%d files)",
                commit_hash, commit_msg, len(commit.stats.files),
            )
            return commit_hash

        except Exception as exc:
            logger.warning("Git commit failed for phase '%s': %s", phase, exc)
            return None

    def get_log(self, max_entries: int = 50) -> list[dict]:
        """Get the git log as a list of commit dicts.

        Args:
            max_entries: Maximum number of log entries.

        Returns:
            List of dicts with hash, message, timestamp keys.
        """
        if not self._available or self.repo is None:
            return []

        try:
            commits: list[dict] = []
            for commit in self.repo.iter_commits(max_count=max_entries):
                commits.append({
                    "hash": commit.hexsha[:8],
                    "message": commit.message.strip(),
                    "timestamp": datetime.fromtimestamp(
                        commit.committed_date, tz=timezone.utc
                    ).isoformat(),
                })
            return commits
        except Exception as exc:
            logger.warning("Failed to get git log: %s", exc)
            return []

    def get_diff(self, from_ref: str = "HEAD~1", to_ref: str = "HEAD") -> str:
        """Get the diff between two references.

        Args:
            from_ref: Starting reference (tag, hash, or HEAD~N).
            to_ref: Ending reference.

        Returns:
            Diff string, or empty string if unavailable.
        """
        if not self._available or self.repo is None:
            return ""

        try:
            return self.repo.git.diff(from_ref, to_ref)
        except Exception as exc:
            logger.warning("Git diff failed: %s", exc)
            return ""

    def tag_phase(self, phase: str) -> Optional[str]:
        """Create a lightweight tag for a phase.

        Args:
            phase: Phase name to tag.

        Returns:
            Tag name, or None if failed.
        """
        if not self._available or self.repo is None:
            return None

        try:
            tag_name = f"phase-{phase}"
            self.repo.create_tag(tag_name, force=True)
            logger.info("Created git tag: %s", tag_name)
            return tag_name
        except Exception as exc:
            logger.warning("Git tagging failed: %s", exc)
            return None
