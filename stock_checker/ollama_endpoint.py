"""Resolve a reachable local Ollama base URL (ops honesty).

amvara8 tunnel binds docker0 (``172.17.0.1:11434``) so containers reach
``host.docker.internal`` — not ``127.0.0.1``. Host healthcheck/watchdog that
only probe loopback invent a false FAIL and skip the overnight autoresearch
loop while the desk AI path is already live. xang1234 / portfolio AI
claim-honesty: requested probe ≠ usable endpoint.

FinRobot ``llm_probe``: classify unreachable local LLM endpoints
(``connect`` / ``timeout`` / ``http`` / ``auth`` / ``not_found`` / ``unknown``)
so friends see *why* Ollama/cloud is dead — not a bare FAIL / unknown.
"""

from __future__ import annotations

import os
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlparse, urlunparse

DEFAULT_LOOPBACK = "http://127.0.0.1:11434"
DEFAULT_DOCKER0 = "http://172.17.0.1:11434"
DOCKER_INTERNAL_HOST = "host.docker.internal"
DOCKER0_IP = "172.17.0.1"

# Stable vocabulary (FinRobot classify_provider_error peer).
OLLAMA_PROBE_OK = "ok"
OLLAMA_PROBE_CODES = frozenset(
    {"ok", "connect", "timeout", "http", "auth", "not_found", "unknown"}
)


def repo_dotenv_path() -> Path:
    """Repo ``.env`` beside ``stock_checker/`` — never a host-global file."""
    return Path(__file__).resolve().parents[1] / ".env"


def apply_missing_repo_dotenv(
    keys: Iterable[str],
    *,
    path: Path | None = None,
) -> None:
    """Fill missing env keys from repo ``.env`` without overriding a set value.

    Host healthcheck/watchdog used to probe loopback/docker0 while compose
    already honored a custom ``OLLAMA_HOST`` from ``.env`` (GitHub #7).
    Empty/whitespace env counts as missing. Only the named keys are read.
    """
    wanted = {str(key).strip() for key in keys if str(key).strip()}
    if not wanted:
        return
    env_path = path if path is not None else repo_dotenv_path()
    try:
        text = env_path.read_text(encoding="utf-8")
    except OSError:
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key not in wanted:
            continue
        if (os.getenv(key) or "").strip():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1].strip()
        if value:
            os.environ[key] = value


def _normalize_base(raw: object) -> Optional[str]:
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip()
    if not text or text in {"True", "False", "None"}:
        return None
    return text.rstrip("/")


def rewrite_unresolved_docker_internal(raw: object) -> Optional[str]:
    """Keep a reachable base; map unresolved host.docker.internal to docker0.

    Compose trader/desk inject ``host.docker.internal``. Host-network CLI
    containers and ``docker run --network host`` do not, so the house
    ``OLLAMA_HOST`` / ``LAYA_BASE_URL`` names fail DNS while the docker0
    tunnel is already up. Bool/gap junk stays ``None`` (never invent a
    host). When the name resolves, leave the URL unchanged.
    """
    base = _normalize_base(raw)
    if base is None:
        return None
    parsed = urlparse(base)
    if parsed.hostname != DOCKER_INTERNAL_HOST:
        return base
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        socket.getaddrinfo(DOCKER_INTERNAL_HOST, port)
        return base
    except OSError:
        netloc = DOCKER0_IP if parsed.port is None else f"{DOCKER0_IP}:{parsed.port}"
        return urlunparse(parsed._replace(netloc=netloc)).rstrip("/")


def configured_ollama_base_url(explicit: object | None = None) -> str:
    """OLLAMA_HOST (or explicit) after docker-internal rewrite; else localhost."""
    raw = explicit if explicit not in (None, "") else os.getenv("OLLAMA_HOST")
    rewritten = rewrite_unresolved_docker_internal(raw)
    if rewritten:
        return rewritten
    return "http://localhost:11434"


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

    raw_env = env_host if env_host is not None else os.getenv("OLLAMA_HOST")
    # House .env names host.docker.internal; the host cannot resolve that
    # name, while docker0 already serves the amvara8 tunnel (GitHub #7).
    rewritten = rewrite_unresolved_docker_internal(raw_env)
    _add(rewritten if rewritten is not None else raw_env)
    _add(loopback)
    _add(docker0)
    return out


