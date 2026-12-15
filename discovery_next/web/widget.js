/* SOCIAI search widget 0.6.4. Framework-free, one global: SociaiWidget.mount(element, options).
 * All text from the server is written with textContent; no markup is ever parsed.
 * First answer: one recommended product and at most two alternatives, chosen by the server from
 * verified facts. Every verified match stays one click away ("Zobrazit všech N výsledků"). */
"use strict";
window.SociaiWidget = (function () {
  const PAGE = 24;
  const MAX = 50;
  const LOADABLE = 480; // Progressive loading stops here; filters narrow the rest.
  const COMPARE = 3;
  const SVG = "http://www.w3.org/2000/svg";
  // Category illustrations. They are drawings, never presented as product photos.
  const ICONS = {
    search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-5-5",
    close: "M6 6l12 12M18 6L6 18",
    filter: "M4 6h16M7 12h10M10 18h4",
    check: "M5 12l5 5L19 7",
    arrow: "M5 12h14M13 6l6 6-6 6",
    back: "M19 12H5M11 6l-6 6 6 6",
    up: "M7 11v9H4v-9zM7 11l4-8a2 2 0 0 1 2 2v4h5a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 16.8 20H7",
    down: "M7 13V4H4v9zM7 13l4 8a2 2 0 0 0 2-2v-4h5a2 2 0 0 0 2-2.3l-1.2-7A2 2 0 0 0 16.8 4H7",
    question: "M9 9a3 3 0 1 1 4 3c-1 .6-1 1-1 2M12 18h.01",
    plus: "M12 5v14M5 12h14",
    helmet: "M4 14a8 8 0 0 1 16 0v3H11l-2-4H4zM20 13h-7l-1 4",
    jacket: "M9 3L4 6l-1 9h3v6h12v-6h3l-1-9-5-3-3 3zM12 6v15",
    pants: "M7 3h10l1 18h-4l-2-11-2 11H6z",
    gloves: "M8 21v-4l-3-5a1.5 1.5 0 0 1 2.5-1.5L9 12V5a1.3 1.3 0 0 1 2.6 0v5-6.5a1.3 1.3 0 0 1 2.6 0V10 5a1.3 1.3 0 0 1 2.6 0v6-3a1.3 1.3 0 0 1 2.6 0V15l-2 3v3z",
    boots: "M7 3h7v9l6 3a2 2 0 0 1 1 2v3H7zM7 16h4",
    base_layer: "M8 3L3 7l2 4 2-1v11h10V10l2 1 2-4-5-4c-1 3-7 3-8 0z",
    rainwear: "M12 3a9 9 0 0 1 9 9H3a9 9 0 0 1 9-9zM12 12v7a2 2 0 0 1-4 0",
    intercom: "M5 13v-1a7 7 0 0 1 14 0v1M5 13h3v6H6a1 1 0 0 1-1-1zM19 13h-3v6h2a1 1 0 0 0 1-1z",
    luggage: "M4 8h16v12H4zM9 8V5h6v3M4 13h16",
    battery: "M3 8h18v11H3zM7 8V5h3v3M14 8V5h3v3M6 13h4M16 11v4M14 13h4",
    part: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"
  };
  const ICON_FOR = { modular: "helmet", integral: "helmet", open: "helmet", offroad_helmet: "helmet", brake_pads: "part", chain_kit: "part", oil_filter: "part" };
  const CATEGORIES = [["Helmy", "helma", "helmet"], ["Bundy", "bunda", "jacket"], ["Kalhoty", "kalhoty", "pants"], ["Rukavice", "rukavice", "gloves"], ["Boty", "boty", "boots"], ["Interkomy", "interkom", "intercom"], ["Brašny a kufry", "brašna", "luggage"], ["Pláštěnky", "pláštěnka", "rainwear"]];
  const EXAMPLES = ["Mrznou mi prsty na motorce", "Výklopná helma do 3000", "Chci komunikovat se čtyřmi kamarády", "Boty velikost 44 do 4000 Kč", "Nechci rukavice z pravé kůže"];
  const HEADINGS = {
    ambiguous_intent: "Potřebujeme to upřesnit",
    missing_attribute: "Tohle z katalogu neověříme",
    no_verified_product: "Žádná ověřená shoda",
    out_of_domain: "Tohle v sortimentu nemáme",
    model_unavailable: "Takovému popisu teď nerozumíme"
  };
  const COLORS = { black: ["černá", "#1c1c1e"], white: ["bílá", "#ffffff"], blue: ["modrá", "#2357b5"], grey: ["šedá", "#8a8d93"], red: ["červená", "#b3261e"], green: ["zelená", "#2e7d46"], yellow: ["žlutá", "#e8c12c"], orange: ["oranžová", "#d9691c"] };
  const AVAILABILITY = { in_stock: "Skladem", on_order: "Na objednávku", out_of_stock: "Není skladem" };
  const FILTER_OF = { price_max: "price_max", size: "size", color: "color", brand: "brand", in_stock: "stock" };
  let instances = 0;

  function el(tag, attributes, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes || {})) {
      if (value === false || value === null || value === undefined) continue;
      if (name === "class") node.className = value;
      else if (name === "text") node.textContent = value;
      else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
      else node.setAttribute(name, value === true ? "" : value);
    }
    for (const child of children) if (child !== null && child !== undefined && child !== false) node.append(child);
    return node;
  }

  function icon(name) {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", "icon");
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", ICONS[name] || ICONS.part);
    svg.append(path);
    return svg;
  }

  const money = value => value.toLocaleString("cs-CZ", { maximumFractionDigits: 0 }) + " Kč";
  const plural = (n, one, few, many) => n === 1 ? one : n >= 2 && n <= 4 ? few : many;
  const countText = n => n + " " + plural(n, "ověřený výrobek", "ověřené výrobky", "ověřených výrobků");
  const allText = n => "Zobrazit " + plural(n, "jediný výsledek", "všechny " + n + " výsledky", "všech " + n + " výsledků");
  const priceText = price => price === null || price === undefined ? "Cena neuvedena" : money(price);
  const availText = v => (v.stock_qty === null || v.stock_qty === undefined) && v.availability ? AVAILABILITY[v.availability] : stockText(v.stock_qty);
  const stockText = qty => qty === null || qty === undefined ? "Dostupnost neuvedena" : qty > 0 ? "Skladem " + qty + " ks" : "Není skladem";
  const inStock = v => v.stock_qty > 0 || v.availability === "in_stock";
  const capital = text => text.charAt(0).toUpperCase() + text.slice(1);
  // Our own catalogue labels end with "[DEMO]"; the badge in the header already says so.
  const shortName = name => name.replace(/\s*\[DEMO\]\s*$/, "");

  function safeUrl(value) {
    if (!value) return null;
    try {
      const url = new URL(value, window.location.origin);
      return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
    } catch (error) { return null; }
  }

  function randomId() {
    const bytes = new Uint8Array(8);
    window.crypto.getRandomValues(bytes);
    return [...bytes].map(b => b.toString(16).padStart(2, "0")).join("");
  }

  function luminance(hex) {
    const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map(c => c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  const contrast = (a, b) => (Math.max(luminance(a), luminance(b)) + 0.05) / (Math.min(luminance(a), luminance(b)) + 0.05);
  const mix = (hex, target, amount) => "#" + [1, 3, 5].map(i => {
    const from = parseInt(hex.slice(i, i + 2), 16);
    const to = parseInt(target.slice(i, i + 2), 16);
    return Math.round(from + (to - from) * amount).toString(16).padStart(2, "0");
  }).join("");

  /* Keeps any brand colour readable: WCAG 4.5:1 for accent text and for text on accent. */
  function palette(accent, dark) {
    const surface = dark ? "#18191b" : "#ffffff";
    let text = accent;
    for (let step = 1; step <= 20 && contrast(text, surface) < 4.6; step++) text = mix(accent, dark ? "#ffffff" : "#000000", step / 20);
    const on = contrast(accent, "#ffffff") >= contrast(accent, "#111111") ? "#ffffff" : "#111111";
    return { "--accent": accent, "--accent-text": text, "--on-accent": on, "--accent-soft": mix(accent, surface, 0.9) };
  }

  function mount(host, options) {
    const config = Object.assign({ endpoint: "/next/search", suggestEndpoint: "/next/suggest", eventsEndpoint: "", stylesheet: "widget.css", accent: "#a8440f", theme: "auto", semantic: false, synthetic: false, images: false }, options);
    // The versioned API pages with offset; the older route only accepts a larger limit.
    const paged = config.endpoint.indexOf("/v1/") >= 0;
    const id = "sw" + (++instances);
    const root = host.attachShadow({ mode: "open" });
    const accent = /^#[0-9a-fA-F]{6}$/.test(config.accent) ? config.accent : "#a8440f";
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    let themeChoice = config.theme;

    const state = { q: "", choose: "", drop: [], filters: {}, limit: PAGE, offset: 0 };
    const compared = new Map(); // Product id -> item, at most COMPARE.
    let data = null;
    let expanded = false; // Recommendation first; the full list after an explicit click.
    let sequence = 0;
    let searchController = null;
    let pendingKey = "";
    let suggestController = null;
    let suggestTimer = 0;
    let suggestSequence = 0;
    let suggestions = [];
    let active = -1;
    let openAfterSearch = "";
    let loadingTimer = 0;
    // Local opt-in events: off until the page switches them on. Random ids, never stored.
    const session = randomId();
    let collecting = false;
    let view_id = "";
    const shownIn = new Map(); // product id -> the view that actually showed it (clicks belong there)
    const voted = new Set();

    const input = el("input", {
      id: id + "-q", type: "text", inputmode: "search", enterkeyhint: "search", autocomplete: "off", spellcheck: "false", maxlength: "500",
      placeholder: "Popište, co potřebujete…", role: "combobox", "aria-expanded": "false", "aria-controls": id + "-list", "aria-autocomplete": "list"
    });
    const clearButton = el("button", { type: "button", class: "clear", "aria-label": "Smazat dotaz", hidden: true }, icon("close"));
    const listbox = el("div", { id: id + "-list", class: "listbox", role: "listbox", "aria-label": "Návrhy hledání", hidden: true });
    const form = el("form", { class: "search", role: "search", action: "" },
      el("label", { class: "sr", for: id + "-q", text: "Hledat ve výbavě" }),
      el("div", { class: "box" }, icon("search"), input, clearButton, el("button", { type: "submit", class: "submit", text: "Hledat" })),
      listbox);
    const live = el("p", { class: "sr", role: "status", "aria-live": "polite" });
    const view = el("div", { class: "view" });
    const detail = el("dialog", { class: "detail", "aria-labelledby": id + "-detail-title" });
    const sheet = el("dialog", { class: "sheet", "aria-label": "Filtry" });
    const compareDialog = el("dialog", { class: "detail compare-dialog", "aria-labelledby": id + "-compare-title" });
    const compareBar = el("div", { class: "compare-bar", hidden: true });
    const wrapper = el("div", { class: "sw", hidden: true }, form, live, view, compareBar, detail, sheet, compareDialog);
    const styles = el("link", { rel: "stylesheet", href: config.stylesheet });
    styles.addEventListener("load", () => { wrapper.hidden = false; });
    styles.addEventListener("error", () => { wrapper.hidden = false; });
    root.append(styles, wrapper);

    function theme() {
      return themeChoice === "auto" ? (media.matches ? "dark" : "light") : themeChoice;
    }
    function applyTheme() {
      const current = theme();
      wrapper.dataset.theme = current;
      for (const [name, value] of Object.entries(palette(accent, current === "dark"))) wrapper.style.setProperty(name, value);
    }
    applyTheme();
    media.addEventListener("change", applyTheme);

    function announce(text) { live.textContent = text; }

    /* ---------- local opt-in events ---------- */
    function send(event) {
      const search = event.product ? shownIn.get(event.product) : view_id;
      if (!collecting || !config.eventsEndpoint || !search) return;
      const body = JSON.stringify(Object.assign({ v: 1, session, search }, event));
      fetch(config.eventsEndpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: true })
        .then(reply => { if (config.onEvent) config.onEvent(reply.status); })
        .catch(() => { /* Collection is optional; search never depends on it. */ });
    }
    function impression(items, offset) {
      if (!collecting || !data || !data.intent || !items.length) return;
      view_id = randomId();
      const shown = items.slice(0, PAGE).map(item => item.id);
      send({ type: "impression", intent: data.intent, shown, offset: offset || 0 });
      for (const key of shown) shownIn.set(key, view_id);
    }

    /* ---------- autocomplete ---------- */
    function closeList() {
      listbox.hidden = true;
      listbox.replaceChildren();
      suggestions = [];
      active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }
    function cancelSuggest() {
      clearTimeout(suggestTimer);
      suggestSequence++;
      if (suggestController) suggestController.abort();
      closeList();
    }
    function highlight(index) {
      active = index;
      suggestions.forEach((entry, i) => entry.node.setAttribute("aria-selected", String(i === index)));
      if (index < 0) input.removeAttribute("aria-activedescendant");
      else {
        input.setAttribute("aria-activedescendant", suggestions[index].node.id);
        suggestions[index].node.scrollIntoView({ block: "nearest" });
      }
    }
    function renderList(reply) {
      closeList();
      function option(content, pick) {
        const node = el("div", { class: "option", role: "option", id: id + "-option-" + suggestions.length, "aria-selected": "false", onclick: pick }, ...content);
        suggestions.push({ node, pick });
        return node;
      }
      function group(title, nodes) {
        if (!nodes.length) return;
        listbox.append(el("div", { role: "group", "aria-label": title }, el("div", { class: "group-title", "aria-hidden": "true", text: title }), ...nodes));
      }
      group("Hledání", reply.completions.map(item => option([
        icon("search"), el("span", { class: "option-text", text: item.text }),
        item.count === null ? null : el("span", { class: "option-meta", text: countText(item.count) })
      ], () => { input.value = item.text; submit(); })));
      group("Výrobky", reply.products.map(item => option([
        icon(ICON_FOR[item.category_key] || item.category_key), el("span", { class: "option-text", text: shortName(item.name) }),
        el("span", { class: "option-meta", text: item.price_from === null ? "Cena neuvedena" : "od " + money(item.price_from) })
      ], () => { input.value = item.sku; openAfterSearch = item.id; submit(); })));
      if (!suggestions.length) return;
      listbox.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }
    async function loadSuggestions(text) {
      if (suggestController) suggestController.abort();
      suggestController = new AbortController();
      const mine = ++suggestSequence;
      try {
        const reply = await fetch(config.suggestEndpoint + "?q=" + encodeURIComponent(text), { signal: suggestController.signal });
        if (!reply.ok) return;
        const body = await reply.json();
        if (mine === suggestSequence && input.value === text) renderList(body);
      } catch (error) { /* Autocomplete is optional; the search itself reports errors. */ }
    }
    input.addEventListener("input", () => {
      clearButton.hidden = !input.value;
      clearTimeout(suggestTimer);
      const text = input.value;
      if (text.trim().length < 2 || text.length > 100) { cancelSuggest(); return; }
      suggestTimer = setTimeout(() => loadSuggestions(text), 160);
    });
    input.addEventListener("keydown", event => {
      if (event.isComposing) return;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        if (!suggestions.length) return;
        event.preventDefault();
        const step = event.key === "ArrowDown" ? 1 : -1;
        const size = suggestions.length + 1; // One extra position returns to the typed text.
        highlight(((active + 1 + step + size) % size) - 1);
      } else if (event.key === "Enter" && active >= 0) {
        event.preventDefault();
        suggestions[active].pick();
      } else if (event.key === "Escape") {
        event.preventDefault();
        if (!listbox.hidden) cancelSuggest();
        else if (input.value) clearQuery();
      } else if (event.key === "Tab") cancelSuggest();
    });
    input.addEventListener("blur", cancelSuggest);
    listbox.addEventListener("pointerdown", event => event.preventDefault());

    function clearQuery() {
      input.value = "";
      clearButton.hidden = true;
      cancelSuggest();
      sequence++;
      if (searchController) searchController.abort();
      pendingKey = "";
      state.q = "";
      data = null;
      expanded = false;
      renderHome();
      input.focus();
    }
    clearButton.addEventListener("click", clearQuery);

    /* ---------- search ---------- */
    function submit(text) {
      if (typeof text === "string") input.value = text;
      const q = input.value.trim();
      clearButton.hidden = !input.value;
      cancelSuggest();
      if (!q) { input.focus(); return; }
      Object.assign(state, { q, choose: "", drop: [], filters: {}, limit: PAGE, offset: 0 });
      expanded = false;
      run();
    }
    form.addEventListener("submit", event => { event.preventDefault(); submit(); });

    function parameters() {
      const query = new URLSearchParams({ mode: "adaptive", q: state.q, limit: String(state.limit) });
      if (state.offset) query.set("offset", String(state.offset));
      if (state.choose) query.set("choose", state.choose);
      for (const item of state.drop) query.append("drop", item);
      for (const [name, value] of Object.entries(state.filters)) if (value) query.set(name, value);
      return query.toString();
    }

    async function run(focusKey, append) {
      if (!append) state.offset = 0;
      const key = parameters();
      if (key === pendingKey) return; // The same request is already on its way.
      if (searchController) searchController.abort();
      searchController = new AbortController();
      pendingKey = key;
      const mine = ++sequence;
      const keep = focusKey || focusedKey();
      view.setAttribute("aria-busy", "true");
      clearTimeout(loadingTimer);
      if (!append) loadingTimer = setTimeout(renderLoading, 180);
      announce(append ? "Načítáme další výrobky…" : "Hledáme…");
      try {
        const reply = await fetch(config.endpoint + "?" + key, { signal: searchController.signal });
        const body = await reply.json().catch(() => ({}));
        if (mine !== sequence) return;
        if (!reply.ok) throw new Error(body.error || "Server odpověděl chybou.");
        if (append && data && body.status === "confirmed") {
          const shown = data.results.length;
          const added = body.results;
          body.results = data.results.concat(added);
          body.recommendation = data.recommendation;
          data = body;
          render("product-" + (data.results[shown] || {}).id, { skipImpression: true });
          impression(added, shown);
          announce("Načteno dalších " + (data.results.length - shown) + ". Zobrazeno " + data.results.length + " z " + data.total_confirmed + ".");
          return;
        }
        data = body;
        render(keep);
      } catch (error) {
        if (mine !== sequence) return;
        renderError(error instanceof TypeError ? "Server neodpovídá. Zkontrolujte, že běží." : error.message);
      } finally {
        if (mine === sequence) {
          clearTimeout(loadingTimer);
          pendingKey = "";
          view.removeAttribute("aria-busy");
        }
      }
    }

    function focusedKey() {
      const node = root.activeElement;
      return node && node.dataset ? node.dataset.key || "" : "";
    }
    function restoreFocus(key) {
      if (!key) return;
      const scope = sheet.open ? sheet : view;
      const target = [...scope.querySelectorAll("[data-key]")].find(node => node.dataset.key === key) || scope.querySelector(".title");
      if (target) target.focus({ preventScroll: true });
    }

    /* ---------- start ---------- */
    function quickSearches(title) {
      return el("div", { class: "home" },
        el("section", { class: "home-block" },
          el("h2", { class: "home-title", text: title || "Zkuste napsat vlastními slovy" }),
          el("ul", { class: "examples" }, ...EXAMPLES.map(q =>
            el("li", {}, el("button", { type: "button", class: "pill", onclick: () => submit(q) }, el("span", { text: q }), icon("arrow")))))),
        el("section", { class: "home-block" },
          el("h2", { class: "home-title", text: "Nebo vyberte kategorii" }),
          el("ul", { class: "tiles" }, ...CATEGORIES.map(([label, q, picture]) =>
            el("li", {}, el("button", { type: "button", class: "tile", onclick: () => submit(q) }, icon(picture), el("span", { text: label })))))));
    }
    function renderHome() {
      sheet.close();
      view.removeAttribute("aria-busy");
      view.replaceChildren(quickSearches());
      announce("");
    }
    function renderLoading() {
      if (sheet.open) return;
      view.replaceChildren(el("div", { class: "loading", "aria-hidden": "true" },
        el("div", { class: "line wide" }), el("div", { class: "line" }),
        el("div", { class: "reco-grid" },
          el("div", { class: "skeleton hero-skeleton" }),
          el("div", { class: "alts" }, el("div", { class: "skeleton" }), el("div", { class: "skeleton" })))),
        el("p", { class: "sr", text: "Hledáme…" }));
    }
    function renderError(message) {
      sheet.close();
      announce(message);
      view.replaceChildren(el("div", { class: "panel error", role: "alert" },
        el("h2", { class: "panel-title title", tabindex: "-1", text: "Výsledky se nepodařilo načíst" }),
        el("p", { text: message }),
        el("button", { type: "button", class: "primary", text: "Zkusit znovu", onclick: () => run() })));
    }

    /* ---------- conditions ---------- */
    function removeChip(chip) {
      if (chip.source === "filter") delete state.filters[FILTER_OF[chip.key.split(":")[0]]];
      else state.drop = state.drop.concat(chip.key);
      state.limit = PAGE;
      run("title");
    }
    function chipBar() {
      const chips = data.chips.map(chip => el("li", { class: "chip" + (chip.source === "filter" ? " from-filter" : "") },
        el("span", { text: chip.label }),
        chip.removable ? el("button", { type: "button", "aria-label": "Zrušit podmínku " + chip.label, "data-key": "chip-" + chip.key, onclick: () => removeChip(chip) }, icon("close")) : null));
      const removed = data.removed.map(item => el("li", { class: "chip removed" },
        el("span", { class: "struck", text: item.label }),
        el("button", { type: "button", class: "restore", text: "Vrátit", "aria-label": "Vrátit podmínku " + item.label, "data-key": "restore-" + item.key, onclick: () => { state.drop = state.drop.filter(key => key !== item.key); run("title"); } })));
      if (!chips.length && !removed.length) return null;
      return el("div", { class: "chips" }, el("span", { class: "chips-title", text: "Hledáme podle" }), el("ul", {}, ...chips, ...removed));
    }

    function setFilter(name, value) {
      if (value) state.filters[name] = value;
      else delete state.filters[name];
      state.limit = PAGE;
      send({ type: "filter", filter: name });
      run();
    }
    function filterPanel(prefix) {
      const facets = data.facets;
      if (!facets) return null;
      const asked = new Set(data.chips.filter(c => c.source === "query" && c.key !== "category").map(c => c.key.split(":")[0].replace("not_", "")));
      const groups = [];
      const group = (title, ...body) => groups.push(el("fieldset", { class: "group" }, el("legend", { text: title }), ...body));
      const choice = (name, value, content, label) => {
        const on = state.filters[name] === value;
        return el("button", { type: "button", class: "choice " + name, "aria-pressed": String(on), "aria-label": label, "data-key": name + "-" + value, onclick: () => setFilter(name, on ? "" : value) }, ...content);
      };
      if (!asked.has("in_stock") && (facets.in_stock || state.filters.stock)) {
        const box = el("input", { type: "checkbox", "data-key": "stock", onchange: event => setFilter("stock", event.target.checked ? "1" : "") });
        box.checked = Boolean(state.filters.stock);
        group("Dostupnost", el("label", { class: "check" }, box, el("span", { text: "Jen skladem" })));
      }
      if (!asked.has("price_max") && facets.price_max !== null) {
        const field = el("input", { id: id + prefix + "-price", type: "text", inputmode: "numeric", pattern: "[0-9]*", maxlength: "7", value: state.filters.price_max || null, placeholder: String(Math.ceil(facets.price_max)), "data-key": "price", "aria-describedby": id + prefix + "-range" });
        const apply = () => {
          const value = field.value.replace(/\s/g, "");
          if (value === (state.filters.price_max || "")) return;
          if (value && !/^[0-9]{1,7}$/.test(value)) { field.setAttribute("aria-invalid", "true"); announce("Zadejte cenu jen číslicemi."); return; }
          setFilter("price_max", value);
        };
        field.addEventListener("keydown", event => { if (event.key === "Enter") { event.preventDefault(); apply(); } });
        group("Cena do (Kč)",
          el("div", { class: "price-row" }, el("label", { class: "sr", for: id + prefix + "-price", text: "Nejvyšší cena v korunách" }), field, el("button", { type: "button", class: "secondary", text: "Použít", "data-key": "price-apply", onclick: apply })),
          el("p", { class: "hint", id: id + prefix + "-range", text: "V nabídce " + money(facets.price_min) + " – " + money(facets.price_max) }));
      }
      if (!asked.has("size") && facets.sizes.length)
        group("Velikost", el("div", { class: "choices" }, ...facets.sizes.map(size => choice("size", size, [size], "Velikost " + size))));
      if (!asked.has("color") && facets.colors.length)
        group("Barva", el("div", { class: "choices" }, ...facets.colors.map(key => {
          const [label, hex] = COLORS[key] || [key, "#888888"];
          const dot = el("span", { class: "swatch", "aria-hidden": "true" });
          dot.style.background = hex;
          return choice("color", key, [dot, label], "Barva " + label);
        })));
      if (!asked.has("brand") && facets.brands.length > 1 || state.filters.brand)
        group("Značka", el("div", { class: "choices column" }, ...facets.brands.map(b => choice("brand", b.value, [b.label], "Značka " + b.label))));
      if (!groups.length) return null;
      const any = Object.keys(state.filters).some(name => name !== "sort");
      return el("div", { class: "filters" }, ...groups,
        any ? el("button", { type: "button", class: "link", text: "Zrušit filtry", "data-key": "reset", onclick: () => { state.filters = state.filters.sort ? { sort: state.filters.sort } : {}; send({ type: "filter", filter: "reset" }); run("title"); } }) : null);
    }

    /* ---------- products ---------- */
    function badges(item) {
      const out = [];
      for (const fact of item.facts) {
        if (fact.label === "Ochrana proti vodě") { if (!fact.value.startsWith("bez") && !fact.value.includes("neuveden")) out.push(fact.value); }
        else if (fact.value === "ano") out.push(fact.label);
      }
      const color = item.facts.find(fact => fact.label === "Barva");
      if (color) out.unshift(color.value);
      return out.slice(0, 3).map(capital);
    }
    function mediaBox(item, note) {
      const picture = config.images && item.images && item.images.length ? safeUrl(item.images[0]) : "";
      if (picture) return el("div", { class: "media photo" }, el("img", { src: picture, alt: "", loading: "lazy", referrerpolicy: "no-referrer", decoding: "async" }));
      return el("div", { class: "media" }, icon(ICON_FOR[item.category] || item.category), note ? el("span", { class: "media-note", text: note }) : null);
    }
    function whyLine(item) {
      if (!item.why || !item.why.length) return null;
      return el("p", { class: "why-line" }, icon("check"), el("span", { text: item.why.map(capital).join(" · ") }));
    }
    function stockLine(item) {
      const variant = item.variant || {};
      return el("p", { class: "availability" + (inStock(variant) ? " in-stock" : "") }, (variant.size ? "Vel. " + variant.size + " · " : "") + availText(variant));
    }
    function toggleCompare(item) {
      if (compared.has(item.id)) compared.delete(item.id);
      else if (compared.size < COMPARE) compared.set(item.id, item);
      else { announce("Porovnat lze nejvýše " + COMPARE + " výrobky."); return; }
      render("compare-" + item.id, { skipImpression: true });
    }
    function compareButton(item) {
      const on = compared.has(item.id);
      return el("button", { type: "button", class: "compare-toggle", "aria-pressed": String(on), "data-key": "compare-" + item.id,
        "aria-label": (on ? "Odebrat z porovnání: " : "Přidat do porovnání: ") + item.name, onclick: () => toggleCompare(item) },
        on ? icon("check") : icon("plus"), el("span", { text: on ? "V porovnání" : "Porovnat" }));
    }
    function nameButton(item, extra) {
      return el("button", Object.assign({ type: "button", class: "name", text: shortName(item.name), "data-key": "product-" + item.id, "aria-haspopup": "dialog", onclick: () => openDetail(item) }, extra || {}));
    }
    function card(item) {
      const prices = new Set(item.variants.map(v => v.price_czk).filter(p => p !== null));
      return el("li", { class: "card" },
        mediaBox(item, "ilustrace"),
        el("div", { class: "body" },
          el("p", { class: "card-brand", text: item.brand || "Značka neuvedena" }),
          el("h3", {}, nameButton(item)),
          el("ul", { class: "badges" }, ...badges(item).map(text => el("li", { text }))),
          whyLine(item),
          el("div", { class: "card-foot" },
            el("div", {},
              el("p", { class: "price" + ((item.variant || {}).price_czk == null ? " unknown" : ""), text: priceText((item.variant || {}).price_czk) }),
              prices.size > 1 ? el("p", { class: "hint", text: "Cena podle velikosti" }) : null,
              stockLine(item)),
            compareButton(item))));
    }

    /* ---------- recommendation ---------- */
    function reasonList(reasons, max) {
      return el("ul", { class: "reasons" }, ...reasons.slice(0, max).map(text => el("li", {}, icon("check"), el("span", { text: capital(text) }))));
    }
    function vote(item, value, holder) {
      if (voted.has(item.id)) return;
      voted.add(item.id);
      send({ type: "feedback", product: item.id, value });
      holder.replaceChildren(el("p", { class: "thanks", text: "Díky, uloženo jen lokálně." }));
    }
    function feedback(item) {
      if (!collecting) return null;
      const holder = el("div", { class: "feedback" });
      if (voted.has(item.id)) holder.append(el("p", { class: "thanks", text: "Díky, uloženo jen lokálně." }));
      else holder.append(el("span", { class: "feedback-label", text: "Pomohl výběr?" }),
        el("button", { type: "button", class: "vote", "aria-label": "Užitečné: " + item.name, "data-key": "useful-" + item.id, onclick: () => vote(item, "useful", holder) }, icon("up")),
        el("button", { type: "button", class: "vote", "aria-label": "Neužitečné: " + item.name, "data-key": "not-useful-" + item.id, onclick: () => vote(item, "not_useful", holder) }, icon("down")));
      return holder;
    }
    // The reasons already say where it is in stock; a second, size-specific line would contradict them.
    const mentionsStock = (reco, item) => (reco.reasons[item.id] || []).some(text => /skladem/i.test(text));
    function hero(item, reco) {
      const variant = item.variant || {};
      const prices = new Set(item.variants.map(v => v.price_czk).filter(p => p !== null));
      return el("article", { class: "hero", "aria-labelledby": id + "-hero-name" },
        mediaBox(item, "ilustrace kategorie"),
        el("div", { class: "hero-body" },
          el("p", { class: "badge" + (reco.mode === "exact" ? " exact" : ""), text: reco.heading }),
          el("p", { class: "card-brand", text: item.brand || "Značka neuvedena" }),
          el("h3", { class: "hero-name", id: id + "-hero-name" }, nameButton(item)),
          reasonList(reco.reasons[item.id] || [], 3),
          el("div", { class: "hero-buy" },
            el("div", {},
              el("p", { class: "price big" + (variant.price_czk == null ? " unknown" : ""), text: priceText(variant.price_czk) }),
              prices.size > 1 ? el("p", { class: "hint", text: "Cena se liší podle velikosti" }) : null,
              mentionsStock(reco, item) ? null : stockLine(item)),
            el("div", { class: "hero-actions" },
              el("button", { type: "button", class: "primary", "data-key": "hero-detail", "aria-haspopup": "dialog", text: "Zobrazit detail", onclick: () => openDetail(item) }),
              compareButton(item))),
          feedback(item)));
    }
    function alternative(item, reco) {
      const tag = reco.labels[item.id];
      return el("article", { class: "alt" },
        mediaBox(item, ""),
        el("div", { class: "alt-body" },
          tag ? el("p", { class: "tag", text: tag }) : null,
          el("p", { class: "card-brand", text: item.brand || "Značka neuvedena" }),
          el("h3", {}, nameButton(item)),
          reasonList(reco.reasons[item.id] || [], 2),
          el("div", { class: "alt-foot" },
            el("p", { class: "price" + ((item.variant || {}).price_czk == null ? " unknown" : ""), text: priceText((item.variant || {}).price_czk) }),
            mentionsStock(reco, item) ? null : stockLine(item)),
          feedback(item)));
    }
    function complementBlock(reco) {
      if (!reco.complements || !reco.complements.length) return null;
      const list = el("ul", { class: "complements", id: id + "-complements", hidden: true }, ...reco.complements.map(item =>
        el("li", { class: "complement" },
          el("div", { class: "media small" }, icon(ICON_FOR[item.category] || item.category)),
          el("div", {},
            el("p", { class: "card-brand", text: item.relation }),
            el("p", { class: "complement-name", text: shortName(item.name) }),
            el("p", { class: "hint", text: item.price_from === null ? "Cena neuvedena" : "od " + money(item.price_from) })))));
      const toggle = el("button", { type: "button", class: "link", "aria-expanded": "false", "aria-controls": id + "-complements", "data-key": "complements",
        text: "Hodí se k tomu (" + reco.complements.length + ")", onclick: () => {
          list.hidden = !list.hidden;
          toggle.setAttribute("aria-expanded", String(!list.hidden));
        } });
      return el("section", { class: "complement-block" }, toggle, list,
        el("p", { class: "hint", text: "Jen podle vazby uvedené v katalogu" + (data.dataset === "synthetic" ? " (v ukázce smyšlené vazby)" : "") + ". Kompatibilitu ani vhodnost nedomýšlíme." }));
    }
    function recommendationView(reco) {
      const byId = new Map(data.results.map(item => [item.id, item]));
      const primary = byId.get(reco.primary);
      const alts = reco.alternatives.map(key => byId.get(key)).filter(Boolean);
      const neutral = reco.mode === "neutral";
      const block = neutral
        ? el("section", { class: "reco neutral", "aria-label": reco.heading },
            el("p", { class: "badge quiet", text: reco.heading }),
            el("div", { class: "alts three" }, ...[primary].concat(alts).map(item => alternative(item, reco))))
        : el("section", { class: "reco", "aria-label": "Doporučení" },
            el("div", { class: "reco-grid" + (alts.length ? "" : " single") }, hero(primary, reco),
              alts.length ? el("div", { class: "alts" }, el("p", { class: "alts-title", text: "Alternativy" }), ...alts.map(item => alternative(item, reco))) : null));
      return [block, complementBlock(reco)];
    }
    function showAllBar() {
      const total = data.total_confirmed;
      // Kept even when all matches are already visible: the full list brings filters, sorting and comparison.
      if (total <= 1) return el("p", { class: "all-note hint", text: "Jiný výrobek všechny podmínky nesplňuje." });
      return el("div", { class: "all-bar" },
        el("button", { type: "button", class: "show-all", "data-key": "show-all", onclick: () => { expanded = true; send({ type: "expand_all" }); render("title"); } },
          el("span", { text: allText(total) }), icon("arrow")),
        el("p", { class: "hint", text: "S filtry, řazením a porovnáním." }));
    }

    /* ---------- dialogs ---------- */
    function renderCompareBar() {
      compareBar.hidden = compared.size === 0;
      if (!compared.size) { compareBar.replaceChildren(); return; }
      compareBar.replaceChildren(
        el("p", { text: "K porovnání: " + compared.size + " z " + COMPARE }),
        el("button", { type: "button", class: "primary", "data-key": "compare-open", disabled: compared.size < 2 ? true : null, onclick: openCompare, text: compared.size < 2 ? "Vyberte ještě jeden" : "Porovnat" }),
        el("button", { type: "button", class: "link", "data-key": "compare-clear", text: "Zrušit výběr", onclick: () => { compared.clear(); render("title", { skipImpression: true }); } }));
    }
    function openCompare() {
      const items = [...compared.values()];
      const labels = [];
      for (const item of items) for (const fact of item.facts) if (!labels.includes(fact.label)) labels.push(fact.label);
      const value = (item, label) => { const fact = item.facts.find(f => f.label === label); return fact ? fact.value : "neuvedeno"; };
      const rows = [
        ["Cena", item => priceText((item.variant || {}).price_czk)],
        ["Dostupnost", item => availText(item.variant || {})],
        ["Splňuje vaše podmínky", item => (item.why && item.why.length ? item.why.join(", ") : "–")],
        ...labels.map(label => [label, item => value(item, label)])
      ];
      compareDialog.replaceChildren(el("div", { class: "detail-body" },
        el("div", { class: "detail-head" },
          el("h2", { id: id + "-compare-title", text: "Porovnání výrobků" }),
          el("button", { type: "button", class: "icon-button", "aria-label": "Zavřít porovnání", onclick: () => compareDialog.close() }, icon("close"))),
        el("div", { class: "table-wrap" }, el("table", { class: "compare" },
          el("thead", {}, el("tr", {}, el("td", {}), ...items.map(item => el("th", { scope: "col", text: shortName(item.name) })))),
          el("tbody", {}, ...rows.map(([label, read]) => el("tr", {}, el("th", { scope: "row", text: label }),
            ...items.map(item => el("td", { text: read(item) }))))))),
        el("p", { class: "hint", text: "Jen údaje z katalogu. „neuvedeno“ znamená, že katalog hodnotu neuvádí – nedoplňujeme ji." })));
      compareDialog.showModal();
    }
    compareDialog.addEventListener("close", () => restoreFocus("compare-open"));
    compareDialog.addEventListener("click", event => { if (event.target === compareDialog) compareDialog.close(); });

    function openDetail(item) {
      send({ type: "click", product: item.id });
      const variant = item.variant || {};
      const url = safeUrl(item.url);
      const why = item.why && item.why.length ? item.why.map(label => ({ label })) : data && data.status === "confirmed" ? data.chips : [];
      const close = () => detail.close();
      detail.replaceChildren(el("div", { class: "detail-body" },
        el("div", { class: "detail-head" },
          el("div", {}, el("p", { class: "card-brand", text: item.brand || "Značka neuvedena" }), el("h2", { id: id + "-detail-title", text: shortName(item.name) }), el("p", { class: "hint", text: "Kód " + item.sku })),
          el("button", { type: "button", class: "icon-button", "aria-label": "Zavřít detail", onclick: close }, icon("close"))),
        el("div", { class: "detail-summary" },
          mediaBox(item, "ilustrace kategorie"),
          el("div", {},
            el("p", { class: "price big", text: priceText(variant.price_czk) }),
            el("p", { class: "availability" + (inStock(variant) ? " in-stock" : ""), text: (variant.size ? "Vel. " + variant.size + " · " : "") + availText(variant) }),
            url ? el("a", { class: "primary", href: url, rel: "noopener noreferrer", target: "_blank", text: "Zobrazit v obchodě" }) : el("p", { class: "hint", text: "Odkaz na výrobek v katalogu není." }))),
        why.length ? el("section", {}, el("h3", { text: "Ověřeno pro vaše hledání" }), el("ul", { class: "why" }, ...why.map(c => el("li", {}, icon("check"), el("span", { text: capital(c.label) }))))) : null,
        el("section", {}, el("h3", { text: "Parametry z katalogu" }),
          item.facts.length ? el("dl", {}, ...item.facts.flatMap(f => [el("dt", { text: f.label }), el("dd", { text: f.value })])) : el("p", { class: "hint", text: "Katalog k výrobku neuvádí žádné ověřené parametry." }),
          el("p", { class: "hint", text: "Co tu chybí, katalog neuvádí. Certifikaci ani kompatibilitu nedomýšlíme." })),
        item.variants.length ? el("section", {}, el("h3", { text: "Varianty" }), el("div", { class: "table-wrap" }, el("table", {},
          el("thead", {}, el("tr", {}, ...["Velikost", "Cena", "Sklad"].map(t => el("th", { scope: "col", text: t })))),
          el("tbody", {}, ...item.variants.map(v => el("tr", {}, el("td", { text: v.size || "–" }), el("td", { text: priceText(v.price_czk) }), el("td", { text: v.stock_qty === null && v.availability ? AVAILABILITY[v.availability] : stockText(v.stock_qty) }))))))) : null));
      detail.dataset.opener = "product-" + item.id;
      detail.showModal();
    }
    detail.addEventListener("close", () => restoreFocus(detail.dataset.opener));
    detail.addEventListener("click", event => { if (event.target === detail) detail.close(); });

    /* ---------- questions ---------- */
    function answer(option) {
      // An answer that adds words (a rider count) extends the customer's own text; nothing is removed.
      if (option.query && option.query !== state.q && option.query.indexOf(state.q.replace(/[\s.?!]+$/, "")) === 0) {
        state.q = option.query;
        input.value = option.query;
      }
      send({ type: "clarification", value: option.choose || "answer" });
      state.choose = option.choose;
      state.drop = option.drop;
      expanded = false; // Filters the customer set stay; an answer only adds.
      run("title");
    }
    function clarification() {
      const options = data.suggestions.map((option, i) => el("li", {},
        el("button", { type: "button", class: "answer", "data-key": "answer-" + i, onclick: () => answer(option) },
          el("span", { class: "answer-label", text: option.answer || "Ano, hledám " + option.label }),
          el("span", { class: "answer-meta", text: countText(option.verified_count) }),
          option.confirmation ? el("span", { class: "answer-note", text: option.confirmation }) : null,
          icon("arrow"))));
      const relax = data.relax;
      const browse = data.status === "out_of_domain" || data.status === "model_unavailable" || (data.status === "ambiguous_intent" && !options.length);
      const ask = data.question && data.question !== data.message ? data.question : "";
      return el("div", {},
        el("section", { class: "panel question " + data.status },
          el("p", { class: "eyebrow", text: HEADINGS[data.status] || "Potřebujeme to upřesnit" }),
          el("h2", { class: "panel-title title", tabindex: "-1", "data-key": "title", text: ask || data.message }),
          ask ? el("p", { class: "panel-text", text: data.message }) : null,
          options.length ? el("ul", { class: "answers" }, ...options) : null,
          options.length ? el("p", { class: "hint", text: "Jen se ptáme. Výrobky ukážeme až po vaší volbě." }) : null,
          relax ? el("div", { class: "relax" },
            el("button", { type: "button", class: "secondary", "data-key": "relax", text: "Hledat bez: " + relax.words.join(", "), onclick: () => { state.drop = relax.drop; run("title"); } }),
            el("p", { class: "hint", text: "Tuto část požadavku pak neověříme. Ostatní podmínky platí dál." })) : null,
          el("button", { type: "button", class: "link", text: "Upravit dotaz", "data-key": "edit", onclick: () => input.focus() })),
        browse ? quickSearches("Můžete začít i takto") : null);
    }

    function sortControl() {
      const select = el("select", { id: id + "-sort", "data-key": "sort", onchange: event => setFilter("sort", event.target.value === "relevance" ? "" : event.target.value) },
        ...[["relevance", "Doporučené"], ["price_asc", "Nejlevnější"], ["price_desc", "Nejdražší"]].map(([value, label]) => el("option", { value, text: label })));
      select.value = data.sort;
      return el("div", { class: "sort" }, el("label", { class: "sr", for: id + "-sort", text: "Řazení" }), select);
    }

    function renderSheet(panel) {
      if (!sheet.open) return;
      if (!panel) { sheet.close(); return; }
      const scroll = sheet.scrollTop;
      sheet.replaceChildren(
        el("div", { class: "sheet-head" }, el("h2", { class: "title", tabindex: "-1", text: "Filtry" }), el("button", { type: "button", class: "icon-button", "aria-label": "Zavřít filtry", onclick: () => sheet.close() }, icon("close"))),
        panel,
        el("div", { class: "sheet-foot" }, el("button", { type: "button", class: "primary", text: "Zobrazit " + countText(data.total_confirmed), onclick: () => sheet.close() })));
      sheet.scrollTop = scroll;
    }
    sheet.addEventListener("close", () => restoreFocus("open-filters"));

    /* ---------- one answer ---------- */
    function render(focusKey, how) {
      clearTimeout(loadingTimer);
      const confirmed = data.status === "confirmed";
      // Kept across "Načíst další" (the appended answer carries the first page's recommendation).
      const reco = confirmed ? data.recommendation || null : null;
      // The server gives no recommendation for an explicit price sort; filters only narrow it.
      const recommend = reco && !expanded;
      const corrections = data.understood.corrections;
      const parts = [];
      if (corrections.length) parts.push(el("p", { class: "correction", text: "Opravili jsme překlep: " + corrections.map(c => "„" + c.from + "“ → „" + c.to + "“").join(", ") }));
      if (recommend) {
        parts.push(el("header", { class: "reply" },
          data.intents && data.intents.length ? el("p", { class: "understood" }, el("span", { class: "understood-label", text: "Rozumíme: " }), el("span", { text: "hledáte " + data.intents.join(" a ") + "." })) : null,
          el("h2", { class: "lead title", tabindex: "-1", "data-key": "title", text: reco.summary }),
          chipBar()));
        parts.push(...recommendationView(reco));
        parts.push(showAllBar());
      } else {
        if (confirmed && reco) parts.push(el("button", { type: "button", class: "back", "data-key": "back", onclick: () => { expanded = false; render("title"); } }, icon("back"), el("span", { text: "Zpět na doporučení" })));
        if (confirmed && data.intents && data.intents.length)
          parts.push(el("p", { class: "understood" }, el("span", { class: "understood-label", text: "Rozumíme: " }), el("span", { text: "hledáte " + data.intents.join(" a ") + "." })));
        parts.push(chipBar());
        if (!confirmed) parts.push(clarification());
        const panel = filterPanel("-side");
        if (confirmed || panel) {
          const results = el("div", { class: "results" });
          if (confirmed) {
            results.append(el("ul", { class: "grid" }, ...data.results.map(card)));
            if (data.results.length < data.total_confirmed) {
              const more = paged ? data.results.length < LOADABLE : state.limit < MAX;
              results.append(el("div", { class: "more" },
                el("p", { class: "hint", text: "Zobrazeno " + data.results.length + " z " + data.total_confirmed + (more ? "" : ". Upřesněte hledání filtry.") }),
                more ? el("button", { type: "button", class: "secondary", "data-key": "more", text: "Načíst další", onclick: () => {
                  if (paged) { state.offset = data.results.length; state.limit = PAGE; run("more", true); }
                  else { state.limit = MAX; run("title"); }
                } }) : null));
            }
          }
          const toolbar = el("div", { class: "toolbar" },
            el("h2", { class: "count title", tabindex: "-1", "data-key": confirmed ? "title" : null, text: countText(data.total_confirmed) }),
            panel ? el("button", { type: "button", class: "secondary open-filters", "data-key": "open-filters", "aria-haspopup": "dialog", onclick: () => { sheet.showModal(); renderSheet(filterPanel("-sheet")); } }, icon("filter"), "Filtry") : null,
            confirmed ? sortControl() : null);
          parts.push(toolbar); // Filters stay reachable when they exclude everything.
          parts.push(el("div", { class: "layout" + (panel ? " with-filters" : "") }, panel ? el("aside", { "aria-label": "Filtry" }, panel) : null, results));
        }
      }
      const notices = data.notices.slice();
      if (notices.length) parts.push(el("ul", { class: "notices" }, ...notices.map(text => el("li", { text }))));
      view.replaceChildren(...parts.filter(Boolean));
      renderCompareBar();
      renderSheet(sheet.open ? filterPanel("-sheet") : null);
      restoreFocus(focusKey);
      announce(confirmed ? (recommend ? reco.summary : countText(data.total_confirmed)) : data.message + " " + (data.question === data.message ? "" : data.question));
      if (confirmed && !(how && how.skipImpression)) {
        const byId = new Map(data.results.map(item => [item.id, item]));
        impression(recommend ? [reco.primary].concat(reco.alternatives).map(key => byId.get(key)).filter(Boolean) : data.results, 0);
      }
      if (openAfterSearch) {
        const item = data.results.find(r => r.id === openAfterSearch);
        openAfterSearch = "";
        if (item) openDetail(item);
      }
    }

    renderHome();
    return {
      theme, setTheme(value) { themeChoice = value; applyTheme(); }, search: submit,
      // Local demo only: the page switches collection on after a visible opt-in.
      setCollecting(on) { collecting = Boolean(on) && Boolean(config.eventsEndpoint); if (data && data.status === "confirmed") render("", {}); },
      collecting() { return collecting; }
    };
  }

  return { mount };
})();
