from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv()


def _secret(value: str | None) -> SecretStr | None:
    return SecretStr(value) if value else None


def get_chat_model(provider: str = "groq"):
    provider = (provider or "groq").lower()

    if provider == "openai":
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            api_key=_secret(os.getenv("OPENAI_API_KEY")),
            temperature=0,
        )

    return ChatGroq(
        model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        api_key=_secret(os.getenv("GROQ_API_KEY")),
        temperature=0,
    )
