(() => {
  const demo = document.querySelector("[data-phase-clock]");
  if (!demo) return;

  const canvas = demo.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const controls = Array.from(demo.querySelectorAll("[data-clock]"));
  const values = Object.fromEntries(controls.map((input) => [
    input.dataset.clock, demo.querySelector(`[data-value="${input.dataset.clock}"]`),
  ]));
  const es = document.documentElement.lang === "es";
  const output = demo.querySelector("output");
  const turn = 2 * Math.PI;
  const omega = 1.5;
  const cx = canvas.width / 2;
  const cy = canvas.height / 2;
  const scale = (cy - 22) / 1.76;

  function point(radius, angle) {
    return [cx + scale * radius * Math.cos(angle), cy - scale * radius * Math.sin(angle)];
  }

  function circle(x, y, radius) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, turn);
  }

  function fractionalTurn(angle) {
    const cycles = angle / turn;
    return cycles - Math.floor(cycles);
  }

  function draw() {
    const selection = {};
    for (const input of controls) {
      const name = input.dataset.clock;
      selection[name] = Number(input.value);
      values[name].textContent = input.value;
    }

    const { shear, radius: startRadius, angle: degrees, elapsed } = selection;
    const startAngle = degrees * turn / 360;
    const time = elapsed * turn / omega;
    const radius = 1 / Math.sqrt(1 + (1 / startRadius ** 2 - 1) * Math.exp(-2 * time));
    const phaseAngle = startAngle - shear * Math.log(startRadius) + omega * time;
    const angle = phaseAngle + shear * Math.log(radius);

    const style = getComputedStyle(demo);
    const color = (name) => style.getPropertyValue(`--phase-clock-${name}`).trim();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.beginPath();
    ctx.moveTo(0, cy);
    ctx.lineTo(canvas.width, cy);
    ctx.moveTo(cx, 0);
    ctx.lineTo(cx, canvas.height);
    ctx.strokeStyle = color("axes");
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = color("orbit");
    ctx.font = "15px sans-serif";
    ctx.fillText("x", canvas.width - 15, cy - 8);
    ctx.fillText("y", cx + 8, 16);

    circle(cx, cy, scale);
    ctx.strokeStyle = color("orbit");
    ctx.lineWidth = 2;
    ctx.setLineDash([7, 5]);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.beginPath();
    for (let step = 0; step <= 160; step += 1) {
      const r = 0.1 + 1.6 * step / 160;
      const xy = point(r, phaseAngle + shear * Math.log(r));
      if (step === 0) ctx.moveTo(...xy);
      else ctx.lineTo(...xy);
    }
    ctx.strokeStyle = color("isochron");
    ctx.lineWidth = 3;
    ctx.stroke();

    const match = point(1, phaseAngle);
    circle(...match, 11);
    ctx.strokeStyle = color("orbit");
    ctx.lineWidth = 3;
    ctx.stroke();

    const state = point(radius, angle);
    circle(...state, 6);
    ctx.fillStyle = color("state");
    ctx.fill();

    const phase = fractionalTurn(phaseAngle);
    const stateDegrees = (360 * fractionalTurn(angle)).toFixed(1);
    output.textContent = es
      ? `Radio ${radius.toFixed(3)} · Ángulo del estado ${stateDegrees}° · Fase asintótica ${phase.toFixed(3)} ciclos`
      : `Radius ${radius.toFixed(3)} · State angle ${stateDegrees}° · Asymptotic phase ${phase.toFixed(3)} cycles`;
  }

  demo.addEventListener("input", draw);
  // Material changes this body attribute when the reader switches palette.
  new MutationObserver(draw).observe(document.body, {
    attributes: true, attributeFilter: ["data-md-color-scheme"],
  });
  demo.hidden = false;
  draw();
})();
