const letters = document.querySelector("#letters");
const input = document.querySelector("#ends");

if (letters && input) {
    const buttons = Array.from(letters.querySelectorAll("[data-tile]"));
    const size = Number(letters.dataset.size);
    const expected = Number(letters.dataset.length);
    const hint = letters.dataset.hint === undefined ? null : Number(letters.dataset.hint);
    const check = document.querySelector("#check");
    const feedback = document.querySelector("#feedback");
    let ends = JSON.parse(input.value);
    let pointerStart = null;
    let ignoreClick = false;
    let focused = ends[0] ?? 0;

    function pathBetween(start, end) {
        const rowChange = Math.floor(end / size) - Math.floor(start / size);
        const columnChange = end % size - start % size;
        if (rowChange && columnChange && Math.abs(rowChange) !== Math.abs(columnChange)) {
            return [];
        }
        const length = Math.max(Math.abs(rowChange), Math.abs(columnChange)) + 1;
        const stride = Math.sign(rowChange) * size + Math.sign(columnChange);
        return Array.from({length}, (_, index) => start + index * stride);
    }

    function render() {
        const path = ends.length === 2 ? pathBetween(...ends) : [...ends];
        for (const [index, button] of buttons.entries()) {
            const selected = path.includes(index);
            button.classList.toggle("selected", selected);
            button.classList.toggle("wrong-path", selected && feedback.classList.contains("wrong"));
            button.classList.toggle("endpoint", ends.includes(index));
            button.classList.toggle("hint", hint === index);
            button.setAttribute("aria-pressed", String(selected));
            button.tabIndex = index === focused ? 0 : -1;
        }
        input.value = JSON.stringify(ends);
        check.disabled = path.length !== expected;
        return path.length;
    }

    function select(start, end) {
        feedback.classList.remove("wrong");
        if (end === undefined) {
            ends = ends.length === 1 && ends[0] === start ? [] : [start];
        } else if (pathBetween(start, end).length) {
            ends = [start, end];
        } else {
            ends = [end];
            feedback.textContent = "Выбери две буквы на одной прямой.";
            render();
            return;
        }
        const length = render();
        if (ends.length === 2 && length === expected) {
            feedback.textContent = "Линия готова к проверке.";
        } else if (ends.length === 2) {
            feedback.textContent = `Нужно выбрать слово из ${expected} букв.`;
        } else {
            feedback.textContent = ends.length ? "Теперь выбери последнюю букву." : "Выбери первую и последнюю буквы.";
        }
    }

    letters.addEventListener("click", event => {
        if (ignoreClick) {
            ignoreClick = false;
            return;
        }
        const tile = event.target.closest("[data-tile]");
        if (tile) {
            const index = Number(tile.dataset.tile);
            focused = index;
            if (ends.length === 1 && ends[0] !== index) {
                select(ends[0], index);
            } else {
                select(index);
            }
        }
    });

    letters.addEventListener("pointerdown", event => {
        ignoreClick = false;
        const tile = event.target.closest("[data-tile]");
        pointerStart = event.pointerType === "mouse" && event.button === 0 && tile ? Number(tile.dataset.tile) : null;
    });

    letters.addEventListener("pointerup", event => {
        const tile = event.target.closest("[data-tile]");
        if (pointerStart !== null && tile && Number(tile.dataset.tile) !== pointerStart) {
            focused = Number(tile.dataset.tile);
            select(pointerStart, focused);
            ignoreClick = true;
        }
        pointerStart = null;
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
        if (event.key === "Escape") {
            event.preventDefault();
            ends = [];
            feedback.classList.remove("wrong");
            feedback.textContent = "Выбери первую и последнюю буквы.";
            render();
        } else if (Object.hasOwn(steps, event.key)) {
            event.preventDefault();
            focused = index + steps[event.key];
            buttons[index].tabIndex = -1;
            buttons[focused].tabIndex = 0;
            buttons[focused].focus();
        }
    });

    render();
}
