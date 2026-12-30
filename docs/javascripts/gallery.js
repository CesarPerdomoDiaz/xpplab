document.addEventListener("DOMContentLoaded", () => {
  const filter = document.querySelector("[data-gallery-filter]");
  const gallery = document.getElementById("xppaut-gallery");
  if (!filter || !gallery) return;

  const input = filter.querySelector("input");
  const status = filter.querySelector('[role="status"]');
  const cards = Array.from(gallery.querySelectorAll(":scope > ul > li"));
  const namesAndDescriptions = cards.map(card => card.textContent.toLowerCase());

  function update() {
    const terms = input.value.trim().toLowerCase().split(/\s+/);
    let found = 0;
    cards.forEach((card, i) => {
      const matches = terms.every(term => namesAndDescriptions[i].includes(term));
      card.hidden = !matches;
      found += Number(matches);
    });
    status.textContent = document.documentElement.lang === "es"
      ? (found === 0 ? "Ningún modelo coincide" : `${found} de ${cards.length} modelos`)
      : (found === 0 ? "No matching models" : `${found} of ${cards.length} models`);
  }

  input.addEventListener("input", update);
  update();
  filter.hidden = false;
});
