"""Offline tests for Ollama endpoint probe order (no network)."""

from __future__ import annotations

from stock_checker.ollama_endpoint import candidate_base_urls, resolve_base_url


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


def test_candidate_base_urls_refuse_bool_invent() -> None:
    urls = candidate_base_urls(
        env_host=True,
        loopback="http://127.0.0.1:11434",
        docker0=False,
    )
    assert urls == ["http://127.0.0.1:11434"]


def test_resolve_base_url_uses_first_reachable(monkeypatch) -> None:
    seen: list[str] = []

    def fake_probe(base: str, *, timeout: float = 2.0) -> bool:
        seen.append(base)
        return base.endswith("172.17.0.1:11434")

    monkeypatch.setattr(
        "stock_checker.ollama_endpoint.probe_base_url", fake_probe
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
        "stock_checker.ollama_endpoint.probe_base_url",
        lambda *_a, **_k: False,
    )
    assert resolve_base_url() is None
