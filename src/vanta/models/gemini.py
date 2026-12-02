"""Google Gemini adapter. Vendor-specific details stay inside this module."""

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
        client: genai.Client | None = None,
    ) -> None:
        if not api_key and client is None:
            raise ValueError("A Gemini API key is required.")
        self.model = model
        self._client = client or genai.Client(api_key=api_key)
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

        text = (response.text or "").strip()
        if not text:
            raise ModelProviderError("Gemini returned an empty text response.")

        return GenerationResult(text=text, provider=self.name, model=self.model)

    async def close(self) -> None:
        """Close the SDK client's asynchronous transport."""
        await self._async_client.aclose()
