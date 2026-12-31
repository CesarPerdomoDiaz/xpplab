// The question, three choices and explanations are usable native disclosures
// until this module loads. Save solved question numbers only on explicit opt-in.
const panel = document.querySelector(".course-progress");
const remember = panel.querySelector("input");
const progress = panel.querySelector("progress");
const clear = panel.querySelector("[data-clear]");
const resume = panel.querySelector("[data-resume]");
const status = panel.querySelector("[role=status]");
const checks = [...document.querySelectorAll(".course-choices")];
const language = document.documentElement.lang;
const say = (en, es) => language === "es" ? es : en;
const key = "xpplab.course.v1";
let solved = new Set();

function storageError() {
    remember.checked = false;
    status.textContent = say(
        "Storage unavailable. Changes apply only on this page. Check browser settings for any earlier copy.",
        "No se puede acceder al almacenamiento. Los cambios solo se aplican en esta página. Si había una copia, revisa los ajustes del navegador."
    );
}

function save() {
    try {
        if (remember.checked) localStorage.setItem(key, JSON.stringify([...solved]));
        else localStorage.removeItem(key);
    } catch { storageError(); }
}

function update() {
    const total = checks.length;
    progress.max = total;
    progress.value = solved.size;
    panel.querySelector("strong").textContent = say(
        `${solved.size} of ${total} predictions solved`,
        `${solved.size} de ${total} predicciones acertadas`
    );
    checks.forEach((group, i) => {
        group.querySelector("strong").hidden = !solved.has(i + 1);
    });
    const next = checks.findIndex((_, i) => !solved.has(i + 1)) + 1;
    resume.href = next ? "#module-" + next : "#assignment";
    resume.textContent = next ? say(`Go to module ${next}`, `Ir al módulo ${next}`)
        : say("Go to the lab sheet", "Ir a la ficha de prácticas");
}

function restore() {
    let raw;
    try {
        raw = localStorage.getItem(key);
    } catch {
        storageError();
        return;
    }
    // A page returning from a lab may still have unsaved work in memory.
    if (!raw && !remember.checked) return;
    let items;
    try { items = JSON.parse(raw); } catch { items = null; }
    remember.checked = Array.isArray(items);
    solved = new Set(remember.checked
        ? items.filter(n => Number.isInteger(n) && n > 0 && n <= checks.length)
        : []);
    update();
}

checks.forEach((group, i) => {
    const result = document.createElement("p");
    result.setAttribute("role", "status");
    const badge = document.createElement("strong");
    badge.textContent = say("✓ Solved", "✓ Resuelta");
    const choices = [...group.querySelectorAll("details")].map(detail => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = detail.querySelector("summary").textContent;
        const feedback = detail.querySelector("p").textContent;
        const correct = detail.hasAttribute("data-correct");
        button.addEventListener("click", () => {
            choices.forEach(other => other.removeAttribute("data-result"));
            button.dataset.result = correct ? "correct" : "retry";
            result.textContent = feedback;
            if (correct) {
                solved.add(i + 1);
                if (remember.checked) save();
                update();
            }
        });
        return button;
    });
    group.replaceChildren(...choices, badge, result);
});

remember.addEventListener("change", () => {
    status.textContent = remember.checked ? say("Progress saved.", "Progreso guardado.")
        : say("Stored copy removed.", "Copia guardada eliminada.");
    save();
});

clear.addEventListener("click", () => {
    if (!window.confirm(say("Clear all prediction progress in both languages?",
        "¿Borrar todo el progreso de las predicciones en ambos idiomas?"))) return;
    solved.clear();
    for (const group of checks) {
        group.querySelector("[role=status]").textContent = "";
        group.querySelector("[data-result]")?.removeAttribute("data-result");
    }
    status.textContent = say("Progress cleared.", "Progreso borrado.");
    if (remember.checked) save();
    update();
});

window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) restore();
});
window.addEventListener("pageshow", event => {
    if (event.persisted) restore();
});

const print = document.querySelector("[data-sheet]");
print.hidden = false;
print.addEventListener("click", () => {
    document.body.classList.add("course-print-sheet");
    window.print();
});
window.addEventListener("afterprint", () => document.body.classList.remove("course-print-sheet"));

update();
restore();
panel.hidden = false;
