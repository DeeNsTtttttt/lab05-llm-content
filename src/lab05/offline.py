"""Детерминированная заглушка LLM (`LLM_PROVIDER=offline`).

Это НЕ модель и не «искусственный интеллект»: функция собирает JSON из шаблонов по
ключам, которые генератор потребовал в системном промпте. Нужна она для двух вещей:

* тесты и CI не зависят от запущенной модели и расхода токенов;
* демо (`streamlit run app/streamlit_app.py`) открывается и на машине без модели.

Случайность — из `random.Random` с фиксированным зерном: ответы внутри прогона разные
(корпус не превращается в десять копий одного квеста), но новый процесс с тем же зерном
повторяет ту же последовательность. Корпус для отчёта снят на реальной модели
(`LLM_PROVIDER=lmstudio`), а не на заглушке — иначе таблица качества была бы про шаблоны.
"""

from __future__ import annotations

import json
import os
import random
import re

SEED = int(os.getenv("LAB05_OFFLINE_SEED", "7"))
_rng = random.Random(SEED)

_GIVERS = ["Травница Вейла", "Стражница Ирма", "Старик Йор", "Кормчий Дано", "Сборщица податей"]
_OBJECTIVES = [
    "Добыть три кристалла соли со дна пересохшего озера",
    "Выяснить, чей корабль пришёл в порт без команды",
    "Вернуть хозяйке украденный медальон",
    "Очистить старый маяк от солевых крабов",
    "Найти пропавшего фонарщика",
]
_STEPS = [
    "Расспросить рыбаков у причала",
    "Осмотреть старый маяк",
    "Спуститься в приливной грот",
    "Отыскать хозяйку лавки до закрытия",
    "Перебрать записи в таможне",
    "Отбить груз у контрабандистов",
]
_REWARDS = [
    "80 монет и зелье ночного зрения",
    "медальон хозяйки и 40 монет",
    "долг кормчего",
    "сундук с сухарями и плащ",
]
_ADJECTIVES = ["Пепельный", "Соляной", "Приливный", "Фонарный", "Крючный", "Окалиновый"]
_NOUNS = ["фонарь", "крюк", "маяк", "медальон", "сундук", "клинок"]
_TYPES = ["weapon", "armor", "consumable", "quest"]
_RARITIES = ["common", "rare", "epic", "legendary"]
_EMOTIONS = ["neutral", "happy", "angry", "afraid", "sad"]
_LINES = [
    "Зелье лечения? Двадцать монет, и ни монетой меньше.",
    "Проходи, не задерживайся у прилавка, товар не любит любопытных.",
    "Я такой вопрос уже слышал. Ответ тот же: сначала монета.",
    "Хочешь правды — спроси при свидетелях, там и поверю.",
    "Не для чужих ушей. Но за два серебряка — почему бы и нет.",
]


def reset() -> None:
    """Вернуть заглушку к началу последовательности — нужно тестам повторимости."""
    _rng.seed(SEED)


def _pick(bank: list[str]) -> str:
    return bank[_rng.randrange(len(bank))]


def _level(user: str) -> int:
    match = re.search(r"(\d+)", user)
    return int(match.group(1)) if match else 1


def _persona_name(system: str) -> str:
    match = re.search(r"\*\*(.+?)\*\*", system)
    return match.group(1).strip() if match else "Неизвестный NPC"


def offline_complete(system: str, user: str) -> str:
    if '"npc"' in system:
        payload = {
            "npc": _persona_name(system),
            "text": _pick(_LINES),
            "emotion": _pick(_EMOTIONS),
            "options": ["Спросить о деле", "Поторговаться", "Спросить про слухи", "Уйти"],
        }
    elif '"rarity"' in system:
        level = _level(user)
        payload = {
            "name": f"{_pick(_ADJECTIVES)} {_pick(_NOUNS)}",
            "type": _pick(_TYPES),
            "rarity": _pick(_RARITIES),
            "description": f"Предмет уровня {level} из порта: пахнет солью и дёгтем, рукоять отполирована ладонью.",
            "stats": {"damage": 6 + level, "defense": level // 2},
        }
    else:
        payload = {
            "title": f"{_pick(_ADJECTIVES)} {_pick(_NOUNS)}",
            "giver": _pick(_GIVERS),
            "objective": _pick(_OBJECTIVES),
            "steps": _rng.sample(_STEPS, 3),
            "reward": _pick(_REWARDS),
            "difficulty": _rng.randint(1, 5),
        }
    return json.dumps(payload, ensure_ascii=False)
