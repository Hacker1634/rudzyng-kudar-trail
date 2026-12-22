const letters = document.querySelector("#letters");
const play = document.querySelector("#play");

if (letters && play) {
    const buttons = Array.from(letters.querySelectorAll("[data-tile]"));
    const size = Number(letters.dataset.size);
    const length = Number(letters.dataset.length);
    const feedback = document.querySelector("#feedback");
    const clue = document.querySelector("#clue-title");
    const meta = document.querySelector("#clue-meta");
    const next = document.querySelector("#next");
    let busy = false;

    function finishWord(word) {
        meta.textContent = clue.textContent;
        clue.textContent = word;
        clue.lang = "os";
        document.querySelector("#clue-label").textContent = "Слово найдено";
        document.querySelector(".segments .current")?.classList.replace("current", "done");
        for (const button of buttons) {
            button.disabled = true;
        }
        document.querySelector("#hint").hidden = true;
        document.querySelector("#reveal").hidden = true;
        feedback.textContent = "Слово найдено!";
        feedback.classList.add("correct");
        next.hidden = false;
        next.focus();
    }

    play.addEventListener("submit", async event => {
        const button = event.submitter;
        if (busy) {
            event.preventDefault();
            return;
        }
        if (!button?.matches("[data-tile]")) {
            return;
        }
        event.preventDefault();
        if (button.classList.contains("found")) {
            return;
        }
        busy = true;
        const payload = new FormData(play);
        payload.set("tile", button.value);
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 8000);
        try {
            const response = await fetch(play.getAttribute("action"), {
                method: "POST",
                body: payload,
                headers: {Accept: "application/json"},
                signal: controller.signal,
            });
            if (response.status === 409) {
                window.location.reload();
                return;
            }
            if (!response.ok) {
                throw new Error("Letter request failed");
            }
            const result = await response.json();
            for (const input of document.querySelectorAll('input[name="revision"]')) {
                input.value = result.revision;
            }
            letters.querySelector(".wrong-tile")?.classList.remove("wrong-tile");
            feedback.classList.toggle("wrong", result.wrong);
            if (result.wrong) {
                button.classList.add("wrong-tile");
                feedback.textContent = "Эта буква не подходит. Попробуй другую.";
                return;
            }
            button.classList.add("found");
            button.setAttribute("aria-pressed", "true");
            meta.textContent = `${result.found} из ${length} букв`;
            feedback.textContent = "Верно. Выбери следующую букву.";
            if (result.word) {
                finishWord(result.word);
            }
        } catch {
            feedback.classList.add("wrong");
            feedback.textContent = "Не удалось проверить букву. Попробуй ещё раз.";
        } finally {
            clearTimeout(timeout);
            busy = false;
        }
    });

    letters.addEventListener("focusin", event => {
        const button = event.target.closest("[data-tile]");
        if (button) {
            letters.querySelector('[tabindex="0"]')?.setAttribute("tabindex", "-1");
            button.tabIndex = 0;
        }
    });

    letters.addEventListener("keydown", event => {
        const tile = event.target.closest("[data-tile]");
        if (!tile) {
            return;
        }
        const index = Number(tile.dataset.tile);
        const steps = {
            ArrowUp: index >= size ? -size : 0,
            ArrowDown: index < buttons.length - size ? size : 0,
            ArrowLeft: index % size ? -1 : 0,
            ArrowRight: index % size < size - 1 ? 1 : 0,
        };
        if (Object.hasOwn(steps, event.key)) {
            event.preventDefault();
            buttons[index + steps[event.key]].focus();
        }
    });
}
