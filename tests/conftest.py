"""Общие фикстуры: счётчики генераторов — глобальное состояние, его надо обнулять между тестами."""

import pytest

from lab05 import generators


@pytest.fixture(autouse=True)
def reset_stats():
    generators.STATS.update(calls=0, valid=0, first_try=0, retries=0, failures=0)
    generators.BY_GENERATOR.clear()
    generators.FAILURES.clear()
    yield


class FakeLLM:
    """Подставная модель: отдаёт заранее подготовленные ответы по порядку и помнит запросы."""

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.prompts: list[str] = []

    def __call__(self, system: str, user: str, temperature: float = 0.8, max_tokens: int = 800) -> str:
        self.prompts.append(user)
        if not self.answers:
            raise AssertionError("модель вызвана чаще, чем было заготовлено ответов")
        return self.answers.pop(0)
