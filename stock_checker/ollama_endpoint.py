"""Resolve a reachable local Ollama base URL (ops honesty).

amvara8 tunnel binds docker0 (``172.17.0.1:11434``) so containers reach
``host.docker.internal`` — not ``127.0.0.1``. Host healthcheck/watchdog that
only probe loopback invent a false FAIL and skip the overnight autoresearch
loop while the desk AI path is already live. xang1234 / portfolio AI
claim-honesty: requested probe ≠ usable endpoint.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from typing import Iterable, Optional

DEFAULT_LOOPBACK = "http://127.0.0.1:11434"
DEFAULT_DOCKER0 = "http://172.17.0.1:11434"


def _normalize_base(raw: object) -> Optional[str]:
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip()
    if not text or text in {"True", "False", "None"}:
        return None
    return text.rstrip("/")


def candidate_base_urls(
    *,
    env_host: object | None = None,
    docker0: object | None = DEFAULT_DOCKER0,
    loopback: object | None = DEFAULT_LOOPBACK,
) -> list[str]:
    """Ordered probe list — env first, then loopback, then docker0 tunnel.

    Bool/gap junk hosts are skipped (never invent ``http://True``).
    Duplicates collapse while preserving order.
    """
    out: list[str] = []
    seen: set[str] = set()

    def _add(raw: object | None) -> None:
        base = _normalize_base(raw)
        if base is None or base in seen:
            return
        seen.add(base)
        out.append(base)

    _add(env_host if env_host is not None else os.getenv("OLLAMA_HOST"))
    _add(loopback)
    _add(docker0)
    return out


def probe_base_url(base: str, *, timeout: float = 2.0) -> bool:
    """True when ``GET {base}/api/tags`` succeeds."""
    url = f"{base.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310
            return 200 <= int(getattr(resp, "status", 200)) < 300
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def resolve_base_url(
    *,
    env_host: object | None = None,
    docker0: object | None = DEFAULT_DOCKER0,
    loopback: object | None = DEFAULT_LOOPBACK,
    timeout: float = 2.0,
    candidates: Iterable[str] | None = None,
) -> Optional[str]:
    """First reachable Ollama base, or None when every probe fails."""
    urls = (
        list(candidates)
        if candidates is not None
        else candidate_base_urls(
            env_host=env_host, docker0=docker0, loopback=loopback
        )
    )
    for base in urls:
        if probe_base_url(base, timeout=timeout):
            return base
    return None


def main() -> int:
    """CLI: print resolved base URL (exit 0) or nothing (exit 1)."""
    base = resolve_base_url()
    if not base:
        return 1
    print(base)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
