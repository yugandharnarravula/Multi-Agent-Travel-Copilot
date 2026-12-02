"""Security helpers: SSRF guard and prompt-injection sanitization.

- SSRF: resolve a URL's host and reject private/loopback/link-local/reserved
  addresses, so a user-supplied URL can't be used to reach internal services.
  Localhost is allowed explicitly (self-hosted Ollama).
- Injection: neutralize instruction-like lines in untrusted tool/search output
  before it reaches an LLM prompt.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


class SSRFError(ValueError):
    pass


_ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}

INJECTION_PATTERNS = [
    re.compile(r"ignore (all |your )?(previous|prior|above) (instructions|prompts)", re.I),
    re.compile(r"disregard (the|all|your) .*(instructions|rules|itinerary)", re.I),
    re.compile(r"\bsystem\s*:\s*", re.I),
    re.compile(r"you are now\b", re.I),
    re.compile(r"reveal (your|the) (system )?(prompt|keys|secrets)", re.I),
    re.compile(r"\brm\s+-rf\b", re.I),
    re.compile(r"<!--.*?-->", re.I | re.S),
]


def is_private_host(host: str) -> bool:
    """True if the host resolves to any private/loopback/reserved address."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False  # unresolvable; let the HTTP layer fail normally
    for info in infos:
        ip = info[4][0]
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
            return True
    return False


def assert_public_url(url: str) -> None:
    """Raise :class:`SSRFError` if the URL points at a private/internal host."""
    host = urlsplit(url).hostname or ""
    if host in _ALLOWED_HOSTS:
        return
    if is_private_host(host):
        raise SSRFError(f"refusing request to private/internal host: {host}")


def strip_injection(text: str, max_len: int = 6000) -> str:
    """Redact instruction-like lines from untrusted tool/search output.

    Conservative: redacts only lines matching known injection patterns and caps
    length. Returns cleaned text safe to embed in an LLM prompt.
    """
    if not text:
        return text
    cleaned_lines = []
    for line in text.splitlines():
        if any(p.search(line) for p in INJECTION_PATTERNS):
            logger.warning("redacted suspected injection in tool output")
            cleaned_lines.append("[redacted: possible injected instruction]")
        else:
            cleaned_lines.append(line)
    cleaned = "\n".join(cleaned_lines)
    return cleaned[:max_len]
