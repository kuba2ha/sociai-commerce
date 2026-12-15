/* Variant B: conversational shopping advisor beside the storefront.
 * Each customer message is one request to the same search API; each answer button carries its full
 * request (text, answers, filters), so older messages stay usable. Products sit inside the answer. */
"use strict";
(async function () {
  const C = window.SociaiCore;
  const { el, icon } = C;
  const CATEGORIES = [["Helmy", "helmy", "helmet"], ["Bundy", "bundy", "jacket"], ["Kalhoty", "kalhoty", "pants"], ["Rukavice", "rukavice", "gloves"],
    ["Boty", "boty", "boots"], ["Interkomy", "interkom", "intercom"], ["Pláštěnky", "pláštěnka", "rainwear"], ["Brašny a kufry", "brašna", "luggage"]];
  const STARTERS = ["Mlží se mi plexi na helmě", "Chci helmu na dálnici a nosím brýle", "Chci jezdit v dešti", "Pánská nebo dámská bunda"];
  await C.loadConfig();
  const api = C.client();
  const openDetail = C.detailDialog();
  const panel = document.getElementById("advisor");
  const launcher = document.getElementById("launcher");
  const thread = document.getElementById("thread");
  const composer = document.getElementById("composer");
  const message = document.getElementById("message");
  const pendingBox = document.getElementById("pending");
  const store = document.getElementById("store");
  const host = document.getElementById("results-host");
  const desktop = window.matchMedia("(min-width: 1100px)");
  let pending = null; // waiting for the brand and model of the customer's own product
  let listState = null;
  let listData = null;
  let started = false;
  let busy = false;

  for (const [label, q, picture] of CATEGORIES) {
    document.getElementById("cats").append(el("button", { type: "button", text: label, onclick: () => ask(q) }));
    document.getElementById("tiles").append(el("button", { type: "button", onclick: () => ask(q) }, icon(picture), el("span", { text: label })));
  }

  /* ---------- panel ---------- */
  function openPanel() {
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    document.body.classList.add("adv-open");
    if (!started) welcome();
  }
  function closePanel() {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    document.body.classList.remove("adv-open");
    launcher.focus();
  }
  launcher.addEventListener("click", () => { openPanel(); message.focus(); });
  document.getElementById("advisor-close").addEventListener("click", closePanel);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !panel.hidden && !document.querySelector("dialog[open]") && !desktop.matches) closePanel();
  });
  document.getElementById("search-form").addEventListener("submit", event => {
    event.preventDefault();
    const input = document.getElementById("q");
    const text = input.value.trim();
    if (!text) { input.focus(); return; }
    input.value = "";
    ask(text);
  });
  composer.addEventListener("submit", event => {
    event.preventDefault();
    const text = message.value.trim();
    if (!text || busy) { message.focus(); return; }
    message.value = "";
    if (pending) {
      const ask = pending;
      setPending(null);
      say("user", [el("p", { text })]);
      return reply({ q: ask.query, choose: "", drop: [], filters: Object.assign({}, ask.filters), owned: text, offset: 0, limit: C.PAGE });
    }
    ask(text, true);
  });
  document.getElementById("pending-cancel").addEventListener("click", () => { setPending(null); message.focus(); });
  function setPending(ask) {
    pending = ask;
    pendingBox.hidden = !ask;
    document.getElementById("pending-text").textContent = ask ? ask.label + ":" : "";
    message.placeholder = ask ? ask.placeholder : "Napište, co řešíte…";
  }

  /* ---------- conversation ---------- */
  function say(who, nodes) {
    const item = el("li", { class: "msg " + who }, el("div", { class: "bubble" }, ...nodes.filter(Boolean)));
    thread.append(item);
    item.scrollIntoView({ block: "nearest" });
    return item;
  }
  function welcome() {
    started = true;
    say("bot", [el("p", { text: "Dobrý den, poradím s výběrem výbavy. Napište vlastními slovy, co řešíte – třeba i problém s věcí, kterou už máte." }),
      el("div", { class: "chip-row" }, ...STARTERS.map(q => el("button", { type: "button", class: "chip-btn", text: q, onclick: () => ask(q) })))]);
  }
  function ask(text, fromComposer) {
    openPanel();
    setPending(null);
    say("user", [el("p", { text })]);
    reply(C.blank(text));
    if (!fromComposer && desktop.matches) message.focus();
  }
  // An answer button: the customer's choice appears as their message, then the full request runs.
  function choose(next, label) {
    setPending(null);
    say("user", [el("p", { text: label })]);
    reply(next);
  }
  async function reply(state) {
    busy = true;
    const typing = say("bot typing", [el("span", { class: "dots", "aria-label": "Poradce odpovídá" }, el("i"), el("i"), el("i"))]);
    try {
      const data = await api.search(state);
      typing.remove();
      if (!data) return;
      answer(data, state);
    } catch (error) {
      typing.remove();
      say("bot", [el("p", { text: "Odpověď se nepodařilo načíst. " + error.message }),
        el("button", { type: "button", class: "chip-btn", text: "Zkusit znovu", onclick: () => reply(state) })]);
    } finally { busy = false; }
  }
  function actionRunner(state) {
    // Every button sends its whole request; its label becomes the customer's message.
    return (next, label) => choose(next, label || next.q);
  }
  function answer(data, state) {
    const run = actionRunner(state);
    const pick = C.picks(data);
    const advisor = data.advisor;
    const nodes = [el("p", { class: "lead", text: C.headline(data) })];
    if (!advisor && data.status !== "confirmed" && data.question && data.question !== data.message) nodes.push(el("p", { text: data.question }));
    nodes.push(C.conditions(data, state, run));
    if (pick && !(advisor && advisor.kind === "groups")) {
      nodes.push(el("div", { class: "in-answer" },
        C.product(pick.primary, { size: "row", label: pick.heading, reasons: pick.reasons[pick.primary.id], onOpen: openDetail }),
        ...pick.alts.map(item => C.product(item, { size: "mini", label: pick.labels[item.id] || "", reasons: pick.reasons[item.id], onOpen: openDetail }))));
    }
    nodes.push(...C.advisorBlocks(advisor, { run, open: openDetail, compact: true, ownedInline: false, groupItems: { situation: 1, groups: 2 } }));
    nodes.push(...C.answers(data, state, run));
    if (advisor && advisor.kind === "partial") nodes.push(C.legend());
    if (data.status === "confirmed" && data.total_confirmed > 1)
      nodes.push(el("button", { type: "button", class: "link-btn", onclick: () => showList(data, state) }, el("span", { text: C.allText(data.total_confirmed) }), icon("arrow")));
    nodes.push(C.rationale(data, pick));
    say("bot", nodes);
    if (advisor && advisor.kind === "owned_problem" && !(advisor.owned && advisor.owned.status === "found")) {
      setPending(advisor.ask_model);
      if (desktop.matches) message.focus();
    }
  }

  /* ---------- full list in the page ---------- */
  function showList(data, state) {
    listData = data;
    listState = state;
    renderList();
    if (!desktop.matches) closePanel();
  }
  function renderList() {
    store.hidden = true;
    host.hidden = false;
    host.replaceChildren(C.resultsView(listData, listState, {
      open: openDetail,
      run: async next => {
        listState = next;
        try { const body = await api.search(next); if (body) { listData = body; renderList(); } } catch (error) { /* keep the list */ }
      },
      more: async () => {
        try {
          const body = await api.search(Object.assign({}, listState, { offset: listData.results.length }));
          if (body) { listData = Object.assign({}, listData, { results: listData.results.concat(body.results) }); renderList(); }
        } catch (error) { /* keep the list */ }
      },
      back: () => { host.hidden = true; store.hidden = false; openPanel(); message.focus(); }
    }));
    const title = document.getElementById("results-title");
    if (title) title.focus();
  }
})();
