// Keep the worker's English error field for existing clients. The UI can
// choose Spanish without translating model text or matching engine strings.
export function problem(code, message, es, line) {
    return Object.assign(new Error(line ? "Line " + line + ": " + message : message), {
        code, line, es: line ? "Línea " + line + ": " + es : es,
    });
}

export function failure(error) {
    return { error: error.message || String(error), code: error.code || "engine", line: error.line, es: error.es };
}

// A native XPPAUT or browser exception has no translation contract. Give a
// localized recovery step and keep the original diagnostic available verbatim.
export function report(panel, error, es) {
    const status = panel.querySelector("[role=status]");
    const log = panel.querySelector("[data-engine-log]");
    const message = error.error || error.message || String(error);
    const raw = es && !error.es;
    log.hidden = !raw;
    log.open = false;
    log.querySelector("pre").textContent = raw ? message : "";
    const guidance = {
        engine: "El motor no pudo completar el cálculo. Revisa los ajustes y vuelve a intentarlo.",
        load: "XPPAUT no pudo leer el modelo. Comprueba los nombres, las ecuaciones y los valores iniciales.",
        equilibrium: "No se pudo calcular el equilibrio inicial. Prueba con un estado más cercano al equilibrio.",
        continuation: "AUTO no pudo continuar la rama. Revisa el equilibrio inicial, los límites y el paso.",
        integration: "Integración incompleta. Revisa los límites del modelo, el paso y las condiciones iniciales.",
        read: "No se pudo leer el archivo. Usa un archivo de texto en UTF-8.",
    };
    status.textContent = es ? (error.es || guidance[error.code] || guidance.engine) : message;
}

export function clearReport(panel) {
    const log = panel.querySelector("[data-engine-log]");
    log.hidden = true;
    log.open = false;
    log.querySelector("pre").textContent = "";
}
