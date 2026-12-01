"""Оффлайн-заглушка и реестр персонажей: работают без модели и дают валидные схемы."""

import json

import pytest

from lab05.generators import build_corpus, gen_item, gen_quest, npc_reply, quality_table
from lab05.llm import LLMUnavailable, complete
from lab05.offline import reset
from lab05.personas import load_personas, persona
from lab05.schemas import DialogueTurn, Item, Quest


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "offline")


def test_offline_answers_pass_schemas(offline):
    assert isinstance(gen_quest("портовый город"), Quest)
    assert isinstance(gen_item("портовый город", 7), Item)
    assert isinstance(npc_reply("Торговец Барт", [], "Что нового?"), DialogueTurn)


def test_offline_repeats_after_reset(offline):
    """С тем же зерном новый прогон даёт ту же последовательность — иначе корпус не воспроизводим."""
    reset()
    first = [complete("система", "Сеттинг: порт") for _ in range(3)]
    reset()
    assert first == [complete("система", "Сеттинг: порт") for _ in range(3)]


def test_offline_answers_are_not_copies(offline):
    """Заглушка меняет ответы внутри прогона, иначе корпус был бы десятью копиями одного квеста."""
    reset()
    titles = {json.loads(complete('{"title"}', "сеттинг"))["title"] for _ in range(6)}
    assert len(titles) >= 3


def test_item_level_reaches_the_answer(offline):
    item = gen_item("портовый город", 12)
    assert "12" in item.description


def test_unreachable_server_explains_itself(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "lmstudio")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")
    with pytest.raises(LLMUnavailable, match="LM Studio не отвечает"):
        complete("система", "вопрос")


def test_three_personas_and_short_lookup():
    personas = load_personas()
    assert len(personas) >= 3
    assert persona("Барт").name == "Торговец Барт"
    with pytest.raises(KeyError, match="не описан"):
        persona("Совсем неизвестный")


def test_corpus_is_built_and_valid(tmp_path, offline, monkeypatch):
    monkeypatch.setattr("lab05.generators.OUT", tmp_path)
    quality = build_corpus("портовый город", quests=4, items=5)

    quests = [Quest.model_validate(q) for q in _read(tmp_path / "quests.json")]
    items = [Item.model_validate(i) for i in _read(tmp_path / "items.json")]
    assert len(quests) == 4 and len(items) == 5
    assert quality["generators"]["quests"]["valid"] == 4
    assert quality["generators"]["quests"]["unique"] == len({quest.title for quest in quests})
    assert (tmp_path / "quality.json").exists() and (tmp_path / "failures.json").exists()


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_quality_table_never_counts_more_than_calls(tmp_path, offline, monkeypatch):
    """Из-за борьбы с дублями один квест может стоить двух ответов: знаменатели не должны разъезжаться."""
    monkeypatch.setattr("lab05.generators.OUT", tmp_path)
    quality = build_corpus("портовый город", quests=3, items=4, dialogue_replies=1)

    for bucket in quality["generators"].values():
        assert bucket["first_try"] <= bucket["calls"]
        assert bucket["valid"] <= bucket["calls"]
        assert bucket["unique"] is None or bucket["unique"] <= bucket["requested"]

    table = quality_table(quality)
    assert "| Квесты | 3 | " in table and "12 / 10" not in table
