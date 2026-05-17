"""Virtual Dev Pod — Single entry point.

Launches the Streamlit frontend application.

Usage:
    python run.py
"""
from __future__ import annotations

import os
import subprocess
import sys


def main() -> None:
    """Launch the Streamlit application."""
    # Resolve paths
    script_dir = os.path.dirname(os.path.abspath(__file__))
    app_path = os.path.join(script_dir, "frontend", "app.py")

    if not os.path.isfile(app_path):
        print(f"Error: Could not find {app_path}")
        sys.exit(1)

    # Build command
    cmd = [
        sys.executable, "-m", "streamlit", "run",
        app_path,
        "--server.port=8501",
        "--server.headless=true",
        "--theme.base=dark",
        "--theme.primaryColor=#6366f1",
        "--theme.backgroundColor=#0f172a",
        "--theme.secondaryBackgroundColor=#1e293b",
        "--theme.textColor=#e2e8f0",
    ]

    print("🤖 Starting Virtual Dev Pod...")
    print(f"   App: {app_path}")
    print(f"   URL: http://localhost:8501")
    print()

    try:
        subprocess.run(cmd, cwd=script_dir)
    except KeyboardInterrupt:
        print("\n👋 Virtual Dev Pod stopped.")
    except FileNotFoundError:
        print(
            "Error: Streamlit not found. Install it with:\n"
            "  pip install -r requirements.txt"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
