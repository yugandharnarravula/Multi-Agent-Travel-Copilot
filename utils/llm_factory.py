"""Backward-compatible shim.

The provider-agnostic factory lives in :mod:`utils.llm`. This thin wrapper keeps
the old ``get_chat_model(provider)`` entrypoint working; new code should prefer
``utils.llm.get_role_model(role)`` or ``utils.llm.build_chat_model(...)``.
"""

from __future__ import annotations

import os

from utils.llm import build_chat_model


def get_chat_model(provider: str = "groq"):
    provider = (provider or "groq").lower()
    model = os.getenv(f"{provider.upper()}_MODEL")
    return build_chat_model(provider, model)
