"""make_analyzer must refuse bool/boolish invent as an LLM model tag."""

from __future__ import annotations

from stock_checker.ai_analyzer import make_analyzer
from stock_checker.trader_config import DEFAULT_AI_MODEL


def test_make_analyzer_refuses_bool_ctor_model(monkeypatch) -> None:
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_BACKEND", "ollama")
    a = make_analyzer(True)  # type: ignore[arg-type]
    assert a.model == DEFAULT_AI_MODEL
    a2 = make_analyzer(1)  # type: ignore[arg-type]
    assert a2.model == DEFAULT_AI_MODEL


def test_make_analyzer_refuses_boolish_env(monkeypatch) -> None:
    monkeypatch.setenv("LLM_BACKEND", "ollama")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("AI_MODEL", "True")
    a = make_analyzer(None)
    assert a.model == DEFAULT_AI_MODEL
    monkeypatch.setenv("AI_MODEL", "1")
    assert make_analyzer("").model == DEFAULT_AI_MODEL
    monkeypatch.setenv("AI_MODEL", "gemma4:latest")
    assert make_analyzer(None).model == "gemma4:latest"
    assert make_analyzer("qwen3.5:9b").model == "qwen3.5:9b"
