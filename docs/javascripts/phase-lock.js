(() => {
  const tau = 2 * Math.PI;
  const views = new WeakMap();
  const selector = "[data-phase-lock]";

  function connect(section) {
    if (section.dataset.ready) return;
    section.dataset.ready = "true";
    const detuning = section.querySelector("[data-lock='detuning']");
    const coupling = section.querySelector("[data-lock='coupling']");
    const canvas = section.querySelector("canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const es = document.documentElement.lang === "es";
    const readout = section.querySelector("output");

    function render() {
      const mismatch = Number(detuning.value);
      const strength = Number(coupling.value);
      const ratio = mismatch / (2 * strength);
      const width = canvas.width, height = canvas.height;
      const pad = 45;
      const range = 1.08 * (mismatch + 2 * strength);
      const x = phase => pad + (phase / tau + 0.5) * (width - 2 * pad);
      const y = velocity => height / 2 - velocity * (height / 2 - 24) / range;
      const dark = document.body.dataset.mdColorScheme === "slate";

      section.querySelector("[data-lock-value='detuning']").textContent = mismatch.toFixed(3);
      section.querySelector("[data-lock-value='coupling']").textContent = strength.toFixed(3);
      ctx.clearRect(0, 0, width, height);
      ctx.strokeStyle = dark ? "#aeb9ca" : "#627187";
      ctx.fillStyle = dark ? "#e3e8f0" : "#263246";
      ctx.font = "14px system-ui";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad, y(0));
      ctx.lineTo(width - pad, y(0));
      ctx.stroke();
      ctx.textAlign = "center";
      for (const [phase, label] of [[-Math.PI, "−0.5"], [0, "0"], [Math.PI, "0.5"]]) {
        ctx.fillText(label, x(phase), height - 27);
      }
      ctx.fillText(es ? "Desfase (ciclos)" : "Phase difference (cycles)", width / 2, height - 7);
      ctx.textAlign = "left";
      ctx.fillText(es ? "Deriva angular" : "Angular drift", pad, 18);

      ctx.strokeStyle = dark ? "#76c7ee" : "#1b6d9b";
      ctx.lineWidth = 3;
      ctx.beginPath();
      for (let i = 0; i <= 240; i++) {
        const phase = (i / 240 - 0.5) * tau;
        const drift = mismatch - 2 * strength * Math.sin(phase);
        if (!i) ctx.moveTo(x(phase), y(drift));
        else ctx.lineTo(x(phase), y(drift));
      }
      ctx.stroke();

      if (Math.abs(ratio - 1) < 1e-12) {
        ctx.beginPath();
        ctx.arc(x(Math.PI / 2), y(0), 6, 0, tau);
        ctx.stroke();
        readout.value = es
          ? "En el umbral de sincronización, los dos ceros coinciden en 0.250 ciclos."
          : "At the locking threshold, the two zeros meet at 0.250 cycles.";
      } else if (ratio < 1) {
        const stable = Math.asin(ratio);
        const unstable = Math.PI - stable;
        for (const [phase, filled] of [[stable, true], [unstable, false]]) {
          ctx.beginPath();
          ctx.arc(x(phase), y(0), 6, 0, tau);
          if (filled) ctx.fill();
          else ctx.stroke();
        }
        const low = (stable / tau).toFixed(3), high = (unstable / tau).toFixed(3);
        readout.value = es
          ? `Desfase estable de ${low} ciclos. Desfase inestable de ${high} ciclos.`
          : `Stable lock ${low} cycles. Unstable lock ${high} cycles.`;
      } else {
        readout.value = es
          ? "No hay un desfase constante. El reloj más rápido se adelanta en cada vuelta."
          : "No phase-locked solution. The faster clock gains phase on each cycle.";
      }
    }
    section.hidden = false;
    detuning.addEventListener("input", render);
    coupling.addEventListener("input", render);
    views.set(section, render);
    render();
  }

  function initialize() {
    document.querySelectorAll(selector).forEach(connect);
  }
  new MutationObserver(() => {
    document.querySelectorAll(selector).forEach(section => views.get(section)?.());
  }).observe(document.body, {attributes: true, attributeFilter: ["data-md-color-scheme"]});
  if (typeof document$ !== "undefined") document$.subscribe(initialize);
  else document.addEventListener("DOMContentLoaded", initialize);
})();
