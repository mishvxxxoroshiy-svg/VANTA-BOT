"""Google Gemini adapter. Vendor-specific details stay inside this module."""

import math

from google import genai
from google.genai import types

from vanta.models.base import (
    GenerationRequest,
    GenerationResult,
    ModelProviderError,
)


class GeminiProvider:
    """Asynchronous Gemini implementation of the neutral LLM contract."""

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.8-flash",
        embedding_model: str = "gemini-embedding-001",
        client: genai.Client | None = None,
    ) -> None:
        if not api_key and client is None:
            raise ValueError("A Gemini API key is required.")
        self.model = model
        self.embedding_model = embedding_model
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=45_000),
        )
        self._async_client = self._client.aio

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        """Generate text through the official Google Gen AI SDK."""
        if not request.prompt.strip():
            raise ValueError("Generation prompt must not be empty.")
        if request.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be positive.")

        config = types.GenerateContentConfig(
            system_instruction=request.system_instruction,
            temperature=request.temperature,
            max_output_tokens=request.max_output_tokens,
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.LOW,
            ),
        )

        try:
            response = await self._async_client.models.generate_content(
                model=self.model,
                contents=request.prompt,
                config=config,
            )
        except Exception as exc:
            # Do not include provider request details or credentials in logs/errors.
            raise ModelProviderError("Gemini generation request failed.") from exc

        candidates = getattr(response, "candidates", None)
        if candidates:
            finish_reason = getattr(candidates[0], "finish_reason", None)
            if finish_reason is not None:
                reason_name = getattr(
                    finish_reason, "name", str(finish_reason).split(".")[-1]
                )
                if reason_name != "STOP":
                    raise ModelProviderError(
                        "Gemini generation did not finish normally."
                    )

        text = (response.text or "").strip()
        if not text:
            raise ModelProviderError("Gemini returned an empty text response.")

        return GenerationResult(text=text, provider=self.name, model=self.model)

    async def embed(
        self,
        text: str,
        *,
        task_type: str,
    ) -> list[float]:
        """Create a retrieval embedding without exposing Gemini SDK types."""
        if not text.strip():
            raise ValueError("Embedding text must not be empty.")
        if task_type not in {"RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"}:
            raise ValueError("Unsupported embedding task type.")

        try:
            response = await self._async_client.models.embed_content(
                model=self.embedding_model,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=768,
                ),
            )
        except Exception as exc:
            raise ModelProviderError("Gemini embedding request failed.") from exc

        if not response.embeddings or not response.embeddings[0].values:
            raise ModelProviderError("Gemini returned an empty embedding.")
        vector = [float(value) for value in response.embeddings[0].values]
        if not all(math.isfinite(value) for value in vector):
            raise ModelProviderError("Gemini returned an invalid embedding.")
        return vector

    async def close(self) -> None:
        """Close the SDK client's asynchronous transport."""
        await self._async_client.aclose()
