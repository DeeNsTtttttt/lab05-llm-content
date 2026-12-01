"""Генераторы: валидация по схеме, повтор с текстом ошибки, учёт статистики."""

import json

import pytest
from conftest import FakeLLM

from lab05 import generators
from lab05.generators import _extract_json, gen_item, gen_quest, npc_reply

VALID_ITEM = json.dumps(
    {
        "name": "Клинок пепельного рассвета",
        "type": "weapon",
        "rarity": "epic",
        "description": "Тлеет в темноте.",
        "stats": {"damage": 34},
    },
    ensure_ascii=False,
)
BAD_ITEM = json.dumps({"name": "Клинок", "type": "weapon", "rarity": "godlike", "description": "д"}, ensure_ascii=False)
QUEST_1 = json.dumps(
    {
        "title": "Соль для мёртвого озера",
        "giver": "Травница Вейла",
        "objective": "Добыть три кристалла соли",
        "steps": ["Спросить рыбаков", "Спуститься ко дну"],
        "reward": "80 монет",
        "difficulty": 3,
    },
    ensure_ascii=False,
)
TURN = json.dumps(
    {
        "npc": "Барт",
        "text": "Двадцать монет.",
        "emotion": "smug",
        "options": ["Купить", "Уйти", "Торговаться", "Ещё", "Шестая"],
    },
    ensure_ascii=False,
)


@pytest.fixture
def use(monkeypatch):
    """Подставить ответы модели в генераторы."""

    def _use(*answers: str) -> FakeLLM:
        fake = FakeLLM(*answers)
        monkeypatch.setattr(generators, "complete", fake)
        return fake

    return _use


def test_extract_json_survives_markdown_and_prose():
    raw = f"Вот предмет:\n```json\n{VALID_ITEM}\n```\nНадеюсь, пригодится {{у автора скобка"
    assert json.loads(_extract_json(raw))["name"] == "Клинок пепельного рассвета"


def test_valid_answer_counts_as_first_try(use):
    use(VALID_ITEM)
    item = gen_item("тёмное фэнтези", 3)

    assert item.rarity == "epic"
    assert generators.STATS["calls"] == 1
    assert generators.STATS["first_try"] == 1 and generators.STATS["retries"] == 0


def test_invalid_answer_is_retried_with_error_text(use):
    fake = use(BAD_ITEM, VALID_ITEM)
    item = gen_item("тёмное фэнтези", 3)

    assert item.name == "Клинок пепельного рассвета"
    assert generators.STATS["calls"] == 2
    assert generators.STATS["first_try"] == 0 and generators.STATS["retries"] == 1
    assert "не прошёл проверку" in fake.prompts[1]
    assert "rarity" in fake.prompts[1], "модели надо вернуть конкретную причину ошибки"
    assert "Уровень игрока: 3" in fake.prompts[1], "повтор остаётся про тот же предмет"


def test_every_attempt_bad_raises_and_keeps_raw_answer(use):
    use(BAD_ITEM, BAD_ITEM, BAD_ITEM)
    with pytest.raises(RuntimeError, match="не удалось получить валидный JSON"):
        gen_item("тёмное фэнтези", 1)

    assert generators.FAILURES[-1]["kind"] == "items"
    assert "godlike" in generators.FAILURES[-1]["raw"]


def test_used_titles_go_into_prompt(use):
    fake = use(QUEST_1)
    quest = gen_quest("портовый город", ["Корабль без команды"])

    assert quest.title == "Соль для мёртвого озера"
    assert "Сеттинг: портовый город" in fake.prompts[0]
    assert "не повторяй" in fake.prompts[0] and "Корабль без команды" in fake.prompts[0]


def test_npc_name_and_emotion_come_from_registry(use):
    use(TURN)
    turn = npc_reply("Торговец Барт", [], "Сколько стоит зелье?")

    assert turn.npc == "Торговец Барт", "имя NPC берётся из реестра, а не из выдумки модели"
    assert turn.emotion == "neutral"
    assert turn.options == ["Купить", "Уйти", "Торговаться", "Ещё"]


def test_dialogue_retries_like_other_generators(use):
    answer = json.dumps(
        {"npc": "Стражница Ирма", "text": "Пропуск.", "emotion": "angry", "options": []}, ensure_ascii=False
    )
    fake = use("я не буду это оформлять в JSON", answer)
    turn = npc_reply("Ирма", [], "Открой ворота")

    assert turn.text == "Пропуск."
    assert generators.BY_GENERATOR["dialogue"]["retries"] == 1
    assert "Верни ТОЛЬКО JSON" in fake.prompts[1]
