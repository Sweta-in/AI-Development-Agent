"""ChromaDB-backed RAG memory for the Dev Pod pipeline.

Provides semantic storage and retrieval for SDLC artifacts and uploaded
documents, with support for chunking, embedding, and LLM-powered summarisation.
"""
from __future__ import annotations

import hashlib
import logging
import os
import uuid
from typing import Any, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from config import Config

logger = logging.getLogger(__name__)


class PodMemory:
    """ChromaDB wrapper for project-scoped RAG memory.

    Each project gets two collections:
    - sdlc_artifacts: generated outputs from each pipeline phase
    - uploaded_docs: user-uploaded context documents (chunked)
    """

    def __init__(self, project_id: str, config: Optional[Config] = None) -> None:
        """Create or open ChromaDB collections for a project.

        Args:
            project_id: Unique project identifier.
            config: Optional Config instance. Created from env if not provided.
        """
        if config is None:
            config = Config()
        self.project_id = project_id
        self.config = config

        persist_dir = os.path.abspath(config.CHROMA_PERSIST_DIR)
        os.makedirs(persist_dir, exist_ok=True)

        self._client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

        # Collection names are scoped by project ID
        self._artifacts_name = f"sdlc_artifacts_{project_id}"
        self._docs_name = f"uploaded_docs_{project_id}"

        # Determine embedding function
        self._embed_fn = self._resolve_embedding_function()

        self.artifacts = self._client.get_or_create_collection(
            name=self._artifacts_name,
            embedding_function=self._embed_fn,
            metadata={"hnsw:space": "cosine"},
        )
        self.uploaded_docs = self._client.get_or_create_collection(
            name=self._docs_name,
            embedding_function=self._embed_fn,
            metadata={"hnsw:space": "cosine"},
        )

        logger.info(
            "PodMemory initialized for project '%s': artifacts=%d docs, uploaded=%d docs",
            project_id,
            self.artifacts.count(),
            self.uploaded_docs.count(),
        )

    def _resolve_embedding_function(self) -> Any:
        """Resolve the best available embedding function.

        Priority:
        1. OpenAI text-embedding-3-small (if OPENAI_API_KEY set)
        2. ChromaDB's built-in all-MiniLM-L6-v2 sentence transformer (default)
        """
        if self.config.OPENAI_API_KEY:
            try:
                from chromadb.utils.embedding_functions import (
                    OpenAIEmbeddingFunction,
                )

                logger.info("Using OpenAI embeddings: %s", self.config.EMBED_MODEL)
                return OpenAIEmbeddingFunction(
                    api_key=self.config.OPENAI_API_KEY,
                    model_name=self.config.EMBED_MODEL,
                )
            except Exception as exc:
                logger.warning("Failed to init OpenAI embeddings: %s. Falling back.", exc)

        # Fallback: ChromaDB default (all-MiniLM-L6-v2)
        logger.info("Using ChromaDB default embedding function (all-MiniLM-L6-v2)")
        from chromadb.utils.embedding_functions import (
            DefaultEmbeddingFunction,
        )
        return DefaultEmbeddingFunction()

    def store(
        self,
        phase: str,
        artifact_type: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        """Embed and upsert an SDLC artifact.

        Args:
            phase: Pipeline phase (e.g. "ba", "sa", "dev").
            artifact_type: Type of artifact (e.g. "user_story", "architecture").
            content: Text content to embed and store.
            metadata: Additional metadata dict.

        Returns:
            The document ID.
        """
        doc_id = f"{self.project_id}_{phase}_{artifact_type}_{uuid.uuid4().hex[:8]}"

        meta = {
            "project_id": self.project_id,
            "phase": phase,
            "artifact_type": artifact_type,
        }
        if metadata:
            meta.update({k: str(v) for k, v in metadata.items()})

        # Truncate content for embedding (ChromaDB has limits)
        embed_content = content[:8000] if len(content) > 8000 else content

        self.artifacts.upsert(
            ids=[doc_id],
            documents=[embed_content],
            metadatas=[meta],
        )

        logger.info(
            "Stored artifact: id=%s, phase=%s, type=%s, chars=%d",
            doc_id, phase, artifact_type, len(content),
        )
        return doc_id

    def retrieve(
        self,
        query: str,
        collection: str = "artifacts",
        phase_filter: Optional[str] = None,
        k: int = 5,
    ) -> list[str]:
        """Semantic search across a collection.

        Args:
            query: Search query text.
            collection: "artifacts" or "docs".
            phase_filter: Optional phase to filter by.
            k: Number of results to return.

        Returns:
            List of document content strings, each truncated to 3000 chars.
        """
        coll = self.artifacts if collection == "artifacts" else self.uploaded_docs

        if coll.count() == 0:
            return []

        where_filter = None
        if phase_filter:
            where_filter = {"phase": phase_filter}

        try:
            results = coll.query(
                query_texts=[query],
                n_results=min(k, coll.count()),
                where=where_filter,
            )
        except Exception as exc:
            logger.warning("ChromaDB query failed: %s", exc)
            return []

        documents = results.get("documents", [[]])[0]
        # Truncate each result to 3000 chars for token efficiency
        return [doc[:3000] for doc in documents if doc]

    def store_document(
        self,
        filename: str,
        content: str,
        chunk_size: int = 800,
        overlap: int = 100,
    ) -> list[str]:
        """Chunk and embed an uploaded document.

        Uses a sliding window with configurable chunk size and overlap.

        Args:
            filename: Original filename.
            content: Full text content.
            chunk_size: Characters per chunk.
            overlap: Characters of context carry-over between chunks.

        Returns:
            List of stored document IDs.
        """
        chunks = self._chunk_text(content, chunk_size, overlap)
        doc_ids: list[str] = []

        for i, chunk in enumerate(chunks):
            doc_id = (
                f"{self.project_id}_doc_"
                f"{hashlib.md5(filename.encode()).hexdigest()[:8]}_chunk{i}"
            )

            meta = {
                "project_id": self.project_id,
                "filename": filename,
                "chunk_index": str(i),
                "total_chunks": str(len(chunks)),
                "phase": "upload",
                "artifact_type": "uploaded_document",
            }

            self.uploaded_docs.upsert(
                ids=[doc_id],
                documents=[chunk],
                metadatas=[meta],
            )
            doc_ids.append(doc_id)

        logger.info(
            "Stored document '%s': %d chunks (chunk_size=%d, overlap=%d)",
            filename, len(chunks), chunk_size, overlap,
        )
        return doc_ids

    def _chunk_text(self, text: str, chunk_size: int, overlap: int) -> list[str]:
        """Split text into overlapping chunks using a sliding window."""
        if not text:
            return []

        chunks: list[str] = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk)
            start += chunk_size - overlap
            if start >= len(text):
                break

        if not chunks:
            chunks = [text]

        return chunks

    def summarise_for_storage(self, text: str, max_chars: int = 8000) -> str:
        """Compress text via cheap LLM call before embedding.

        Falls back to simple truncation if LLM is unavailable.

        Args:
            text: Text to summarise.
            max_chars: Maximum output length.

        Returns:
            Summarised or truncated text.
        """
        if len(text) <= max_chars:
            return text

        try:
            import anthropic as _anthropic

            if not self.config.ANTHROPIC_API_KEY:
                return text[:max_chars]

            client = _anthropic.Anthropic(api_key=self.config.ANTHROPIC_API_KEY)
            response = client.messages.create(
                model=self.config.MODEL_CHEAP,
                max_tokens=2000,
                system=(
                    "You are a technical summariser. Compress the following text "
                    "to its essential information, preserving all key technical "
                    "details, names, and relationships. Output only the summary."
                ),
                messages=[
                    {
                        "role": "user",
                        "content": f"Summarise this text in under {max_chars} characters:\n\n{text[:20000]}",
                    }
                ],
            )
            result = ""
            for block in response.content:
                if hasattr(block, "text"):
                    result += block.text
            return result[:max_chars]

        except Exception as exc:
            logger.warning("Summarisation failed: %s. Using truncation.", exc)
            return text[:max_chars]

    def get_all_artifacts(self, phase: Optional[str] = None) -> list[dict]:
        """Retrieve all artifacts, optionally filtered by phase.

        Args:
            phase: Optional phase filter.

        Returns:
            List of dicts with 'id', 'content', and 'metadata' keys.
        """
        try:
            if phase:
                results = self.artifacts.get(
                    where={"phase": phase},
                    include=["documents", "metadatas"],
                )
            else:
                results = self.artifacts.get(
                    include=["documents", "metadatas"],
                )
        except Exception as exc:
            logger.warning("Failed to get artifacts: %s", exc)
            return []

        items: list[dict] = []
        ids = results.get("ids", [])
        documents = results.get("documents", [])
        metadatas = results.get("metadatas", [])

        for i in range(len(ids)):
            items.append({
                "id": ids[i],
                "content": documents[i] if i < len(documents) else "",
                "metadata": metadatas[i] if i < len(metadatas) else {},
            })

        return items

    def delete_project(self) -> None:
        """Delete all collections for this project."""
        try:
            self._client.delete_collection(self._artifacts_name)
            logger.info("Deleted collection: %s", self._artifacts_name)
        except Exception:
            pass

        try:
            self._client.delete_collection(self._docs_name)
            logger.info("Deleted collection: %s", self._docs_name)
        except Exception:
            pass

    @classmethod
    def list_projects(cls, config: Optional[Config] = None) -> list[str]:
        """List all project IDs that have ChromaDB collections.

        Returns:
            List of project ID strings.
        """
        if config is None:
            config = Config()

        persist_dir = os.path.abspath(config.CHROMA_PERSIST_DIR)
        if not os.path.exists(persist_dir):
            return []

        try:
            client = chromadb.PersistentClient(
                path=persist_dir,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            collections = client.list_collections()
            project_ids: set[str] = set()
            for coll in collections:
                name = coll.name if hasattr(coll, "name") else str(coll)
                if name.startswith("sdlc_artifacts_"):
                    pid = name.replace("sdlc_artifacts_", "", 1)
                    project_ids.add(pid)
            return sorted(project_ids)
        except Exception as exc:
            logger.warning("Failed to list projects: %s", exc)
            return []
