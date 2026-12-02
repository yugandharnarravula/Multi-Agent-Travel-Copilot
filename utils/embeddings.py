"""Hugging Face sentence-transformers: semantic de-duplication of place names.

Exact-string dedup misses near-duplicates the LLM/search emit ("Louvre" vs
"The Louvre Museum" vs "Musee du Louvre"). This uses a small sentence-transformers
embedding model to merge names whose cosine similarity exceeds a threshold.

It is optional and lazy: enable with ``SEMANTIC_DEDUPE=true``; if the dependency
or model is unavailable it falls back to exact-lowercase dedup so the graph never
breaks. Pin the model with ``HF_EMBED_REVISION`` (a commit hash) for
reproducibility — see docs/needs-from-owner.md.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

HF_EMBED_MODEL = os.getenv("HF_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
HF_EMBED_REVISION = os.getenv("HF_EMBED_REVISION") or None  # pin to a commit hash in prod
SIMILARITY_THRESHOLD = float(os.getenv("SEMANTIC_DEDUPE_THRESHOLD", "0.82"))

_model = None
_load_failed = False


def enabled() -> bool:
    return os.getenv("SEMANTIC_DEDUPE", "false").lower() in {"1", "true", "yes"}


def _get_model():
    global _model, _load_failed
    if _model is not None or _load_failed:
        return _model
    try:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(HF_EMBED_MODEL, revision=HF_EMBED_REVISION)
        logger.info("loaded embedding model %s (rev=%s)", HF_EMBED_MODEL, HF_EMBED_REVISION)
    except Exception as exc:  # noqa: BLE001 - optional dependency / download
        logger.warning("sentence-transformers unavailable, exact dedup fallback: %s", exc)
        _load_failed = True
    return _model


def _exact_dedupe(names: list[str]) -> list[int]:
    seen: set[str] = set()
    keep: list[int] = []
    for i, name in enumerate(names):
        key = name.strip().lower()
        if key and key not in seen:
            seen.add(key)
            keep.append(i)
    return keep


def dedupe_indices(names: list[str], threshold: float | None = None) -> list[int]:
    """Return indices of names to KEEP after semantic (or exact) de-duplication.

    Preserves input order and always keeps the first occurrence of a cluster.
    """
    if len(names) < 2:
        return list(range(len(names)))

    model = _get_model() if enabled() else None
    if model is None:
        return _exact_dedupe(names)

    thr = threshold if threshold is not None else SIMILARITY_THRESHOLD
    try:
        from sentence_transformers.util import cos_sim

        embeddings = model.encode(names, normalize_embeddings=True)
        keep: list[int] = []
        for i in range(len(names)):
            dup = False
            for j in keep:
                if float(cos_sim(embeddings[i], embeddings[j])) >= thr:
                    dup = True
                    break
            if not dup:
                keep.append(i)
        return keep
    except Exception as exc:  # noqa: BLE001
        logger.warning("semantic dedup failed, exact fallback: %s", exc)
        return _exact_dedupe(names)


def dedupe(names: list[str], threshold: float | None = None) -> list[str]:
    return [names[i] for i in dedupe_indices(names, threshold)]