def classify_ollama_error(exc_or_text: object | None) -> str:
    """Map a probe/LLM failure to a stable code (FinRobot llm_probe).

    Returns one of ``ok`` | ``connect`` | ``timeout`` | ``http`` | ``auth`` |
    ``not_found`` | ``unknown``. Bool / empty refuse → ``unknown`` (never invent
    ``ok`` from ``True``). Display/ops honesty only — not a trade gate.
    """
    if exc_or_text is None or isinstance(exc_or_text, bool):
        return "unknown"
    if isinstance(exc_or_text, BaseException):
        return _classify_exc(exc_or_text)
    text = str(exc_or_text).strip()
    if not text:
        return "unknown"
    # Prefer stamped token from analyzer / probe (``ollama_error:connect``).
    low = text.casefold()
    for token in ("ollama_error:", "llm_error:", "provider_error:"):
        if token in low:
            after = low.split(token, 1)[1]
            code = after.split(None, 1)[0].split(":", 1)[0].strip(".,;")
            if code in OLLAMA_PROBE_CODES and code != "ok":
                return code
    return _classify_text(low)


def _classify_exc(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        code = int(getattr(exc, "code", 0) or 0)
        if code in (401, 403):
            return "auth"
        if code == 404:
            return "not_found"
        return "http"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, (ConnectionError, socket.timeout, socket.gaierror)):
        return "connect" if not isinstance(exc, socket.timeout) else "timeout"
    # URLError wraps timeout / refused / DNS under .reason
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, BaseException) and reason is not exc:
            nested = _classify_exc(reason)
            if nested != "unknown":
                return nested
        return _classify_text(str(exc).casefold())
    name = type(exc).__name__.casefold()
    if "timeout" in name:
        return "timeout"
    if "connect" in name or name in {"connectionrefusederror", "gaierror"}:
        return "connect"
    return _classify_text(str(exc).casefold())


def _classify_text(low: str) -> str:
    if any(
        s in low
        for s in (
            "timed out",
            "timeout",
            "read timed out",
            "connecttimeout",
        )
    ):
        return "timeout"
    if any(
        s in low
        for s in (
            "connection refused",
            "couldn't connect",
            "could not connect",
            "connecterror",
            "network is unreachable",
            "name or service not known",
            "nodename nor servname",
            "failed to establish",
            "errno 111",
            "errno 61",
            "errno -2",
            "errno 8",
        )
    ):
        return "connect"
    if any(
        s in low
        for s in (
            "unauthorized",
            "authentication",
            "api key",
            "api_key",
            "http 401",
            "http 403",
            " 401",
            " 403",
        )
    ):
        return "auth"
    if any(s in low for s in ("not found", "http 404", " 404", "no such model")):
        return "not_found"
    if "http " in low or "httperror" in low:
        return "http"
    return "unknown"


def format_ollama_unreachable_bit(code: object | None) -> str:
    """Compact ``unreachable · connect`` bit; empty when ok/blank/bool."""
    if code is None or isinstance(code, bool):
        return ""
    raw = str(code).strip().casefold()
    if not raw or raw == "ok" or raw not in OLLAMA_PROBE_CODES:
        return ""
    return f"unreachable · {raw}"


def coerce_ollama_unreachable_bit(raw: object | None) -> str:
    """Accept a probe code or CLI stderr line → ``unreachable · code``.

    Healthcheck/watchdog capture ``python3 -m …`` stderr; refuse bool/blank
    so ``True`` cannot invent ``unreachable · true``.
    """
    if raw is None or isinstance(raw, bool):
        return ""
    text = str(raw).strip()
    if not text:
        return ""
    line = text.splitlines()[0].strip()
    low = line.casefold()
    if low.startswith("unreachable ·"):
        code = low.split("·", 1)[-1].strip()
        return format_ollama_unreachable_bit(code)
    return format_ollama_unreachable_bit(line)


