// The accessible link remains usable when scripts or third-party frames are blocked.
for (const card of document.querySelectorAll(".xl-video[data-youtube]")) {
  const button = card.querySelector("button");
  const id = card.dataset.youtube;
  if (!button || !/^[A-Za-z0-9_-]{11}$/.test(id)) continue;
  button.hidden = false;
  const load = button.textContent;
  const close = document.documentElement.lang === "es" ? "Cerrar reproductor" : "Close player";
  const title = card.querySelector("h3").textContent;
  let player;
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => {
    if (player) {
      player.remove();
      player = undefined;
      button.focus();
    } else {
      player = document.createElement("iframe");
      player.title = title;
      player.src = "https://www.youtube-nocookie.com/embed/" + id;
      player.referrerPolicy = "strict-origin-when-cross-origin";
      player.allowFullscreen = true;
      button.after(player);
    }
    button.textContent = player ? close : load;
    button.setAttribute("aria-expanded", String(Boolean(player)));
    button.setAttribute("aria-label", button.textContent + " · " + title);
  });
}
