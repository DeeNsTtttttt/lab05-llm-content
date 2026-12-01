"""Диалог с NPC: история реплик + ответы схемы из generators.npc_reply."""

from __future__ import annotations

from dataclasses import dataclass, field

from .generators import npc_reply
from .personas import NPC, persona
from .schemas import DialogueTurn

# Реплика живёт в контексте последних реплик: длинная история уводит маленькую модель
# в повторения, а нам нужен предсказуемый ответ на последнюю реплику игрока.
CONTEXT_TURNS = 6


@dataclass
class Dialogue:
    """Сессия разговора с одним персонажем."""

    npc: NPC
    history: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if isinstance(self.npc, str):
            self.npc = persona(self.npc)

    @property
    def transcript(self) -> list[str]:
        return [f"{h['role']}: {h['text']}" for h in self.history]

    def say(self, player_text: str) -> DialogueTurn:
        turn = npc_reply(self.npc, self.history[-CONTEXT_TURNS * 2 :], player_text)
        self.history.append({"role": "player", "text": player_text})
        self.history.append({"role": self.npc.name, "text": turn.text})
        return turn