def healthcheck_ollama_down_line(
    code_or_bit: object | None = None,
    *,
    ai_mode_off: bool = False,
) -> str:
    """Ops line when every host probe fails (FinRobot classify honesty).

    Display/ops only — not a trade gate. Default bit is ``unreachable · unknown``
    when code/bit is missing or refused.
    """
    bit = coerce_ollama_unreachable_bit(code_or_bit) or "unreachable · unknown"
    if ai_mode_off:
        return f"ollama {bit} (AI_MODE=off — optional)"
    return f"ollama {bit} — ollama serve / amvara8 tunnel"


def probe_base_url_status(
    base: str, *, timeout: float = 2.0
) -> tuple[bool, str]:
    """``GET {base}/api/tags`` → ``(ok, code)`` with FinRobot classification."""
    url = f"{base.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310
            status = int(getattr(resp, "status", 200))
            if 200 <= status < 300:
                return True, OLLAMA_PROBE_OK
            if status in (401, 403):
                return False, "auth"
            if status == 404:
                return False, "not_found"
            return False, "http"
    except Exception as exc:  # noqa: BLE001 — classify any probe failure
        return False, classify_ollama_error(exc)


def probe_base_url(base: str, *, timeout: float = 2.0) -> bool:
    """True when ``GET {base}/api/tags`` succeeds."""
    ok, _code = probe_base_url_status(base, timeout=timeout)
    return ok


def usable_ollama_base_url() -> str:
    """Reachable host Ollama base, else rewritten env / localhost.

    Sprint, clean-code, and the autoresearch worker used to default to
    closed ``127.0.0.1`` while healthcheck already reached docker0.
    Resolve first; a down tunnel still speaks the rewritten env URL so
    the caller can fail with a real host, not invent a quieter one.
    """
    resolved = resolve_base_url()
    if resolved:
        return resolved.rstrip("/")
    return configured_ollama_base_url()


def resolve_base_url(
    *,
    env_host: object | None = None,
    docker0: object | None = DEFAULT_DOCKER0,
    loopback: object | None = DEFAULT_LOOPBACK,
    timeout: float = 2.0,
    candidates: Iterable[str] | None = None,
) -> Optional[str]:
    """First reachable Ollama base, or None when every probe fails."""
    base, _code = resolve_base_url_status(
        env_host=env_host,
        docker0=docker0,
        loopback=loopback,
        timeout=timeout,
        candidates=candidates,
    )
    return base


def resolve_base_url_status(
    *,
    env_host: object | None = None,
    docker0: object | None = DEFAULT_DOCKER0,
    loopback: object | None = DEFAULT_LOOPBACK,
    timeout: float = 2.0,
    candidates: Iterable[str] | None = None,
) -> tuple[Optional[str], str]:
    """First reachable base + code, or ``(None, fail_code)`` when all fail.

    Fail code is the first non-ok probe class (connect before timeout when
    several fail — friends debug the tunnel first). Empty candidate list →
    ``unknown``.
    """
    urls = (
        list(candidates)
        if candidates is not None
        else candidate_base_urls(
            env_host=env_host, docker0=docker0, loopback=loopback
        )
    )
    if not urls:
        return None, "unknown"
    fail_code = "unknown"
    for base in urls:
        ok, code = probe_base_url_status(base, timeout=timeout)
        if ok:
            return base, OLLAMA_PROBE_OK
        if fail_code == "unknown" and code in OLLAMA_PROBE_CODES and code != "ok":
            fail_code = code
        elif code == "connect":
            # Prefer connect over softer classes (tunnel / docker0 miss).
            fail_code = "connect"
    return None, fail_code


def main() -> int:
    """CLI: print resolved base URL (exit 0); classify fail on stderr (exit 1).

    Scripts capture stdout only — keep failure stdout empty so
    ``OLLAMA_HOST="$(python3 -m … || true)"`` cannot invent a host from
    ``unreachable · connect``.
    """
    import sys

    apply_missing_repo_dotenv(("OLLAMA_HOST",))
    base, code = resolve_base_url_status()
    if not base:
        bit = format_ollama_unreachable_bit(code) or "unreachable · unknown"
        print(bit, file=sys.stderr, flush=True)
        return 1
    print(base)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
