/* SOCIAI 0.6.5 shopping advisor – shared core for the two storefront prototypes (A overlay, B advisor).
 * Framework-free. All server text is written with textContent; no markup is parsed.
 * Every product shown here comes from the strict search API. Partial matches and grouped previews
 * come from the separate `advisor` field and are labelled as such; they never join confirmed results. */
"use strict";
window.SociaiCore = (function () {
  const SVG = "http://www.w3.org/2000/svg";
  const PAGE = 24;
  const ICONS = {
    search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-5-5",
    close: "M6 6l12 12M18 6L6 18",
    check: "M5 12l5 5L19 7",
    unknown: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.4M12 16.8h.01",
    arrow: "M5 12h14M13 6l6 6-6 6",
    back: "M19 12H5M11 6l-6 6 6 6",
    chat: "M4 5h16v11H9l-5 4z",
    send: "M4 12l16-8-6 16-2.5-6.5z",
    info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 8h.01",
    cart: "M3 4h2l2.4 11h10.2L20 7H7M10 20h.01M17 20h.01",
    user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0",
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
  const ICON_FOR = { modular: "helmet", integral: "helmet", open: "helmet", brake_pads: "part", chain_kit: "part", oil_filter: "part" };
  const FILTER_OF = { price_max: "price_max", size: "size", color: "color", brand: "brand", in_stock: "stock" };

  function el(tag, attributes, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes || {})) {
      if (value === false || value === null || value === undefined) continue;
      if (name === "class") node.className = value;
      else if (name === "text") node.textContent = value;
      else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
      else node.setAttribute(name, value === true ? "" : value);
    }
    for (const child of children.flat()) if (child !== null && child !== undefined && child !== false) node.append(child);
    return node;
  }
  function icon(name, extra) {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", "ic" + (extra ? " " + extra : ""));
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", ICONS[name] || ICONS.part);
    svg.append(path);
    return svg;
  }

  const money = value => Number(value).toLocaleString("cs-CZ", { maximumFractionDigits: 0 }) + " Kč";
  const plural = (n, one, few, many) => n === 1 ? one : n >= 2 && n <= 4 ? few : many;
  const matches = n => n + " " + plural(n, "ověřená shoda", "ověřené shody", "ověřených shod");
  const allText = n => n === 1 ? "Zobrazit výsledek" : "Zobrazit " + plural(n, "", "všechny " + n + " výsledky", "všech " + n + " výsledků");
  const capital = text => text ? text.charAt(0).toUpperCase() + text.slice(1) : "";
  const shortName = name => name.replace(/\s*\[DEMO\]\s*$/, "");
  const inStock = v => (v.stock_qty || 0) > 0 || v.availability === "in_stock";
  function stockText(v) {
    if (!v) return "Dostupnost neuvedena";
    if (v.stock_qty === null || v.stock_qty === undefined) {
      return { in_stock: "Skladem", on_order: "Na objednávku", out_of_stock: "Není skladem" }[v.availability] || "Dostupnost neuvedena";
    }
    return v.stock_qty > 0 ? "Skladem" : "Není skladem";
  }

  /* Accent from the merchant settings, kept readable (WCAG 4.5:1) on white. */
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
  function applyAccent(accent) {
    const base = /^#[0-9a-fA-F]{6}$/.test(accent || "") ? accent : "#a8440f";
    let text = base;
    for (let step = 1; step <= 20 && contrast(text, "#ffffff") < 4.6; step++) text = mix(base, "#000000", step / 20);
    const on = contrast(base, "#ffffff") >= contrast(base, "#111111") ? "#ffffff" : "#111111";
    const root = document.documentElement.style;
    root.setProperty("--accent", base);
    root.setProperty("--accent-text", text);
    root.setProperty("--on-accent", on);
    root.setProperty("--accent-soft", mix(base, "#ffffff", 0.9));
  }

  async function loadConfig() {
    let config = { name: "Ukázkový obchod", tagline: "", accent: "#a8440f", dataset: "synthetic", events: false };
    try {
      const reply = await fetch("/next/demo/config.json");
      if (reply.ok) config = Object.assign(config, await reply.json());
    } catch (error) { /* The first search reports an unreachable server. */ }
    applyAccent(config.accent);
    for (const node of document.querySelectorAll("[data-brand-name]")) node.textContent = config.name;
    for (const node of document.querySelectorAll("[data-brand-tagline]")) node.textContent = config.tagline || "";
    return config;
  }

  /* ---------- search state and API ---------- */
  // A request is the customer's text plus their explicit answers. Learning and events stay off here.
  function blank(q) { return { q: q || "", choose: "", drop: [], filters: {}, owned: "", offset: 0, limit: PAGE }; }
  function fromAction(action, base) {
    return { q: action.query, choose: action.choose || "", drop: (action.drop || []).slice(),
      filters: Object.assign({}, action.filters || {}), owned: action.owned || "", offset: 0, limit: (base && base.limit) || PAGE };
  }
  function params(state) {
    const query = new URLSearchParams({ q: state.q, limit: String(state.limit || PAGE) });
    if (state.offset) query.set("offset", String(state.offset));
    if (state.choose) query.set("choose", state.choose);
    if (state.owned) query.set("owned", state.owned);
    for (const item of state.drop) query.append("drop", item);
    for (const [name, value] of Object.entries(state.filters)) if (value) query.set(name, value);
    return query.toString();
  }
  function client() {
    let controller = null;
    let sequence = 0;
    return {
      // Resolves to the reply, or to null when a newer request replaced this one.
      async search(state) {
        if (controller) controller.abort();
        controller = new AbortController();
        const mine = ++sequence;
        try {
          const reply = await fetch("/next/v1/search?" + params(state), { signal: controller.signal });
          const body = await reply.json().catch(() => ({}));
          if (mine !== sequence) return null;
          if (!reply.ok) throw new Error(body.error || "Server odpověděl chybou.");
          return body;
        } catch (error) {
          if (mine !== sequence || error.name === "AbortError") return null;
          throw error instanceof TypeError ? new Error("Server neodpovídá. Zkontrolujte, že běží.") : error;
        }
      },
      cancel() { sequence++; if (controller) controller.abort(); }
    };
  }
  async function suggest(text, signal) {
    const reply = await fetch("/next/v1/suggest?q=" + encodeURIComponent(text), { signal });
    return reply.ok ? reply.json() : { completions: [] };
  }

  /* ---------- products ---------- */
  function media(item, size) {
    return el("div", { class: "pm" + (size ? " pm-" + size : ""), role: "img", "aria-label": "Ilustrace kategorie, ne fotografie výrobku" },
      icon(ICON_FOR[item.category] || item.category), size === "sm" ? null : el("span", { class: "pm-note", text: "ilustrace" }));
  }
  function priceNode(item) {
    const variant = item.variant || {};
    const prices = new Set((item.variants || []).map(v => v.price_czk).filter(p => p !== null && p !== undefined));
    return el("p", { class: "price" },
      el("span", { class: variant.price_czk == null ? "unknown" : "", text: variant.price_czk == null ? "Cena neuvedena" : money(variant.price_czk) }),
      prices.size > 1 ? el("span", { class: "price-note", text: variant.size ? "vel. " + variant.size : "podle velikosti" }) : null);
  }
  function stockNode(item) {
    const variant = item.variant || {};
    return el("p", { class: "stock" + (inStock(variant) ? " yes" : "") }, el("span", { class: "dot", "aria-hidden": "true" }),
      el("span", { text: stockText(variant) + (variant.size && !inStock(variant) && variant.stock_qty === 0 ? " ve vel. " + variant.size : "") }));
  }
  // Verified: from catalogue checks. Unverified: named suitability the catalogue does not state.
  function evidence(verified, unverified) {
    const rows = [];
    for (const text of verified || []) rows.push(el("li", { class: "ev ok" }, icon("check"), el("span", { text: capital(text) })));
    for (const text of unverified || []) rows.push(el("li", { class: "ev no" }, icon("unknown"), el("span", { text: capital(text) + " – neověřeno" })));
    return rows.length ? el("ul", { class: "evidence" }, ...rows) : null;
  }
  function product(item, options) {
    const o = Object.assign({ size: "", label: "", reasons: null, unverified: null, onOpen: null }, options);
    const reasons = o.reasons || item.why || [];
    return el("article", { class: "prod" + (o.size ? " prod-" + o.size : "") },
      media(item, o.size === "row" || o.size === "mini" ? "sm" : ""),
      el("div", { class: "prod-body" },
        o.label ? el("p", { class: "prod-label", text: o.label }) : null,
        el("p", { class: "prod-brand", text: item.brand || "Značka neuvedena" }),
        el("h3", { class: "prod-name" }, el("button", { type: "button", class: "prod-open", text: shortName(item.name), "aria-haspopup": "dialog",
          onclick: () => o.onOpen && o.onOpen(item) })),
        evidence(reasons.slice(0, o.size === "mini" ? 1 : 3), o.unverified),
        el("div", { class: "prod-foot" }, priceNode(item), stockNode(item))));
  }

  function detailDialog() {
    const dialog = el("dialog", { class: "detail", "aria-labelledby": "detail-title" });
    dialog.addEventListener("click", event => { if (event.target === dialog) dialog.close(); });
    document.body.append(dialog);
    return function open(item) {
      const facts = (item.facts || []).map(f => el("div", { class: "fact" }, el("dt", { text: f.label }), el("dd", { text: f.value })));
      const variants = (item.variants || []).map(v => el("tr", {},
        el("td", { text: v.size || "–" }), el("td", { text: v.price_czk == null ? "neuvedena" : money(v.price_czk) }), el("td", { text: stockText(v) })));
      dialog.replaceChildren(
        el("div", { class: "detail-head" },
          el("div", {}, el("p", { class: "prod-brand", text: item.brand || "Značka neuvedena" }), el("h2", { id: "detail-title", text: shortName(item.name) })),
          el("button", { type: "button", class: "icon-btn", "aria-label": "Zavřít detail", onclick: () => dialog.close() }, icon("close"))),
        el("div", { class: "detail-body" },
          media(item, ""),
          el("div", {},
            evidence(item.why || [], item.unverified || []),
            el("h3", { class: "detail-sub", text: "Údaje z katalogu" }),
            facts.length ? el("dl", { class: "facts" }, ...facts) : el("p", { class: "muted", text: "Katalog další údaje neuvádí." }),
            variants.length ? el("table", { class: "variants" },
              el("thead", {}, el("tr", {}, el("th", { text: "Velikost" }), el("th", { text: "Cena" }), el("th", { text: "Dostupnost" }))),
              el("tbody", {}, ...variants)) : null,
            el("p", { class: "muted small", text: "Smyšlený výrobek ukázkového katalogu. Košík ani objednávka v ukázce nejsou." }))));
      dialog.showModal();
    };
  }

  /* ---------- reading a reply ---------- */
  // The first view: one pick and at most two alternatives, all from confirmed results.
  function picks(data) {
    if (data.status !== "confirmed" || !data.results.length) return null;
    const reco = data.recommendation;
    const byId = new Map(data.results.map(item => [item.id, item]));
    if (reco) {
      const primary = byId.get(reco.primary);
      const alts = reco.alternatives.map(key => byId.get(key)).filter(Boolean);
      if (primary) return { heading: reco.heading, neutral: reco.mode === "neutral", summary: reco.summary, primary, alts,
        reasons: reco.reasons || {}, labels: reco.labels || {}, basis: reco.basis || [] };
    }
    return { heading: "Ověřené shody", neutral: true, summary: matches(data.total_confirmed) + ".",
      primary: data.results[0], alts: data.results.slice(1, 3), reasons: {}, labels: {}, basis: [] };
  }
  function headline(data) {
    const advisor = data.advisor;
    if (advisor && advisor.text) return advisor.text;
    const pick = picks(data);
    if (pick) return pick.summary;
    return data.question && data.question !== data.message ? data.message + " " + data.question : data.message;
  }
  // The conditions we searched by, in the customer's words; removable ones carry an action.
  function conditions(data, state, run) {
    const chips = (data.chips || []).map(chip => el("li", { class: "cond" + (chip.source === "filter" ? " filter" : "") },
      el("span", { text: chip.label }),
      chip.removable ? el("button", { type: "button", class: "cond-x", "aria-label": "Zrušit podmínku " + chip.label, onclick: () => {
        const next = Object.assign({}, state, { offset: 0, filters: Object.assign({}, state.filters), drop: state.drop.slice() });
        if (chip.source === "filter") delete next.filters[FILTER_OF[chip.key.split(":")[0]]];
        else next.drop.push(chip.key);
        run(next, "Bez podmínky: " + chip.label);
      } }, icon("close")) : null));
    const removed = (data.removed || []).map(item => el("li", { class: "cond removed" },
      el("s", { text: item.label }),
      el("button", { type: "button", class: "cond-undo", text: "Vrátit", "aria-label": "Vrátit podmínku " + item.label,
        onclick: () => run(Object.assign({}, state, { offset: 0, drop: state.drop.filter(key => key !== item.key) }), "Vrátit: " + item.label) })));
    if (!chips.length && !removed.length) return null;
    return el("ul", { class: "conds", "aria-label": "Hledáme podle" }, ...chips, ...removed);
  }
  // Collapsible technical rationale: never in the way of the answer.
  function rationale(data, pick) {
    const rows = [];
    if (pick && pick.basis.length) rows.push(el("li", { text: "Výběr: " + pick.basis.join("; ") + "." }));
    const understood = data.understood || {};
    if ((understood.unresolved || []).length) rows.push(el("li", { text: "Neověřitelná slova: " + understood.unresolved.join(", ") + "." }));
    for (const c of understood.corrections || []) rows.push(el("li", { text: "Oprava překlepu: „" + c.from + "“ → „" + c.to + "“." }));
    rows.push(el("li", { text: "Zobrazujeme jen výrobky, u kterých katalog potvrzuje všechny vaše podmínky. Nic jsme neuvolnili bez vašeho pokynu." }));
    for (const text of data.notices || []) rows.push(el("li", { text }));
    return el("details", { class: "rationale" }, el("summary", { text: "Jak jsme vybírali" }), el("ul", {}, ...rows));
  }

  /* ---------- advisor blocks (shared by both presentations) ---------- */
  function actionButton(action, run, kind) {
    return el("button", { type: "button", class: kind || "chip-btn", onclick: () => run(fromAction(action), action.label) },
      el("span", { text: action.label }),
      action.count != null && action.label.indexOf(String(action.count)) < 0 ? el("span", { class: "count", text: String(action.count) }) : null);
  }
  function legend() {
    return el("p", { class: "legend" },
      el("span", { class: "ev ok" }, icon("check"), el("span", { text: "ověřeno z katalogu" })),
      el("span", { class: "ev no" }, icon("unknown"), el("span", { text: "katalog neuvádí – neověřeno" })));
  }
  function ownedForm(advisor, run) {
    const ask = advisor.ask_model;
    const input = el("input", { type: "text", id: "owned-" + advisor.topic, maxlength: "80", autocomplete: "off", placeholder: ask.placeholder });
    const form = el("form", { class: "owned-form", onsubmit: event => {
      event.preventDefault();
      event.stopPropagation();
      const value = input.value.trim();
      if (!value) { input.focus(); return; }
      run({ q: ask.query, choose: "", drop: [], filters: Object.assign({}, ask.filters), owned: value, offset: 0, limit: PAGE }, "Mám " + value);
    } },
      el("label", { for: "owned-" + advisor.topic, text: ask.label }),
      el("div", { class: "owned-row" }, input, el("button", { type: "submit", class: "btn", text: "Ověřit v katalogu" })));
    return form;
  }
  function ownedResult(owned, run) {
    if (!owned) return null;
    return el("div", { class: "owned-result " + owned.status, role: "status" },
      owned.name ? el("p", { class: "owned-name", text: shortName(owned.name) }) : null,
      owned.facts ? el("dl", { class: "facts compact" }, ...owned.facts.map(f => el("div", { class: "fact" }, el("dt", { text: f.label }), el("dd", { text: f.value })))) : null,
      el("p", { text: owned.text }),
      owned.choices ? el("div", { class: "chip-row" }, ...owned.choices.map(a => actionButton(Object.assign({}, a, { label: shortName(a.label) }), run))) : null);
  }
  /* Renders `advisor` into blocks. ctx: {run, open, compact, ownedInline}. Returns a list of nodes. */
  function advisorBlocks(advisor, ctx) {
    if (!advisor) return [];
    const out = [];
    const run = ctx.run;
    if (advisor.kind === "owned_problem") {
      out.push(el("section", { class: "adv-card" },
        el("h3", { class: "adv-title", text: "Co zkusit hned" }),
        el("ol", { class: "tips" }, ...advisor.tips.map(t => el("li", { text: t }))),
        el("p", { class: "muted small", text: advisor.tips_note })));
      out.push(el("section", { class: "adv-card" },
        el("h3", { class: "adv-title", text: "Ověříme vaši " + (advisor.topic === "wet_gloves" ? "rukavici" : "helmu") }),
        ctx.ownedInline === false ? el("p", { class: "muted", text: "Napište značku a model do zprávy níže." }) : ownedForm(advisor, run),
        ownedResult(advisor.owned, run),
        advisor.notice ? el("p", { class: "muted small", text: advisor.notice }) : null));
      if (advisor.actions.length) out.push(el("div", { class: "adv-actions" }, el("p", { class: "muted small", text: "Chcete raději novou?" }),
        ...advisor.actions.map(a => actionButton(a, run, "btn-secondary"))));
    } else if (advisor.kind === "partial") {
      out.push(el("section", { class: "adv-card partial" },
        el("div", { class: "split" },
          el("div", {}, el("p", { class: "split-h", text: "Ověříme z katalogu" }), evidence(advisor.verified, [])),
          el("div", {}, el("p", { class: "split-h", text: "Katalog neuvádí" }), evidence([], advisor.unverified))),
        advisor.items.length ? el("h3", { class: "adv-title", text: advisor.items_note }) : null,
        advisor.items.length ? el("div", { class: ctx.compact ? "stack" : "row3" }, ...advisor.items.map(item => product(item, {
          size: ctx.compact ? "row" : "", reasons: item.why, unverified: item.unverified, onOpen: ctx.open }))) : null,
        advisor.budget.length ? el("div", { class: "budget" }, el("p", { class: "muted", text: "Jaký máte rozpočet?" }),
          el("div", { class: "chip-row" }, ...advisor.budget.map(a => actionButton(a, run)))) : null,
        advisor.actions.length ? el("div", { class: "adv-actions" }, ...advisor.actions.map(a => actionButton(a, run, "btn-secondary"))) : null));
    } else if (advisor.kind === "situation" || advisor.kind === "groups") {
      const groups = advisor.groups.map(group => el("section", { class: "group" },
        el("div", { class: "group-head" },
          el("h3", { class: "adv-title" }, el("span", { text: group.title }), el("span", { class: "count", text: String(group.total) })),
          group.note ? el("p", { class: "muted small", text: capital(group.note) }) : null),
        el("div", { class: "stack mini" }, ...group.items.slice(0, (ctx.groupItems || {})[advisor.kind] || 3).map(item => product(item, { size: "mini", onOpen: ctx.open }))),
        actionButton(group.action, run, "link-btn")));
      out.push(el("div", { class: advisor.kind === "groups" ? "groups two" : "groups" }, ...groups));
      if (advisor.actions.length) out.push(el("div", { class: "adv-actions" }, ...advisor.actions.map(a => actionButton(a, run, "btn-secondary"))));
      if (advisor.notice) out.push(el("p", { class: "muted small", text: advisor.notice }));
    }
    return out;
  }
  // Questions and explicit answers of the strict reply (status other than confirmed).
  function answers(data, state, run) {
    const out = [];
    if (data.advisor && data.advisor.kind !== "situation") return out; // the advisor already carries these actions
    const options = (data.suggestions || []).map(option => ({ label: option.answer || capital(option.label), query: option.query,
      choose: option.choose, drop: option.drop, filters: state.filters, count: option.verified_count }));
    if (options.length && !(data.advisor && data.advisor.kind === "situation"))
      out.push(el("div", { class: "chip-row" }, ...options.map(a => actionButton(a, run))));
    if (data.relax && !(data.advisor && data.advisor.kind === "partial")) {
      out.push(el("div", { class: "adv-actions" },
        actionButton({ label: "Hledat bez: " + data.relax.words.join(", "), query: state.q, choose: state.choose, drop: data.relax.drop, filters: state.filters }, run, "btn-secondary"),
        el("p", { class: "muted small", text: "Tuto část požadavku pak neověříme. Ostatní podmínky platí dál." })));
    }
    return out;
  }

  /* ---------- the full list ("Zobrazit všech N") ---------- */
  function resultsView(data, state, ctx) {
    const grid = el("div", { class: "grid" }, ...data.results.map(item => product(item, { onOpen: ctx.open })));
    const sort = el("select", { "aria-label": "Řazení", onchange: event => {
      const filters = Object.assign({}, state.filters);
      if (event.target.value === "relevance") delete filters.sort; else filters.sort = event.target.value;
      ctx.run(Object.assign({}, state, { filters, offset: 0 }), { list: true });
    } }, ...[["relevance", "Doporučené"], ["price_asc", "Nejlevnější"], ["price_desc", "Nejdražší"]].map(([value, label]) => el("option", { value, text: label })));
    sort.value = data.sort || "relevance";
    const stockBox = el("input", { type: "checkbox", id: "f-stock", onchange: event => {
      const filters = Object.assign({}, state.filters);
      if (event.target.checked) filters.stock = "1"; else delete filters.stock;
      ctx.run(Object.assign({}, state, { filters, offset: 0 }), { list: true });
    } });
    stockBox.checked = Boolean(state.filters.stock);
    const more = data.results.length < data.total_confirmed
      ? el("div", { class: "more" }, el("p", { class: "muted", text: "Zobrazeno " + data.results.length + " z " + data.total_confirmed }),
          el("button", { type: "button", class: "btn-secondary", text: "Načíst další", onclick: () => ctx.more() }))
      : null;
    return el("section", { class: "results", "aria-labelledby": "results-title" },
      el("div", { class: "results-head" },
        ctx.back ? el("button", { type: "button", class: "link-btn back", onclick: ctx.back }, icon("back"), el("span", { text: "Zpět na doporučení" })) : null,
        el("h2", { id: "results-title", tabindex: "-1", text: matches(data.total_confirmed) }),
        el("div", { class: "results-tools" },
          el("label", { class: "check" }, stockBox, el("span", { text: "Jen skladem" })),
          sort)),
      conditions(data, state, next => ctx.run(next, { list: true })),
      grid, more);
  }

  return { el, icon, money, matches, allText, capital, shortName, loadConfig, blank, fromAction, params, client, suggest,
    product, detailDialog, picks, headline, conditions, rationale, advisorBlocks, answers, legend, resultsView, PAGE };
})();
