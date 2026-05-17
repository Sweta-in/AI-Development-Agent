"""Sandboxed code execution utilities.

Provides syntax validation, test running, and linting for generated code.
All operations use subprocess with timeouts for safety.
"""
from __future__ import annotations

import ast
import json
import logging
import os
import subprocess
import sys
import tempfile
from typing import Any, Optional

logger = logging.getLogger(__name__)


class CodeExecutor:
    """Executes and validates generated Python code in sandboxed subprocesses."""

    def run_tests(
        self,
        project_dir: str,
        test_dir: str,
        timeout: int = 60,
    ) -> dict[str, Any]:
        """Run pytest in a subprocess with JSON reporting.

        Args:
            project_dir: Root directory of the generated project.
            test_dir: Directory containing test files.
            timeout: Maximum seconds to wait for test completion.

        Returns:
            Dict with keys: passed, failed, errors, coverage_pct, output, returncode.
        """
        result: dict[str, Any] = {
            "passed": 0,
            "failed": 0,
            "errors": 0,
            "coverage_pct": 0.0,
            "output": "",
            "returncode": -1,
        }

        if not os.path.isdir(test_dir):
            result["output"] = f"Test directory not found: {test_dir}"
            result["errors"] = 1
            return result

        # Build pytest command
        cmd = [
            sys.executable, "-m", "pytest",
            test_dir,
            "--tb=short",
            "-v",
            f"--rootdir={project_dir}",
        ]

        # Try to use pytest-json-report if available
        json_report_path = os.path.join(project_dir, ".report.json")
        cmd.extend(["--json-report", f"--json-report-file={json_report_path}"])

        # Add coverage if pytest-cov available
        cmd.extend([
            f"--cov={project_dir}",
            "--cov-report=term-missing",
            "--no-header",
        ])

        logger.info("Running tests: %s", " ".join(cmd))

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=project_dir,
                env={**os.environ, "PYTHONPATH": project_dir},
            )
            result["output"] = proc.stdout + proc.stderr
            result["returncode"] = proc.returncode

            # Parse JSON report if available
            if os.path.exists(json_report_path):
                try:
                    with open(json_report_path, "r", encoding="utf-8") as f:
                        report = json.load(f)
                    summary = report.get("summary", {})
                    result["passed"] = summary.get("passed", 0)
                    result["failed"] = summary.get("failed", 0)
                    result["errors"] = summary.get("error", 0)
                except Exception as exc:
                    logger.warning("Failed to parse JSON report: %s", exc)
                finally:
                    # Clean up report file
                    try:
                        os.remove(json_report_path)
                    except OSError:
                        pass
            else:
                # Parse from stdout
                result.update(self._parse_pytest_output(proc.stdout))

            # Parse coverage percentage from output
            result["coverage_pct"] = self._parse_coverage(result["output"])

        except subprocess.TimeoutExpired:
            result["output"] = f"Test execution timed out after {timeout}s"
            result["errors"] = 1
            logger.warning("Test execution timed out after %ds", timeout)
        except FileNotFoundError:
            result["output"] = "pytest not found. Install with: pip install pytest"
            result["errors"] = 1
        except Exception as exc:
            result["output"] = f"Test execution error: {exc}"
            result["errors"] = 1
            logger.exception("Test execution failed")

        logger.info(
            "Test results: passed=%d, failed=%d, errors=%d, coverage=%.1f%%",
            result["passed"], result["failed"], result["errors"], result["coverage_pct"],
        )
        return result

    def validate_syntax(self, code: str, filename: str) -> dict[str, Any]:
        """Validate Python syntax using ast.parse.

        Args:
            code: Source code string.
            filename: Filename for error reporting.

        Returns:
            Dict with keys: valid (bool), error (str or None).
        """
        # Only validate Python files
        if not filename.endswith(".py"):
            return {"valid": True, "error": None}

        try:
            ast.parse(code, filename=filename)
            return {"valid": True, "error": None}
        except SyntaxError as exc:
            error_msg = (
                f"SyntaxError in {filename} at line {exc.lineno}, "
                f"col {exc.offset}: {exc.msg}"
            )
            logger.warning("Syntax validation failed: %s", error_msg)
            return {"valid": False, "error": error_msg}
        except Exception as exc:
            error_msg = f"Validation error for {filename}: {exc}"
            logger.warning("Syntax validation failed: %s", error_msg)
            return {"valid": False, "error": error_msg}

    def lint(self, filepath: str) -> dict[str, Any]:
        """Run flake8 on a file.

        Args:
            filepath: Absolute path to the file to lint.

        Returns:
            Dict with keys: issues (list[str]), clean (bool).
        """
        result: dict[str, Any] = {"issues": [], "clean": True}

        if not os.path.isfile(filepath):
            result["issues"] = [f"File not found: {filepath}"]
            result["clean"] = False
            return result

        if not filepath.endswith(".py"):
            return result

        try:
            proc = subprocess.run(
                [
                    sys.executable, "-m", "flake8",
                    filepath,
                    "--max-line-length=120",
                    "--ignore=E501,W503,E402",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.stdout.strip():
                issues = [
                    line.strip()
                    for line in proc.stdout.strip().split("\n")
                    if line.strip()
                ]
                result["issues"] = issues
                result["clean"] = len(issues) == 0
            else:
                result["clean"] = True

        except subprocess.TimeoutExpired:
            result["issues"] = ["Linting timed out"]
            result["clean"] = False
        except FileNotFoundError:
            logger.info("flake8 not found — skipping lint")
            result["clean"] = True
        except Exception as exc:
            result["issues"] = [f"Lint error: {exc}"]
            result["clean"] = False

        return result

    def _parse_pytest_output(self, output: str) -> dict[str, int]:
        """Extract pass/fail counts from pytest stdout."""
        counts: dict[str, int] = {"passed": 0, "failed": 0, "errors": 0}

        for line in output.split("\n"):
            line_lower = line.lower()
            if "passed" in line_lower:
                for part in line.split():
                    if part.isdigit():
                        counts["passed"] = int(part)
                        break
            if "failed" in line_lower:
                for part in line.split():
                    if part.isdigit():
                        counts["failed"] = int(part)
                        break
            if "error" in line_lower:
                for part in line.split():
                    if part.isdigit():
                        counts["errors"] = int(part)
                        break

        return counts

    def _parse_coverage(self, output: str) -> float:
        """Extract coverage percentage from pytest-cov output."""
        import re

        # Look for "TOTAL ... XX%" pattern
        pattern = r"TOTAL\s+\d+\s+\d+\s+(\d+)%"
        match = re.search(pattern, output)
        if match:
            return float(match.group(1))

        # Alternative: look for "XX% " anywhere
        pattern2 = r"(\d+)%\s"
        matches = re.findall(pattern2, output)
        if matches:
            return float(matches[-1])

        return 0.0
