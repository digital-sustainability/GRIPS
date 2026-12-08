"""
Semantic exception hierarchy for the RAG pipeline.

Exceptions are grouped by domain (Embedding, LLM, Network, RAG, Verification)
to enable context-aware error handling and recovery strategies.
"""


class RAGException(Exception):
    """Base exception for all RAG pipeline errors."""

    pass


class EmbeddingError(RAGException):
    """Embedding service errors (Ollama, OpenRouter)."""

    pass


class EmbeddingTimeoutError(EmbeddingError):
    """Model loading or batch processing timeout."""

    pass


class EmbeddingNetworkError(EmbeddingError):
    """Network error during embedding API call."""

    pass


class LLMError(RAGException):
    """LLM provider errors (Anthropic, OpenAI, OpenRouter)."""

    pass


class LLMParsingError(LLMError):
    """Failed to parse LLM response (JSON/format mismatch)."""

    pass


class NetworkError(RAGException):
    """Network-level errors (HTTP, DNS, timeout)."""

    pass


class RAGRetrievalError(RAGException):
    """OpenSearch, indexing, or retrieval failures."""

    pass


class VerificationError(RAGException):
    """Statement verification pipeline errors."""

    pass


class PDFProcessingError(RAGException):
    """PDF parsing or extraction errors."""

    pass
