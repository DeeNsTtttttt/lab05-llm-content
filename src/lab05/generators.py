"""Генераторы контента: схема + валидация + повтор при невалидном JSON.

Правило, из которого растёт вся лабораторная: игре нужен строгий формат, а модель
возвращает «почти JSON». Поэтому каждый вызов заканчивается либо объектом схемы, либо
ошибкой, а неудачные ответы сохраняются в `data/out/failures.json` — по ним правят промпт.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from .llm import complete, model_name, provider
from .personas import NPC, persona
from .schemas import DialogueTurn, Item, Quest

ROOT = Path(__file__).resolve().parents[2]
PROMPTS, OUT = ROOT / "prompts", ROOT / "data" / "out"
OUT.mkdir(parents=True, exist_ok=True)

EMOTIONS = ("neutral", "happy", "angry", "afraid", "sad")

# Реплики игрока для короткой сцены с каждым NPC: хватает проверить схему и характер ответа.
DIALOGUE_SEEDS = [
    "Что нового в порту?",
    "Помоги делом, а не словами.",
    "Слишком дорого, я найду дешевле.",
    "Уходи, мне нечего тебе дать.",
]

# Сводка по вызовам: её показывает демо в сайдбаре и из неё печатают таблицу качества.
STATS: dict[str, Any] = {"calls": 0, "valid": 0, "first_try": 0, "retries": 0, "failures": 0}
BY_GENERATOR: dict[str, dict[str, int]] = {}
FAILURES: list[dict[str, str]] = []


def _extract_json(text: str) -> str:
    """Вынуть JSON из ответа модели: она любит обернуть его в ```json ... ``` или дописать пояснение.

    Берём первый сбалансированный блок `{...}`, а не жадный `\\{.*\\}`: иначе пояснение
    вида «Вот предмет: {...} Надеюсь, понравится {» утаскивает в JSON мусор с конца.
    """
    cleaned = re.sub(r"```(?:json)?", "", text)
    start = cleaned.find("{")
    if start < 0:
        return text
    depth = 0
    for index in range(start, len(cleaned)):
        if cleaned[index] == "{":
            depth += 1
        elif cleaned[index] == "}":
            depth -= 1
            if depth == 0:
                return cleaned[start : index + 1]
    return cleaned[start:]


def _ask(schema: type[BaseModel], system: str, user: str, kind: str, retries: int = 3) -> BaseModel:
    """Попытка → ошибка валидации → та же просьба с текстом ошибки → повтор."""
    bucket = BY_GENERATOR.setdefault(kind, {"calls": 0, "valid": 0, "first_try": 0, "retries": 0})
    question, last_error, raw = user, None, ""
    for attempt in range(retries):
        STATS["calls"] += 1
        bucket["calls"] += 1
        raw = complete(system, question)
        try:
            obj = schema.model_validate_json(_extract_json(raw))
        except (ValidationError, ValueError) as exc:
            last_error = exc
            FAILURES.append(
                {
                    "kind": kind,
                    "attempt": str(attempt + 1),
                    "prompt": question,
                    "raw": raw[:900],
                    "error": str(exc)[:500],
                }
            )
            STATS["failures"] += 1
            question = f"{user}\n\nПредыдущий ответ не прошёл проверку: {exc}. Верни ТОЛЬКО JSON по схеме."
            continue
        if attempt == 0:
            STATS["first_try"] += 1
            bucket["first_try"] += 1
        else:
            STATS["retries"] += 1
            bucket["retries"] += 1
        STATS["valid"] += 1
        bucket["valid"] += 1
        return obj
    FAILURES.append(
        {
            "kind": kind,
            "attempt": "после повторов",
            "prompt": user,
            "raw": raw[:900],
            "error": str(last_error)[:500],
        }
    )
    raise RuntimeError(f"{kind}: не удалось получить валидный JSON за {retries} попытки ({last_error})")


def generate(schema: type[BaseModel], prompt_file: str, user: str, retries: int = 3, kind: str = "other") -> BaseModel:
    """Публичная точка входа шаблона: промпт из prompts/, пользовательский вопрос, схема."""
    return _ask(schema, (PROMPTS / prompt_file).read_text(encoding="utf-8"), user, kind, retries)


def _avoid(used: tuple[str, ...] | list[str]) -> str:
    if not used:
        return ""
    return "\n\nУже есть такие названия, не повторяй их и сюжеты: " + "; ".join(used[-12:])


def gen_quest(setting: str, avoid: tuple[str, ...] | list[str] = ()) -> Quest:
    user = f"Сеттинг: {setting}" + _avoid(avoid)
    return _ask(Quest, (PROMPTS / "quest.md").read_text(encoding="utf-8"), user, "quests")


def gen_item(setting: str, level: int, avoid: tuple[str, ...] | list[str] = ()) -> Item:
    user = f"Сеттинг: {setting}. Уровень игрока: {level}" + _avoid(avoid)
    return _ask(Item, (PROMPTS / "item.md").read_text(encoding="utf-8"), user, "items")


def npc_reply(npc: str | NPC, history: list[dict], player_text: str, retries: int = 3) -> DialogueTurn:
    """Реплика NPC. Диалог тоже проходит через схему и повторы, а не падает на первом мусоре."""
    npc = persona(npc) if isinstance(npc, str) else npc
    system = (PROMPTS / "npc_dialogue.md").read_text(encoding="utf-8").replace("{persona}", npc.description)
    hist = "\n".join(f"{h['role']}: {h['text']}" for h in history[-6:])
    turn = _ask(
        DialogueTurn,
        system,
        f"Персонаж: {npc.name}.\nИстория:\n{hist}\nИгрок: {player_text}",
        "dialogue",
        retries,
    )
    # Модель часто переиначивает имя NPC («Барт» вместо «Торговец Барт») — это не содержание,
    # поэтому имя закрепляем за реестром, а не просим модель переписать ответ.
    if turn.npc != npc.name:
        turn = turn.model_copy(update={"npc": npc.name})
    if turn.emotion not in EMOTIONS:
        return turn.model_copy(update={"emotion": "neutral"})
    return turn


def _write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _unique(ask, key: str, used: list[str], attempts: int = 3) -> dict:
    """Достать объект с неповторяющимся названием.

    Модель охотно выдаёт два «Пепельных клинка» подряд, а корпус с дублями нельзя отдать
    игре. Повтор просьбы идёт с уже занятыми именами; если и после повторов дубль —
    оставляем его, но он попадёт в колонку «уникальных названий» в таблице качества.
    """
    for _ in range(attempts):
        obj = ask().model_dump()
        if obj[key] not in used:
            used.append(obj[key])
            return obj
    return obj


def build_corpus(setting: str, quests: int, items: int, dialogue_replies: int = 3) -> dict:
    """Корпус с контролем повторов: уже придуманные названия возвращаются в подсказку модели."""
    from .dialogue import Dialogue  # локально: демо и генератор корпуса — разные сценарии
    from .personas import load_personas

    payload_quests: list[dict] = []
    used_titles: list[str] = []
    for _ in range(quests):
        payload_quests.append(_unique(lambda: gen_quest(setting, used_titles), "title", used_titles))

    payload_items: list[dict] = []
    used_names: list[str] = []
    for level in range(1, items + 1):
        payload_items.append(_unique(lambda level=level: gen_item(setting, level, used_names), "name", used_names))

    conversations = []
    for npc in load_personas().values():
        talk = Dialogue(npc)
        for line in DIALOGUE_SEEDS[:dialogue_replies]:
            talk.say(line)
        conversations.append({"npc": npc.name, "lines": talk.transcript})

    quality = {
        "provider": provider(),
        "model": model_name(),
        "setting": setting,
        "generators": {
            "quests": _bucket("quests", quests, len(payload_quests), len({quest["title"] for quest in payload_quests})),
            "items": _bucket("items", items, len(payload_items), len({item["name"] for item in payload_items})),
            "dialogue": _bucket("dialogue", len(conversations) * dialogue_replies, len(conversations), None),
        },
        "stats": dict(STATS),
    }
    _write(OUT / "quests.json", payload_quests)
    _write(OUT / "items.json", payload_items)
    _write(OUT / "dialogues.json", conversations)
    _write(OUT / "quality.json", quality)
    _write(OUT / "failures.json", FAILURES)
    return quality


def _bucket(kind: str, requested: int, artifacts: int, unique: int | None) -> dict:
    """Метрики генератора: артефактов просили, моделей отвечали, валидных получили, уникальных осталось."""
    calls = BY_GENERATOR.get(kind, {})
    return {
        "requested": requested,
        "artifacts": artifacts,
        "calls": calls.get("calls", 0),
        "first_try": calls.get("first_try", 0),
        "retries": calls.get("retries", 0),
        "valid": calls.get("valid", 0),
        "unique": unique,
    }


def _ratio(part: int, whole: int) -> str:
    return f"{part} / {whole}" if whole else "—"


def quality_table(quality: dict) -> str:
    """Таблица качества. Артефакты и вызовы модели — разные счётчики: из-за борьбы с дублями
    один квест может стоить двух ответов, и в одной колонке их смешивать нельзя.
    """
    lines = [
        "| Генератор | Артефактов | Ответов модели | Валидных с 1-й попытки | После повторов | Уникальных названий |",
        "|---|---|---|---|---|---|",
    ]
    titles = {"quests": "Квесты", "items": "Предметы", "dialogue": "Диалоги"}
    for kind, bucket in quality["generators"].items():
        calls = bucket["calls"]
        unique = "—" if bucket["unique"] is None else _ratio(bucket["unique"], bucket["requested"])
        lines.append(
            f"| {titles.get(kind, kind)} | {bucket['requested']} | {calls} "
            f"| {_ratio(bucket['first_try'], calls)} | {_ratio(bucket['valid'], calls)} | {unique} |"
        )
    lines.append("")
    lines.append(f"Провайдер: `{provider()}`, модель: `{model_name()}`, ответы модели с ошибками: {len(FAILURES)}.")
    return "\n".join(lines)
