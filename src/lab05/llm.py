"""Единый интерфейс к LLM: LM Studio / OpenAI / Anthropic / Ollama / оффлайн-заглушка.

Возвращает текст; JSON парсит вызывающая сторона (`generators.py`), потому что
требования к схеме и повторам относятся к генератору контента, а не к транспорту.

Провайдер и модель берутся из окружения (`.env`):

    LLM_PROVIDER=lmstudio|openai|anthropic|ollama|offline
    LLM_MODEL=...                      # имя модели для lmstudio/openai/anthropic
    LLM_BASE_URL=...                   # переопределяет адрес сервера
    OLLAMA_MODEL=...                   # имя модели для ollama

LM Studio поднимает OpenAI-совместимый сервер на http://localhost:1234/v1 и ключ
не проверяет, поэтому для него достаточно запущенного сервера и имени модели.
"""

from __future__ import annotations

import json
import os

from dotenv import load_dotenv

from .offline import offline_complete

load_dotenv()

DEFAULT_BASE_URLS = {
    "lmstudio": "http://localhost:1234/v1",
    "openai": "https://api.openai.com/v1",
}

KNOWN_PROVIDERS = (*DEFAULT_BASE_URLS, "anthropic", "ollama", "offline")


class LLMUnavailable(RuntimeError):
    """Сервер модели недоступен: подняты внятные «запустите сервер», а не трейбек requests."""


def provider() -> str:
    return os.getenv("LLM_PROVIDER", "lmstudio").strip().lower()


def model_name() -> str:
    name = os.getenv("LLM_MODEL", "").strip()
    if provider() == "offline":
        return "шаблонная заглушка (не модель)"
    if name:
        return name
    if provider() == "ollama":
        return os.getenv("OLLAMA_MODEL", "llama3")
    return "gpt-4o-mini"


def messages(system: str, user: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def complete(system: str, user: str, temperature: float = 0.8, max_tokens: int = 800) -> str:
    """Один запрос к модели. Бросает LLMUnavailable, если сервер не отвечает."""
    name = provider()
    if name == "offline":
        return offline_complete(system, user)
    if name in DEFAULT_BASE_URLS:
        effort = os.getenv("LLM_REASONING_EFFORT", "none" if name == "lmstudio" else "").strip()
        return _openai_compatible(name, system, user, temperature, max_tokens, effort)
    if name == "anthropic":
        return _anthropic(system, user, temperature, max_tokens)
    if name == "ollama":
        return _ollama(system, user, temperature, max_tokens)
    raise ValueError(f"неизвестный провайдер {name!r}; ждём один из {KNOWN_PROVIDERS}")


def _openai_compatible(name: str, system: str, user: str, temperature: float, max_tokens: int, effort: str = "") -> str:
    from openai import APIConnectionError, OpenAI

    api_key = os.getenv("OPENAI_API_KEY") or ("lm-studio" if name == "lmstudio" else "")
    if not api_key:
        raise LLMUnavailable("OPENAI_API_KEY пуст; для локального сервера поставьте LLM_PROVIDER=lmstudio")
    # Мыслительные модели (Qwen3 и собратья) сначала выводят «рассуждение» и на локальной машине
    # съедают им весь бюджет: ответ приходит пустой, а finish_reason=length. Поэтому запросы к
    # LM Studio по умолчанию идут с reasoning_effort=none; LLM_REASONING_EFFORT включает его
    # обратно (low/medium/high), а для внешних API переменная пуста — не все модели знают параметр.
    extra = {"reasoning_effort": effort} if effort else {}
    try:
        client = OpenAI(base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URLS[name], api_key=api_key)
        answer = client.chat.completions.create(
            model=model_name(),
            temperature=temperature,
            max_tokens=max_tokens,
            messages=messages(system, user),
            extra_body=extra,
        )
    except APIConnectionError as exc:
        hint = (
            f"LM Studio не отвечает на {os.getenv('LLM_BASE_URL') or DEFAULT_BASE_URLS['lmstudio']}. "
            "Запустите LM Studio → Developer → Start Server и загрузите модель."
            if name == "lmstudio"
            else "Нет связи с сервером OpenAI."
        )
        raise LLMUnavailable(hint) from exc
    return _text(answer.choices[0].message.content)


def _anthropic(system: str, user: str, temperature: float, max_tokens: int) -> str:
    import anthropic

    if not os.getenv("ANTHROPIC_API_KEY"):
        raise LLMUnavailable("ANTHROPIC_API_KEY не задан")
    answer = anthropic.Anthropic().messages.create(
        model=model_name(),
        max_tokens=max_tokens,
        temperature=temperature,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return _text(answer.content[0].text)


def _ollama(system: str, user: str, temperature: float, max_tokens: int) -> str:
    import requests

    url = os.getenv("LLM_BASE_URL") or "http://localhost:11434/api/chat"
    try:
        answer = requests.post(
            url,
            json={
                "model": model_name(),
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
                "messages": messages(system, user),
            },
            timeout=180,
        )
        answer.raise_for_status()
    except requests.RequestException as exc:
        raise LLMUnavailable(f"Ollama не отвечает на {url}: {exc}") from exc
    return _text(answer.json()["message"]["content"])


def _text(value: object) -> str:
    """Некоторые модели возвращают список блоков вместо строки."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(block.get("text", "") if isinstance(block, dict) else str(block) for block in value)
    if value is None:
        raise LLMUnavailable("модель вернула пустой ответ (content=None)")
    return json.dumps(value, ensure_ascii=False)
