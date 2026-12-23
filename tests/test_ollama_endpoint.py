"""Offline tests for Ollama endpoint probe order + FinRobot classify."""

from __future__ import annotations

import os
import socket
import urllib.error

from pathlib import Path

from stock_checker.ollama_endpoint import (
    apply_missing_repo_dotenv,
    candidate_base_urls,
    classify_ollama_error,
    coerce_ollama_unreachable_bit,
    configured_ollama_base_url,
    format_ollama_unreachable_bit,
    healthcheck_ollama_down_line,
    main as ollama_main,
    resolve_base_url,
    resolve_base_url_status,
    rewrite_unresolved_docker_internal,
    usable_ollama_base_url,
)


def test_candidate_base_urls_order_and_dedupe() -> None:
    urls = candidate_base_urls(
        env_host="http://127.0.0.1:11434/",
        loopback="http://127.0.0.1:11434",
        docker0="http://172.17.0.1:11434",
    )
    assert urls == [
        "http://127.0.0.1:11434",
        "http://172.17.0.1:11434",
    ]


def test_rewrite_unresolved_docker_internal_maps_to_docker0(monkeypatch) -> None:
    def boom(*_a, **_k):
        raise OSError("Name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    assert (
        rewrite_unresolved_docker_internal("http://host.docker.internal:11434/")
        == "http://172.17.0.1:11434"
    )
    assert (
        rewrite_unresolved_docker_internal("http://host.docker.internal:11435")
        == "http://172.17.0.1:11435"
    )
    assert rewrite_unresolved_docker_internal(True) is None
    assert rewrite_unresolved_docker_internal("http://127.0.0.1:11434") == (
        "http://127.0.0.1:11434"
    )


def test_rewrite_keeps_host_when_docker_internal_resolves(monkeypatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_a, **_k: [(None, None, None, None, ("172.17.0.1", 11434))],
    )
    assert (
        rewrite_unresolved_docker_internal("http://host.docker.internal:11434")
        == "http://host.docker.internal:11434"
    )


def test_configured_ollama_base_url_honors_env(monkeypatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_a, **_k: [(None, None, None, None, ("172.17.0.1", 11434))],
    )
    monkeypatch.setenv("OLLAMA_HOST", "http://host.docker.internal:11434")
    assert configured_ollama_base_url() == "http://host.docker.internal:11434"
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    assert configured_ollama_base_url() == "http://localhost:11434"
    assert configured_ollama_base_url(True) == "http://localhost:11434"


def test_candidate_base_urls_rewrite_unresolved_docker_internal(monkeypatch) -> None:
    """Host .env names host.docker.internal; probe docker0, not a DNS miss."""
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_a, **_k: (_ for _ in ()).throw(OSError("Name or service not known")),
    )
    urls = candidate_base_urls(
        env_host="http://host.docker.internal:11434",
        loopback="http://127.0.0.1:11434",
        docker0="http://172.17.0.1:11434",
    )
    assert urls == [
        "http://172.17.0.1:11434",
        "http://127.0.0.1:11434",
    ]


def test_usable_ollama_base_url_prefers_docker0_over_closed_loopback(
    monkeypatch,
) -> None:
    """Sprint/clean-code used to keep closed 127.0.0.1 while docker0 was live."""
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434")

    def fake_status(base: str, *, timeout: float = 2.0):
        if base.endswith("172.17.0.1:11434"):
            return True, "ok"
        return False, "connect"

    monkeypatch.setattr(
        "stock_checker.ollama_endpoint.probe_base_url_status", fake_status
    )
    assert usable_ollama_base_url() == "http://172.17.0.1:11434"


def test_candidate_base_urls_refuse_bool_invent() -> None:
    urls = candidate_base_urls(
        env_host=True,
        loopback="http://127.0.0.1:11434",
        docker0=False,
    )
    assert urls == ["http://127.0.0.1:11434"]


def test_resolve_base_url_uses_first_reachable(monkeypatch) -> None:
    seen: list[str] = []

    def fake_status(base: str, *, timeout: float = 2.0):
        seen.append(base)
        if base.endswith("172.17.0.1:11434"):
            return True, "ok"
        return False, "connect"

    monkeypatch.setattr(
        "stock_checker.ollama_endpoint.probe_base_url_status", fake_status
    )
    base = resolve_base_url(
        env_host=None,
        loopback="http://127.0.0.1:11434",
        docker0="http://172.17.0.1:11434",
    )
    assert base == "http://172.17.0.1:11434"
    assert seen == [
        "http://127.0.0.1:11434",
        "http://172.17.0.1:11434",
    ]


def test_resolve_base_url_none_when_all_fail(monkeypatch) -> None:
    monkeypatch.setattr(
        "stock_checker.ollama_endpoint.probe_base_url_status",
        lambda *_a, **_k: (False, "connect"),
    )
    assert resolve_base_url() is None
    base, code = resolve_base_url_status(
        loopback="http://127.0.0.1:11434",
        docker0="http://172.17.0.1:11434",
    )
    assert base is None
    assert code == "connect"


