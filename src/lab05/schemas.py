"""Схемы контента: то, что игра готова прочитать.

Двиок не разбирает «почти JSON», поэтому пределы полей — часть контракта, а не украшение.
Единственное послабление модели сделано в `DialogueTurn.options`: пять кнопок вместо четырёх
не стоят лишнего запроса к модели, лишнее просто отрезается.
"""

from pydantic import BaseModel, Field, model_validator


class Quest(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    giver: str
    objective: str
    steps: list[str] = Field(min_length=2, max_length=6)
    reward: str
    difficulty: int = Field(ge=1, le=5)


class Item(BaseModel):
    name: str
    type: str = Field(pattern="^(weapon|armor|consumable|quest)$")
    rarity: str = Field(pattern="^(common|rare|epic|legendary)$")
    description: str = Field(max_length=300)
    stats: dict[str, int] = {}


class DialogueTurn(BaseModel):
    npc: str
    text: str
    emotion: str = "neutral"
    options: list[str] = Field(default_factory=list, max_length=4)

    @model_validator(mode="before")
    @classmethod
    def _trim_extra_options(cls, value):
        """Модель часто даёт пять вариантов ответа: это косметика, а не поломанный контент."""
        if isinstance(value, dict) and isinstance(value.get("options"), list):
            value = {**value, "options": value["options"][:4]}
        return value
