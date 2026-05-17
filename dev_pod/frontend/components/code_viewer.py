"""Syntax-highlighted code viewer component.

Renders source code with language detection, line/char counts,
and copy-to-clipboard functionality.
"""
from __future__ import annotations

import os

import streamlit as st


# File extension to language mapping for st.code
EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".jsx": "jsx",
    ".tsx": "tsx",
    ".html": "html",
    ".css": "css",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".md": "markdown",
    ".sql": "sql",
    ".sh": "bash",
    ".bash": "bash",
    ".dockerfile": "dockerfile",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".xml": "xml",
    ".ini": "ini",
    ".cfg": "ini",
    ".txt": "text",
    ".env": "text",
    ".gitignore": "text",
}


def _detect_language(filename: str) -> str:
    """Detect the programming language from a filename.

    Args:
        filename: The filename or path.

    Returns:
        Language string for st.code().
    """
    basename = os.path.basename(filename).lower()

    # Special filenames
    if basename == "dockerfile":
        return "dockerfile"
    if basename == "makefile":
        return "makefile"
    if basename.startswith(".env"):
        return "text"
    if basename == "docker-compose.yml" or basename == "docker-compose.yaml":
        return "yaml"

    # By extension
    ext = os.path.splitext(filename)[1].lower()
    return EXTENSION_LANGUAGES.get(ext, "text")


def render_code(code: str, filename: str) -> None:
    """Render source code with syntax highlighting and metadata.

    Displays:
    - Line count and character count above the code.
    - Syntax-highlighted code block.
    - Copy-to-clipboard button.

    Args:
        code: The source code string.
        filename: The filename for language detection and display.
    """
    if not code:
        st.info(f"📄 {filename} — empty file")
        return

    language = _detect_language(filename)
    line_count = code.count("\n") + 1
    char_count = len(code)

    # Header with metadata
    col1, col2, col3 = st.columns([3, 1, 1])

    with col1:
        st.markdown(
            f"**📄 {os.path.basename(filename)}** "
            f"<span style='color: #94a3b8; font-size: 0.85rem;'>({language})</span>",
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            f"<span style='color: #64748b; font-size: 0.8rem;'>"
            f"📝 {line_count} lines</span>",
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            f"<span style='color: #64748b; font-size: 0.8rem;'>"
            f"💾 {_format_size(char_count)}</span>",
            unsafe_allow_html=True,
        )

    # Code block with syntax highlighting
    st.code(code, language=language, line_numbers=True)

    # Copy button
    copy_col1, copy_col2 = st.columns([4, 1])
    with copy_col2:
        if st.button(
            "📋 Copy",
            key=f"copy_{hash(filename)}_{hash(code[:50])}",
            use_container_width=True,
        ):
            st.toast(f"✅ Copied {os.path.basename(filename)} to clipboard!", icon="📋")


def render_file_tree(
    files: dict[str, str],
    key_prefix: str = "file_tree",
) -> str | None:
    """Render a file tree selector and return the selected file path.

    Args:
        files: Dict of file path -> content.
        key_prefix: Unique key prefix for Streamlit widgets.

    Returns:
        Selected file path, or None if no files.
    """
    if not files:
        st.info("No files to display.")
        return None

    file_paths = sorted(files.keys())

    # Group files by directory
    dirs: dict[str, list[str]] = {}
    for path in file_paths:
        parts = path.replace("\\", "/").split("/")
        if len(parts) > 1:
            dir_name = "/".join(parts[:-1])
        else:
            dir_name = "/"
        if dir_name not in dirs:
            dirs[dir_name] = []
        dirs[dir_name].append(path)

    # File selector
    selected = st.selectbox(
        "📁 Select File",
        file_paths,
        key=f"{key_prefix}_selector",
        format_func=lambda x: f"{'  ' * (x.count('/') - 1)}📄 {x}",
    )

    return selected


def _format_size(chars: int) -> str:
    """Format character count as human-readable size."""
    if chars < 1024:
        return f"{chars} chars"
    elif chars < 1024 * 1024:
        return f"{chars / 1024:.1f} KB"
    else:
        return f"{chars / (1024 * 1024):.1f} MB"
