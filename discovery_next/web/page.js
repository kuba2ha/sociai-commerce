"use strict";
(async function () {
  const host = document.getElementById("search");
  const toggle = document.getElementById("theme-toggle");
  let config = { name: "Vyhledávání", tagline: "", accent: "#a8440f", theme: "auto", semantic: false };
  try {
    const reply = await fetch("/next/demo/config.json");
    if (reply.ok) config = await reply.json();
  } catch (error) { /* The widget reports an unreachable server on the first search. */ }

  document.title = config.name + " – vyhledávání";
  document.getElementById("brand-name").textContent = config.name;
  document.getElementById("brand-tagline").textContent = config.tagline || "";
  document.documentElement.style.setProperty("--accent", config.accent);

  const widget = window.SociaiWidget.mount(host, {
    accent: config.accent,
    theme: config.theme,
    semantic: config.semantic,
    synthetic: config.dataset === "synthetic",
    stylesheet: "/next/demo/widget.css",
    endpoint: config.api === "v1" ? "/next/v1/search" : "/next/search",
    suggestEndpoint: config.api === "v1" ? "/next/v1/suggest" : "/next/suggest"
  });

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
