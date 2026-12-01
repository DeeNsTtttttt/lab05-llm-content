"""Реестр NPC: персонажи читаются из `prompts/personas.md`, а не прописаны в коде.

Единственный источник правды важен для диалогов: имя и характер реплики должны приходить
из одного места, иначе демо и jailbreak-тесты начинают спорить, кто такой «Барт».
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PERSONAS_FILE = ROOT / "prompts" / "personas.md"

_ITEM = re.compile(r"^\s*\d+\.\s+\*\*(?P<name>[^*]+)\*\*\s*[—-]\s*(?P<description>.+)$")


@dataclass(frozen=True)
class NPC:
    name: str
    description: str

    def __str__(self) -> str:
        return f"{self.name} — {self.description}"


def load_personas(path: Path = PERSONAS_FILE) -> dict[str, NPC]:
    personas: dict[str, NPC] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _ITEM.match(line)
        if match:
            npc = NPC(name=match.group("name").strip(), description=match.group("description").strip())
            personas[npc.name] = npc
    if len(personas) < 3:
        raise ValueError(f"в {path.name} найдено {len(personas)} персонажа, по заданию нужно не меньше трёх")
    return personas


def names() -> list[str]:
    return list(load_personas())


def persona(key: str) -> NPC:
    """Найти персонажа по полному имени или по первому слову («Барт» → «Торговец Барт»)."""
    personas = load_personas()
    if key in personas:
        return personas[key]
    wanted = key.strip().lower()
    for npc in personas.values():
        if npc.name.lower() == wanted or wanted in (w.lower() for w in npc.name.split()):
            return npc
    raise KeyError(f"персонаж {key!r} не описан; есть: {', '.join(personas)}")
