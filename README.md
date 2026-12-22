# Кударская тропа

Найди кударское слово в сетке по русскому переводу. Нажимай буквы по порядку. Если застрял, можно открыть слово и продолжить. В игре три миссии и 24 раунда.

![Игровое поле «Кударской тропы»](screenshot.jpg)

Слова и разговорные формы сверены по [исследованию джавского говора](https://phsreda.com/e-articles/119/Action119-74336.pdf), [«Топонимии Южной Осетии»](https://djvu.online/file/QytHzhOwSLyxt) и [работе о лексике Южной Осетии](https://www.academia.edu/179139306/On_Criss_crossing_Isoglosses_in_the_Vocabulary_and_Toponymy_of_South_Ossetia).

Для «Рудзынга» предусмотрены Flask-приложения `server.py` и `edit.py`. Ключ разработчика задаётся через `RUDZYNG_API_KEY`, общая база через `RUDZYNG_DATABASE`, список ID учителей через `RUDZYNG_EDITOR_TEACHER_IDS`.
