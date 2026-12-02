"""Provider-agnostic chat-model factory with per-role configuration.

Supported providers: ``groq``, ``openai``, ``anthropic``, ``openrouter``
(covers DeepSeek/Gemini/Moonshot via its OpenAI-compatible endpoint) and
``ollama``/``vllm`` (self-hosted, OpenAI-compatible).

Each role (intake / structure / plan / critic) can be pointed at a different
model via env so the "right model per job" idea is configurable without code
changes:

    INTAKE_MODEL, INTAKE_PROVIDER, STRUCTURE_MODEL, STRUCTURE_PROVIDER, ...

Falling back to ``MODEL_PROVIDER`` + the provider's default model when unset.
Every model is built with a request timeout and client-side retries; an optional
cross-provider fallback can be attached with ``<ROLE>_FALLBACK_{PROVIDER,MODEL}``.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from pydantic import SecretStr

logger = logging.getLogger(__name__)

_KNOWN_PROVIDERS = {"groq", "openai", "anthropic", "openrouter", "ollama", "vllm"}

ROLES = ("intake", "structure", "plan", "critic", "judge")

_DEFAULT_MODEL = {
    "groq": "openai/gpt-oss-120b",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-4-5-20251001",
    "openrouter": "deepseek/deepseek-chat",
    "ollama": "llama3.2:3b",
}

_OPENROUTER_BASE = "https://openrouter.ai/api/v1"


def _secret(value: str | None) -> SecretStr | None:
    return SecretStr(value) if value else None


def build_chat_model(
    provider: str,
    model: str | None = None,
    *,
    temperature: float = 0.0,
    timeout: float = 30.0,
    max_retries: int = 2,
):
    """Construct a langchain chat model for ``provider``.

    Raises ValueError for an unknown provider. Missing API keys do not raise
    here (the error surfaces at call time) so the graph can still be built in
    environments where only some providers are configured.
    """
    provider = (provider or "groq").lower()
    if provider not in _KNOWN_PROVIDERS:
        raise ValueError(f"Unknown LLM provider: {provider!r}")
    model_id = model or _DEFAULT_MODEL.get(provider) or ""

    # Splat kwargs as dict[str, Any] so per-provider differences in langchain's
    # constructor signatures don't fight mypy's stubs.
    common: dict[str, Any] = {"model": model_id, "temperature": temperature, "max_retries": max_retries}

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(api_key=_secret(os.getenv("GROQ_API_KEY")), **common)

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(api_key=_secret(os.getenv("OPENAI_API_KEY")), timeout=timeout, **common)

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        anthropic_opts: dict[str, Any] = {"api_key": _secret(os.getenv("ANTHROPIC_API_KEY")), "timeout": timeout}
        return ChatAnthropic(**anthropic_opts, **common)

    if provider == "openrouter":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=_secret(os.getenv("OPENROUTER_API_KEY")),
            base_url=os.getenv("OPENROUTER_BASE_URL", _OPENROUTER_BASE),
            timeout=timeout,
            **common,
        )

    # ollama / vllm (OpenAI-compatible, self-hosted)
    base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    try:
        from langchain_ollama import ChatOllama

        return ChatOllama(model=model_id, base_url=base, temperature=temperature)
    except ImportError:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=_secret(os.getenv("OLLAMA_API_KEY", "ollama")),
            base_url=base.rstrip("/") + "/v1",
            timeout=timeout,
            **common,
        )


def get_role_model(role: str):
    """Build the model configured for a role, with an optional fallback chain."""
    if role not in ROLES:
        raise KeyError(f"Unknown role {role!r}; known: {ROLES}")

    env = role.upper()
    provider = os.getenv(f"{env}_PROVIDER") or os.getenv("MODEL_PROVIDER") or "groq"
    model = os.getenv(f"{env}_MODEL")
    primary = build_chat_model(provider, model)

    fb_provider = os.getenv(f"{env}_FALLBACK_PROVIDER")
    if fb_provider:
        fb_model = os.getenv(f"{env}_FALLBACK_MODEL")
        try:
            fallback = build_chat_model(fb_provider, fb_model)
            return primary.with_fallbacks([fallback])
        except (ValueError, ImportError) as exc:
            logger.warning("Could not build fallback for role %s: %s", role, exc)

    return primary
