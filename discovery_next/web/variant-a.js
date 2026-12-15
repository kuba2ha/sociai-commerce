/* Variant A: compact intelligent search overlay in the storefront header.
 * Typing shows completions; a pause or Enter shows the answer: one pick and up to two alternatives,
 * or the advisor's grouped/partial/support answer. "Zobrazit všech N" opens the full list in the page. */
"use strict";
(async function () {
  const C = window.SociaiCore;
  const { el, icon } = C;
  const CATEGORIES = [["Helmy", "helmy", "helmet"], ["Bundy", "bundy", "jacket"], ["Kalhoty", "kalhoty", "pants"], ["Rukavice", "rukavice", "gloves"],
    ["Boty", "boty", "boots"], ["Interkomy", "interkom", "intercom"], ["Pláštěnky", "pláštěnka", "rainwear"], ["Brašny a kufry", "brašna", "luggage"]];
  const EXAMPLES = ["Mlží se mi plexi na helmě", "Chci helmu na dálnici a nosím brýle", "Chci jezdit v dešti", "Pánská nebo dámská bunda",
    "Mrznou mi prsty na motorce", "Boty velikost 44 do 4000 Kč"];
  await C.loadConfig();
  const api = C.client();
  const openDetail = C.detailDialog();
  const input = document.getElementById("q");
  const form = document.getElementById("search-form");
  const overlay = document.getElementById("overlay");
  const backdrop = document.getElementById("backdrop");
  const header = document.getElementById("header");
  const store = document.getElementById("store");
  const host = document.getElementById("results-host");
  let state = C.blank();
  let data = null;
  let completions = [];
  let typingTimer = 0;
  let suggestTimer = 0;
  let suggestController = null;
  let busy = false;
  let listData = null;
  let escaped = false; // Esc returns focus to the field without reopening the panel

  for (const [label, q, picture] of CATEGORIES) {
    document.getElementById("cats").append(el("button", { type: "button", text: label, onclick: () => searchText(q) }));
    document.getElementById("tiles").append(el("button", { type: "button", onclick: () => searchText(q) }, icon(picture), el("span", { text: label })));
  }

  /* ---------- open / close ---------- */
  function place() {
    // Mobile: the panel fills the screen under the sticky header; desktop: a dropdown under the field.
    overlay.style.setProperty("--top", Math.round(header.getBoundingClientRect().bottom) + "px");
  }
  function open() {
    if (!overlay.hidden) return;
    place();
    overlay.hidden = false;
    backdrop.hidden = false;
    input.setAttribute("aria-expanded", "true");
    document.body.classList.add("ov-open");
    if (!data && !input.value.trim()) renderIdle();
  }
  function close() {
    overlay.hidden = true;
    backdrop.hidden = true;
    input.setAttribute("aria-expanded", "false");
    document.body.classList.remove("ov-open");
  }
  window.addEventListener("resize", () => { if (!overlay.hidden) place(); });
  backdrop.addEventListener("click", close);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !overlay.hidden && !document.querySelector("dialog[open]")) {
      event.preventDefault(); // a search field would also clear the text and reopen the panel
      close();
      escaped = document.activeElement !== input;
      input.focus();
    }
  });
  document.addEventListener("click", event => {
    const inside = form.contains(event.target) || overlay.contains(event.target) || !event.target.isConnected || event.target.closest("dialog");
    if (!overlay.hidden && !inside) close();
  });
  input.addEventListener("click", open);
  input.addEventListener("focus", () => { if (!escaped) open(); escaped = false; });

  /* ---------- typing ---------- */
  input.addEventListener("input", () => {
    open();
    const text = input.value;
    clearTimeout(typingTimer);
    clearTimeout(suggestTimer);
    if (!text.trim()) { api.cancel(); data = null; renderIdle(); return; }
    suggestTimer = setTimeout(() => loadCompletions(text), 120);
    // Search as you type after a short pause; Enter searches at once.
    if (text.trim().length >= 3) typingTimer = setTimeout(() => run(C.blank(text.trim())), 450);
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    clearTimeout(typingTimer);
    const text = input.value.trim();
    if (!text) { input.focus(); return; }
    open();
    run(C.blank(text));
  });
  async function loadCompletions(text) {
    if (suggestController) suggestController.abort();
    suggestController = new AbortController();
    try {
      const body = await C.suggest(text, suggestController.signal);
      if (input.value !== text) return;
      completions = (body.completions || []).slice(0, 5);
      if (data) renderAnswer(); else renderTyping(); // the last answer stays while the customer types
    } catch (error) { /* completions are optional */ }
  }
  function searchText(text) {
    input.value = text;
    open();
    completions = [];
    run(C.blank(text));
    input.focus();
  }

  /* ---------- search ---------- */
  async function run(next, options) {
    const list = options && options.list;
    state = next;
    busy = true;
    overlay.classList.add("loading");
    host.setAttribute("aria-busy", "true");
    try {
      const body = await api.search(state);
      if (!body) return;
      body.__q = state.q;
      if (list) { listData = body; data = body; renderList(); return; }
      data = body;
      renderAnswer();
    } catch (error) {
      renderError(error.message);
    } finally {
      busy = false;
      overlay.classList.remove("loading");
      host.removeAttribute("aria-busy");
    }
  }
  function act(next) { run(next); }

  /* ---------- views ---------- */
  function side() {
    const parts = [];
    if (completions.length) parts.push(el("div", { class: "ov-block" }, el("p", { class: "ov-h", text: "Návrhy" }),
      el("ul", { class: "ov-list" }, ...completions.map(c => el("li", {}, el("button", { type: "button", class: "ov-sugg", onclick: () => searchText(c.text) },
        icon("search"), el("span", { text: c.text }), c.count ? el("span", { class: "count", text: String(c.count) }) : null))))));
    parts.push(el("div", { class: "ov-block" }, el("p", { class: "ov-h", text: "Kategorie" }),
      el("ul", { class: "ov-list cats-list" }, ...CATEGORIES.slice(0, 6).map(([label, q]) => el("li", {},
        el("button", { type: "button", class: "ov-sugg", onclick: () => searchText(q) }, el("span", { text: label })))))));
    return el("aside", { class: "ov-side", "aria-label": "Návrhy" }, ...parts);
  }
  // The side column only while typing or before the first search; an answer gets the full width.
  function frame(mainParts, foot, withSide) {
    overlay.classList.toggle("wide", !withSide);
    overlay.replaceChildren(el("div", { class: "ov-grid" }, withSide ? side() : null,
      el("div", { class: "ov-main", "aria-live": "polite" }, ...mainParts.filter(Boolean))), foot || "");
  }
  function renderIdle() {
    frame([el("p", { class: "ov-h", text: "Napište vlastními slovy, co potřebujete" }),
      el("ul", { class: "examples" }, ...EXAMPLES.map(q => el("li", {}, el("button", { type: "button", class: "chip-btn", text: q, onclick: () => searchText(q) }))))], null, true);
  }
  function renderTyping() {
    frame([el("p", { class: "muted", text: "Stiskněte Enter nebo chvíli počkejte – odpovíme na celou větu." })], null, true);
  }
  function renderError(message) {
    frame([el("div", { class: "error-box", role: "alert" }, el("p", { class: "lead", text: "Výsledky se nepodařilo načíst" }), el("p", { text: message }),
      el("button", { type: "button", class: "btn", text: "Zkusit znovu", onclick: () => run(state) }))]);
  }
  function renderAnswer() {
    const pick = C.picks(data);
    const advisor = data.advisor;
    const parts = [el("p", { class: "lead", text: C.headline(data) })];
    if (!advisor && data.status !== "confirmed" && data.question && data.question !== data.message) parts.push(el("p", { class: "lead-sub", text: data.question }));
    parts.push(C.conditions(data, state, act));
    if (completions.length && data.__q !== input.value.trim()) parts.unshift(el("div", { class: "chip-row" }, ...completions.map(c =>
      el("button", { type: "button", class: "chip-btn", onclick: () => searchText(c.text) }, icon("search"), el("span", { text: c.text })))));
    if (pick && !(advisor && advisor.kind === "groups")) {
      parts.push(el("div", { class: "picks" + (pick.alts.length ? "" : " single") },
        C.product(pick.primary, { size: "hero", label: pick.heading, reasons: pick.reasons[pick.primary.id], onOpen: openDetail }),
        pick.alts.length ? el("div", { class: "alts" }, el("p", { class: "ov-h", text: "Alternativy" }),
          ...pick.alts.map(item => C.product(item, { size: "row", label: pick.labels[item.id] || "", reasons: pick.reasons[item.id], onOpen: openDetail }))) : null));
    }
    parts.push(...C.advisorBlocks(advisor, { run: act, open: openDetail, compact: false }));
    parts.push(...C.answers(data, state, act));
    if (advisor && advisor.kind === "partial") parts.push(C.legend());
    parts.push(C.rationale(data, pick));
    const foot = data.status === "confirmed" && data.total_confirmed > 0
      ? el("div", { class: "ov-foot" }, el("button", { type: "button", class: "btn", onclick: showAll },
          el("span", { text: C.allText(data.total_confirmed) }), icon("arrow")),
          el("span", { class: "muted small", text: "s řazením a filtrem skladem" }))
      : null;
    frame(parts, foot);
  }

  /* ---------- full list in the page ---------- */
  function showAll() {
    listData = data;
    close();
    renderList();
  }
  function renderList() {
    store.hidden = true;
    host.hidden = false;
    host.replaceChildren(C.resultsView(listData, state, {
      open: openDetail,
      run: (next, options) => run(next, options || { list: true }),
      more: loadMore,
      // After this click finished bubbling, so the outside-click rule does not close the panel again.
      back: () => { host.hidden = true; store.hidden = false; data = listData; setTimeout(() => { open(); renderAnswer(); input.focus(); }); }
    }));
    const title = document.getElementById("results-title");
    if (title) title.focus({ preventScroll: false });
  }
  async function loadMore() {
    if (busy) return;
    const next = Object.assign({}, state, { offset: listData.results.length });
    busy = true;
    try {
      const body = await api.search(next);
      if (!body) return;
      listData = Object.assign({}, listData, { results: listData.results.concat(body.results) });
      renderList();
    } catch (error) { renderError(error.message); } finally { busy = false; }
  }
})();
