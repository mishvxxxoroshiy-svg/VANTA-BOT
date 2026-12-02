"""Tests for the provider-neutral model layer and Gemini adapter."""

from types import SimpleNamespace

import pytest

from vanta.models.base import GenerationRequest, GenerationResult, LLMProvider, ModelProviderError
from vanta.models.gemini import GeminiProvider


class FakeProvider:
    async def generate(self, request: GenerationRequest) -> GenerationResult:
        return GenerationResult(
            text=f"Echo: {request.prompt}",
            provider="fake",
            model="test-model",
        )

    async def close(self) -> None:
        return None


class FakeGeminiClient:
    def __init__(
        self,
        response_text: str = "Gemini response",
        error: Exception | None = None,
        finish_reason: str | None = None,
    ):
        self.response_text = response_text
        self.error = error
        self.finish_reason = finish_reason
        self.closed = False
        self.last_generation_kwargs = None
        self.aio = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=self.generate_content,
                embed_content=self.embed_content,
            ),
            aclose=self.aclose,
        )

    async def generate_content(self, **kwargs):
        self.last_generation_kwargs = kwargs
        if self.error:
            raise self.error
        candidates = (
            [SimpleNamespace(finish_reason=self.finish_reason)]
            if self.finish_reason is not None
            else None
        )
        return SimpleNamespace(text=self.response_text, candidates=candidates)

    async def embed_content(self, **kwargs):
        if self.error:
            raise self.error
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3])]
        )

    async def aclose(self):
        self.closed = True


@pytest.mark.asyncio
async def test_provider_contract_is_vendor_neutral() -> None:
    provider: LLMProvider = FakeProvider()
    result = await provider.generate(GenerationRequest(prompt="Привет"))

    assert result.text == "Echo: Привет"
    assert result.provider == "fake"
    assert result.model == "test-model"
    await provider.close()


def test_generation_request_has_safe_defaults() -> None:
    request = GenerationRequest(prompt="Hello")

    assert request.system_instruction is None
    assert request.temperature == 0.8
    assert request.max_output_tokens == 1024


@pytest.mark.asyncio
async def test_gemini_adapter_normalizes_response() -> None:
    client = FakeGeminiClient(response_text="  Привет от Gemini  ")
    provider = GeminiProvider(api_key="", client=client)

    result = await provider.generate(GenerationRequest(prompt="Привет"))

    assert result.text == "Привет от Gemini"
    assert result.provider == "gemini"
    assert result.model == "gemini-3.8-flash"
    assert (
        client.last_generation_kwargs["config"].thinking_config.thinking_level
        == "LOW"
    )
    await provider.close()
    assert client.closed is True


@pytest.mark.asyncio
async def test_gemini_adapter_wraps_provider_errors() -> None:
    client = FakeGeminiClient(error=RuntimeError("private provider detail"))
    provider = GeminiProvider(api_key="", client=client)

    with pytest.raises(ModelProviderError, match="Gemini generation request failed"):
        await provider.generate(GenerationRequest(prompt="Hello"))


@pytest.mark.asyncio
async def test_gemini_adapter_rejects_empty_response() -> None:
    provider = GeminiProvider(api_key="", client=FakeGeminiClient(response_text="   "))

    with pytest.raises(ModelProviderError, match="empty text response"):
        await provider.generate(GenerationRequest(prompt="Hello"))


@pytest.mark.asyncio
async def test_gemini_adapter_normalizes_embeddings():
    client = FakeGeminiClient()
    provider = GeminiProvider(api_key="", client=client)

    vector = await provider.embed(
        "A memory about a future trip.",
        task_type="RETRIEVAL_DOCUMENT",
    )

    assert vector == [0.1, 0.2, 0.3]


@pytest.mark.asyncio
async def test_gemini_adapter_rejects_unsupported_embedding_task():
    provider = GeminiProvider(api_key="", client=FakeGeminiClient())

    with pytest.raises(ValueError, match="Unsupported embedding task"):
        await provider.embed("Hello", task_type="CLASSIFICATION")



@pytest.mark.asyncio
async def test_gemini_adapter_rejects_truncated_generation():
    provider = GeminiProvider(
        api_key="",
        client=FakeGeminiClient(
            response_text="Ответ оборвался",
            finish_reason="MAX_TOKENS",
        ),
    )

    with pytest.raises(ModelProviderError, match="did not finish normally"):
        await provider.generate(GenerationRequest(prompt="Скажи привет"))
