"""Сборка корпуса ЛР 5: квесты, предметы, диалоги + таблица качества.

Запуск: `python -m lab05.make_corpus --quests 10 --items 20`.

CLI живёт отдельным модулем намеренно. Если оставить `if __name__ == "__main__"` внутри
`generators.py`, то запуск `python -m lab05.generators` исполняет файл как `__main__`, а
`dialogue.py` импортирует `lab05.generators` вторым экземпляром. Счётчики валидности при
этом расходятся: квесты и предметы пишутся в один STATS, реплики NPC — в другой, и таблица
качества показывает 30 вызовов вместо 39.
"""

import argparse

from .generators import FAILURES, OUT, build_corpus, quality_table


def main() -> None:
    parser = argparse.ArgumentParser(description="Собрать корпус ЛР 5: квесты, предметы, диалоги")
    parser.add_argument("--quests", type=int, default=10)
    parser.add_argument("--items", type=int, default=20)
    parser.add_argument("--setting", default="тёмное фэнтези, портовый город")
    parser.add_argument("--replies", type=int, default=3, help="реплик игрока на каждого NPC")
    args = parser.parse_args()

    report = build_corpus(args.setting, args.quests, args.items, dialogue_replies=args.replies)
    print(quality_table(report))
    print(f"\nкорпус: {OUT / 'quests.json'}, {OUT / 'items.json'}, {OUT / 'dialogues.json'}")
    print(f"невалидные ответы модели: {len(FAILURES)} → {OUT / 'failures.json'}")


if __name__ == "__main__":
    main()
