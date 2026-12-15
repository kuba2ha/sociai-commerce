"use strict";
(async function () {
  const host = document.getElementById("search");
  const toggle = document.getElementById("theme-toggle");
  let config = { name: "Vyhledávání", tagline: "", accent: "#a8440f", theme: "auto", semantic: false, events: false };
  try {
    const reply = await fetch("/next/demo/config.json");
    if (reply.ok) config = await reply.json();
  } catch (error) { /* The widget reports an unreachable server on the first search. */ }

  document.title = config.name + " – vyhledávání";
  document.getElementById("brand-name").textContent = config.name;
  document.getElementById("brand-tagline").textContent = config.tagline || "";
  document.documentElement.style.setProperty("--accent", config.accent);

  const status = document.getElementById("collect-status");
  async function refresh() {
    try {
      const reply = await fetch("/next/demo/events/status");
      if (!reply.ok) return;
      const body = await reply.json();
      status.textContent = "Uloženo: " + body.events;
    } catch (error) { /* status is informative only */ }
  }

  const widget = window.SociaiWidget.mount(host, {
    accent: config.accent,
    theme: config.theme,
    semantic: config.semantic,
    synthetic: config.dataset === "synthetic",
    stylesheet: "/next/demo/widget.css",
    endpoint: config.api === "v1" ? "/next/v1/search" : "/next/search",
    suggestEndpoint: config.api === "v1" ? "/next/v1/suggest" : "/next/suggest",
    eventsEndpoint: config.events ? "/next/demo/events" : "",
    onEvent: refresh
  });

  // Local opt-in collection: offered only when the server was started with --events; off on every page load.
  if (config.events) {
    const panel = document.getElementById("privacy");
    const box = document.getElementById("collect");
    panel.hidden = false;
    box.checked = false;
    box.addEventListener("change", () => {
      widget.setCollecting(box.checked);
      panel.querySelector(".privacy-text p").textContent = box.checked
        ? "Zapnuto pro tuto záložku. Ukládá se jen lokálně: zobrazené a otevřené výrobky, rozbalení, filtry a vaše hodnocení. Bez textu dotazu a osobních údajů."
        : "Vypnuto. Nic se neukládá.";
      refresh();
    });
    document.getElementById("collect-clear").addEventListener("click", async () => {
      await fetch("/next/demo/events/clear", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      status.textContent = "Smazáno.";
    });
  }

  function show(theme) {
    document.documentElement.dataset.theme = theme;
    toggle.setAttribute("aria-pressed", String(theme === "dark"));
  }
  show(widget.theme());
  toggle.addEventListener("click", function () {
    widget.setTheme(widget.theme() === "dark" ? "light" : "dark");
    show(widget.theme());
  });
})();
