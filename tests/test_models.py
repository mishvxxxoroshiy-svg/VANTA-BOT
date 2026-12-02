"""Tests for the provider-neutral model layer."""

import pytest

from vanta.models.base import GenerationRequest, GenerationResult, LLMProvider


class FakeProvider:
    async def generate(self, request: GenerationRequest) -> GenerationResult:
        return GenerationResult(
            text=f"Echo: {request.prompt}",
            provider="fake",
            model="test-model",
        )

    async def close(self) -> None:
        return None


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