def test_classify_ollama_error_codes() -> None:
    assert classify_ollama_error(None) == "unknown"
    assert classify_ollama_error(True) == "unknown"
    assert classify_ollama_error(False) == "unknown"
    assert classify_ollama_error("") == "unknown"
    assert (
        classify_ollama_error("ollama_error:connect Make sure Ollama")
        == "connect"
    )
    assert classify_ollama_error("llm_error:timeout") == "timeout"
    assert classify_ollama_error("HTTP 401 unauthorized") == "auth"
    assert classify_ollama_error("HTTP 404 no such model") == "not_found"
    assert (
        classify_ollama_error(
            urllib.error.URLError(ConnectionRefusedError(111, "refused"))
        )
        == "connect"
    )
    assert classify_ollama_error(TimeoutError("timed out")) == "timeout"
    assert (
        classify_ollama_error(urllib.error.HTTPError("http://x", 403, "no", {}, None))
        == "auth"
    )
    assert classify_ollama_error(socket.gaierror(8, "name")) == "connect"


def test_format_ollama_unreachable_bit() -> None:
    assert format_ollama_unreachable_bit("connect") == "unreachable · connect"
    assert format_ollama_unreachable_bit("ok") == ""
    assert format_ollama_unreachable_bit(True) == ""
    assert format_ollama_unreachable_bit("bogus") == ""


def test_coerce_ollama_unreachable_bit_from_stderr() -> None:
    """Healthcheck captures CLI stderr — parse line or bare code."""
    assert (
        coerce_ollama_unreachable_bit("unreachable · connect\n")
        == "unreachable · connect"
    )
    assert coerce_ollama_unreachable_bit("timeout") == "unreachable · timeout"
    assert coerce_ollama_unreachable_bit(True) == ""
    assert coerce_ollama_unreachable_bit("") == ""
    assert coerce_ollama_unreachable_bit("unreachable · bogush") == ""


def test_healthcheck_ollama_down_line() -> None:
    """FinRobot classify on host healthcheck — not bare 'not reachable'."""
    assert (
        healthcheck_ollama_down_line("connect")
        == "ollama unreachable · connect — ollama serve / amvara8 tunnel"
    )
    assert (
        healthcheck_ollama_down_line(
            "unreachable · timeout", ai_mode_off=True
        )
        == "ollama unreachable · timeout (AI_MODE=off — optional)"
    )
    assert (
        healthcheck_ollama_down_line(None)
        == "ollama unreachable · unknown — ollama serve / amvara8 tunnel"
    )
    assert (
        healthcheck_ollama_down_line(True)
        == "ollama unreachable · unknown — ollama serve / amvara8 tunnel"
    )


def test_apply_missing_repo_dotenv_fills_blank_not_override(
    tmp_path: Path, monkeypatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'OLLAMA_HOST="http://ollama.example:11434"\n'
        "FINNHUB_API_KEY=should-not-load\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    try:
        apply_missing_repo_dotenv(("OLLAMA_HOST",), path=env_file)
        assert os.environ["OLLAMA_HOST"] == "http://ollama.example:11434"
        assert "FINNHUB_API_KEY" not in os.environ
        monkeypatch.setenv("OLLAMA_HOST", "http://already-set:11434")
        apply_missing_repo_dotenv(("OLLAMA_HOST",), path=env_file)
        assert os.environ["OLLAMA_HOST"] == "http://already-set:11434"
    finally:
        os.environ.pop("OLLAMA_HOST", None)


def test_ollama_cli_reads_custom_dotenv_host(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """Host probes must honor a custom .env OLLAMA_HOST, not only docker0."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "OLLAMA_HOST=http://ollama.example:11434\n", encoding="utf-8"
    )
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setattr(
        "stock_checker.ollama_endpoint.repo_dotenv_path", lambda: env_file
    )
    seen: list[str] = []

    def fake_status(base: str, *, timeout: float = 2.0):
        seen.append(base)
        if base.rstrip("/") == "http://ollama.example:11434":
            return True, "ok"
        return False, "connect"

    monkeypatch.setattr(
        "stock_checker.ollama_endpoint.probe_base_url_status", fake_status
    )
    try:
        assert ollama_main() == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == "http://ollama.example:11434"
        assert seen[0] == "http://ollama.example:11434"
    finally:
        os.environ.pop("OLLAMA_HOST", None)


def test_host_scripts_resolve_ollama_cli() -> None:
    root = Path(__file__).resolve().parents[1]
    for name in (
        "healthcheck.sh",
        "watchdog.sh",
        "ensure_overnight_loops.sh",
        "run_ollama_autoresearch_once.sh",
        "run_clean_code_agent.sh",
    ):
        text = (root / "scripts" / name).read_text(encoding="utf-8")
        assert "python3 -m stock_checker.ollama_endpoint" in text
