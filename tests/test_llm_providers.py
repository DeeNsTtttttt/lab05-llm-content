"""Клиент LLM: выбор провайдера и параметры, без которых локальная модель молчит."""

import pytest

from lab05 import llm


@pytest.fixture
def recorded(monkeypatch):
    """Заменить сетевой вызов на запись параметров."""
    seen = {}

    def fake(name, system, user, temperature, max_tokens, effort=""):
        seen["provider"] = name
        seen["effort"] = effort
        return '{"ok": 1}'

    monkeypatch.setattr(llm, "_openai_compatible", fake)
    return seen


def test_lmstudio_requests_without_reasoning(recorded, monkeypatch):
    """Локальная мыслительная модель отдаёт пустой ответ: рассуждение съедает бюджет токенов."""
    monkeypatch.setenv("LLM_PROVIDER", "lmstudio")
    llm.complete("система", "вопрос")

    assert recorded["effort"] == "none", "для LM Studio рассуждение по умолчанию выключено"


def test_external_api_gets_no_private_parameter(recorded, monkeypatch):
    """gpt-4o про reasoning_effort ничего не знает: такой параметр сломает запрос."""
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    llm.complete("система", "вопрос")

    assert recorded["effort"] == ""


def test_reasoning_can_be_switched_back_on(recorded, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "lmstudio")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")
    llm.complete("система", "вопрос")

    assert recorded["effort"] == "low"


def test_unreachable_server_says_what_to_start(monkeypatch):
    """Ошибка подключения должна говорить «запустите сервер», а не показывать трейбек requests."""

    def boom(*args, **kwargs):
        raise llm.LLMUnavailable("LM Studio не отвечает")

    monkeypatch.setenv("LLM_PROVIDER", "lmstudio")
    monkeypatch.setattr(llm, "_openai_compatible", boom)

    with pytest.raises(llm.LLMUnavailable, match="LM Studio не отвечает"):
        llm.complete("система", "вопрос")
