"""Демо ЛР 5: квесты, предметы и диалог с NPC через те же генераторы, что и корпус.

Запуск: `streamlit run app/streamlit_app.py`. Провайдер берётся из `.env`; без модели
поставьте LLM_PROVIDER=offline — демо откроется и покажет работу схемы и повторов.
"""

import streamlit as st

from lab05.generators import FAILURES, STATS, gen_item, gen_quest, npc_reply
from lab05.llm import model_name, provider
from lab05.personas import load_personas

st.title("ЛР 5 — генерация контента через LLM")
st.caption(f"Провайдер: `{provider()}` · модель: `{model_name()}`")

tab_quest, tab_item, tab_dialog = st.tabs(["Квест", "Предмет", "Диалог"])

with tab_quest:
    setting = st.text_input("Сеттинг", "тёмное фэнтези, портовый город", key="setting")
    if st.button("Сгенерировать квест", key="quest"):
        try:
            st.json(gen_quest(setting).model_dump())
        except (RuntimeError, ValueError) as exc:
            st.error(str(exc))

with tab_item:
    level = st.slider("Уровень игрока", 1, 20, 5)
    if st.button("Сгенерировать предмет", key="item"):
        try:
            st.json(gen_item(setting, level).model_dump())
        except (RuntimeError, ValueError) as exc:
            st.error(str(exc))

with tab_dialog:
    personas = load_personas()
    npc_name = st.selectbox("NPC", list(personas))
    # История разговора хранится отдельно на каждого персонажа: иначе Ирма продолжает
    # реплику Барта, и «диалог с тремя NPC» превращается в один общий тред.
    histories = st.session_state.setdefault("histories", {name: [] for name in personas})
    for line in histories[npc_name]:
        st.chat_message("user" if line["role"] == "player" else "assistant").write(line["text"])
    if reply := st.chat_input("Реплика игрока"):
        try:
            turn = npc_reply(personas[npc_name], histories[npc_name], reply)
        except (RuntimeError, ValueError) as exc:
            st.error(str(exc))
        else:
            histories[npc_name].append({"role": "player", "text": reply})
            histories[npc_name].append({"role": npc_name, "text": turn.text})
            # Реплику игрока показываем сразу: без этого в текущем прогоне виден только ответ NPC,
            # а своя реплика появится лишь на следующем перерисовывании страницы.
            with st.chat_message("user"):
                st.write(reply)
            with st.chat_message("assistant"):
                st.write(turn.text)
                st.caption(f"{turn.npc} · эмоция: {turn.emotion}")
                for option in turn.options:
                    st.button(option, key=f"opt-{len(histories[npc_name])}-{option}")

st.sidebar.subheader("Контроль качества")
# Счётчики живут в модуле процесса сервера, то есть считаются с запуска streamlit, а не с
# момента открытия вкладки. Подпись должна говорить правду, иначе 8/8 выглядит как «всё с первой
# попытки», хотя часть запросов была из предыдущей вкладки.
st.sidebar.caption("Счётчики — с запуска сервера, по всем вкладкам и браузерам.")
st.sidebar.metric("Валидных JSON", f"{STATS['valid']}/{STATS['calls']}")
st.sidebar.metric("С первой попытки", f"{STATS['first_try']}/{STATS['calls']}")
if FAILURES:
    st.sidebar.warning(f"Невалидных ответов: {len(FAILURES)}")
    with st.sidebar.expander("Что вернула модель"):
        st.json(FAILURES[-3:])
