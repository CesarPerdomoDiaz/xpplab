// The accessible link remains usable when scripts or third-party frames are blocked.
for (const card of document.querySelectorAll(".xl-video[data-youtube]")) {
  const button = card.querySelector("button");
  const id = card.dataset.youtube;
  if (!button || !/^[A-Za-z0-9_-]{11}$/.test(id)) continue;
  button.hidden = false;
  button.addEventListener("click", () => {
    const player = document.createElement("iframe");
    player.title = card.querySelector("h3").textContent;
    player.src = "https://www.youtube-nocookie.com/embed/" + id;
    player.referrerPolicy = "strict-origin-when-cross-origin";
    player.allowFullscreen = true;
    button.replaceWith(player);
    player.focus();
  }, { once: true });
}
