"""Document upload handler — extract, chunk, and embed uploaded files.

Supports PDF, DOCX, TXT, MD, and image files. Chunks text content
and stores it in the uploaded_docs ChromaDB collection for RAG retrieval.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Optional

from memory.rag import PodMemory

logger = logging.getLogger(__name__)


class UploadHandler:
    """Handles document upload, text extraction, chunking, and embedding."""

    # Supported file extensions
    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg"}

    def __init__(self, memory: PodMemory) -> None:
        """Initialize the upload handler.

        Args:
            memory: PodMemory instance for storing documents.
        """
        self.memory = memory

    def ingest_file(self, uploaded_file: Any) -> dict[str, Any]:
        """Process and store an uploaded file.

        Dispatches by file type:
        - .pdf  → PyPDF2 PdfReader, extract text per page
        - .docx → python-docx Document, extract paragraphs
        - .txt / .md → decode UTF-8
        - .png / .jpg / .jpeg → store filename + note (no OCR required)

        Then: chunk text → embed → store in uploaded_docs collection.

        Args:
            uploaded_file: Streamlit UploadedFile object with .name, .read(), .type.

        Returns:
            Dict with keys: filename, chunks_stored, preview (first 200 chars).
        """
        filename = getattr(uploaded_file, "name", "unknown_file")
        ext = os.path.splitext(filename)[1].lower()

        result: dict[str, Any] = {
            "filename": filename,
            "chunks_stored": 0,
            "preview": "",
        }

        logger.info("Processing uploaded file: %s (ext: %s)", filename, ext)

        try:
            if ext == ".pdf":
                text = self._extract_pdf(uploaded_file)
            elif ext == ".docx":
                text = self._extract_docx(uploaded_file)
            elif ext in (".txt", ".md"):
                text = self._extract_text(uploaded_file)
            elif ext in (".png", ".jpg", ".jpeg"):
                text = self._handle_image(uploaded_file, filename)
            else:
                text = f"[Unsupported file type: {ext}] Filename: {filename}"
                logger.warning("Unsupported file type: %s", ext)

            if text and text.strip():
                # Store in ChromaDB with chunking
                doc_ids = self.memory.store_document(
                    filename=filename,
                    content=text,
                    chunk_size=800,
                    overlap=100,
                )
                result["chunks_stored"] = len(doc_ids)
                result["preview"] = text[:200].strip()

                logger.info(
                    "Ingested '%s': %d chunks, %d total chars",
                    filename,
                    len(doc_ids),
                    len(text),
                )
            else:
                result["preview"] = "[No text content extracted]"
                logger.warning("No text extracted from '%s'", filename)

        except Exception as exc:
            error_msg = f"Failed to ingest '{filename}': {exc}"
            result["preview"] = error_msg
            logger.exception("File ingestion failed: %s", filename)

        return result

    def _extract_pdf(self, uploaded_file: Any) -> str:
        """Extract text from a PDF file using PyPDF2.

        Args:
            uploaded_file: Streamlit UploadedFile object.

        Returns:
            Extracted text from all pages.
        """
        try:
            from PyPDF2 import PdfReader
            import io

            # Read into BytesIO
            file_bytes = uploaded_file.read()
            pdf_stream = io.BytesIO(file_bytes)

            reader = PdfReader(pdf_stream)
            pages_text: list[str] = []

            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    pages_text.append(f"--- Page {i + 1} ---\n{page_text}")

            full_text = "\n\n".join(pages_text)
            logger.info("Extracted %d pages from PDF, %d chars", len(pages_text), len(full_text))
            return full_text

        except ImportError:
            logger.error("PyPDF2 not installed — cannot extract PDF")
            return "[PDF extraction unavailable — install PyPDF2]"
        except Exception as exc:
            logger.exception("PDF extraction failed")
            return f"[PDF extraction error: {exc}]"

    def _extract_docx(self, uploaded_file: Any) -> str:
        """Extract text from a DOCX file using python-docx.

        Args:
            uploaded_file: Streamlit UploadedFile object.

        Returns:
            Extracted text from all paragraphs.
        """
        try:
            from docx import Document
            import io

            file_bytes = uploaded_file.read()
            docx_stream = io.BytesIO(file_bytes)

            doc = Document(docx_stream)
            paragraphs: list[str] = []

            for para in doc.paragraphs:
                if para.text and para.text.strip():
                    paragraphs.append(para.text)

            # Also extract from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(
                        cell.text.strip() for cell in row.cells if cell.text.strip()
                    )
                    if row_text:
                        paragraphs.append(row_text)

            full_text = "\n\n".join(paragraphs)
            logger.info(
                "Extracted %d paragraphs from DOCX, %d chars",
                len(paragraphs),
                len(full_text),
            )
            return full_text

        except ImportError:
            logger.error("python-docx not installed — cannot extract DOCX")
            return "[DOCX extraction unavailable — install python-docx]"
        except Exception as exc:
            logger.exception("DOCX extraction failed")
            return f"[DOCX extraction error: {exc}]"

    def _extract_text(self, uploaded_file: Any) -> str:
        """Extract text from a plain text or markdown file.

        Args:
            uploaded_file: Streamlit UploadedFile object.

        Returns:
            Decoded text content.
        """
        try:
            file_bytes = uploaded_file.read()
            text = file_bytes.decode("utf-8")
            logger.info("Extracted text file: %d chars", len(text))
            return text
        except UnicodeDecodeError:
            try:
                text = file_bytes.decode("latin-1")
                return text
            except Exception as exc:
                return f"[Text decoding error: {exc}]"
        except Exception as exc:
            return f"[Text extraction error: {exc}]"

    def _handle_image(self, uploaded_file: Any, filename: str) -> str:
        """Handle image uploads — store metadata (no OCR).

        Args:
            uploaded_file: Streamlit UploadedFile object.
            filename: Original filename.

        Returns:
            Description text for the image.
        """
        try:
            from PIL import Image
            import io

            file_bytes = uploaded_file.read()
            img = Image.open(io.BytesIO(file_bytes))
            width, height = img.size
            mode = img.mode

            text = (
                f"[Image File: {filename}]\n"
                f"Dimensions: {width}x{height}\n"
                f"Mode: {mode}\n"
                f"Format: {img.format or 'unknown'}\n"
                f"Note: This is an image file uploaded as context. "
                f"The image shows content related to the project requirements."
            )
            logger.info("Processed image: %s (%dx%d)", filename, width, height)
            return text

        except ImportError:
            return f"[Image: {filename} — Pillow not installed for metadata extraction]"
        except Exception as exc:
            return f"[Image: {filename} — processing error: {exc}]"

    def list_documents(self) -> list[dict[str, Any]]:
        """Return all docs in the uploaded_docs collection.

        Returns:
            List of metadata dicts with id, filename, chunk_index, etc.
        """
        try:
            results = self.memory.uploaded_docs.get(
                include=["metadatas", "documents"],
            )

            docs: list[dict[str, Any]] = []
            ids = results.get("ids", [])
            metadatas = results.get("metadatas", [])
            documents = results.get("documents", [])

            # Group by filename
            seen_filenames: dict[str, dict[str, Any]] = {}
            for i in range(len(ids)):
                meta = metadatas[i] if i < len(metadatas) else {}
                filename = meta.get("filename", "unknown")

                if filename not in seen_filenames:
                    seen_filenames[filename] = {
                        "filename": filename,
                        "doc_id": ids[i],
                        "total_chunks": int(meta.get("total_chunks", "1")),
                        "preview": (documents[i][:150] if i < len(documents) and documents[i] else ""),
                    }

            docs = list(seen_filenames.values())
            return docs

        except Exception as exc:
            logger.warning("Failed to list documents: %s", exc)
            return []

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document and all its chunks from the collection.

        Args:
            doc_id: The base document ID (will match all chunks).

        Returns:
            True if deletion succeeded.
        """
        try:
            # Get all IDs that match this document
            results = self.memory.uploaded_docs.get(include=["metadatas"])
            ids_to_delete: list[str] = []

            all_ids = results.get("ids", [])
            all_metas = results.get("metadatas", [])

            # Find the filename from the target doc_id
            target_filename = None
            for i, doc_id_item in enumerate(all_ids):
                if doc_id_item == doc_id:
                    if i < len(all_metas):
                        target_filename = all_metas[i].get("filename")
                    break

            if target_filename:
                # Delete all chunks for this filename
                for i, doc_id_item in enumerate(all_ids):
                    if i < len(all_metas):
                        if all_metas[i].get("filename") == target_filename:
                            ids_to_delete.append(doc_id_item)
            else:
                ids_to_delete = [doc_id]

            if ids_to_delete:
                self.memory.uploaded_docs.delete(ids=ids_to_delete)
                logger.info(
                    "Deleted document '%s': %d chunks removed",
                    target_filename or doc_id,
                    len(ids_to_delete),
                )
                return True

            return False

        except Exception as exc:
            logger.warning("Failed to delete document '%s': %s", doc_id, exc)
            return False
