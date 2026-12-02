"""Provider-neutral contracts for text generation."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    """A model request independent of any vendor SDK."""

    prompt: str
    system_instruction: str | None = None
    temperature: float = 0.8
    max_output_tokens: int = 1024


@dataclass(frozen=True, slots=True)
class GenerationResult:
    """A normalized text-generation result."""

    text: str
    provider: str
    model: str


class ModelProviderError(RuntimeError):
    """Raised when a model provider cannot produce a usable response."""


@runtime_checkable
class LLMProvider(Protocol):
    """Interface implemented by every model provider adapter."""

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        """Generate a text response."""

    async def close(self) -> None:
        """Release provider resources."""



@runtime_checkable
class EmbeddingProvider(Protocol):
    """Optional provider capability for semantic retrieval."""

    async def embed(
        self,
        text: str,
        *,
        task_type: str,
    ) -> list[float]:
        """Return a dense vector for retrieval or query text."""
