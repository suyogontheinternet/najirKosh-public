/* NajirKosh: reading tools in the judgement viewer (nkp/pages.py), on top of static/viewer.js.
   - Find in judgement: Devanagari, romanized Nepali ("jagga") and English ("murder"), next / previous
   - Reading comfort: line spacing, text width, focus mode (side panels hidden), label language
   - Copy with citation: copied words carry the parties, the ने.का.प. reference with नि.नं. and a link
   - Hover card for a cited law, दफा / धारा / नियम: its official text (in bulletin summaries too)
   - Highlights and notes of the reader's own, kept in their account (the local app: on this computer), and the
     My notes page (/notes)
   The judgement's text is never changed: highlights and found words are marks laid over it. None of this is printed. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  const NUMS = "०१२३४५६७८९";
  const NE = (x) => String(x ?? "").replace(/[0-9]/g, (d) => NUMS[d]);
  const store = { get: (k, d) => localStorage.getItem("najirkosh-" + k) ?? d, set: (k, v) => localStorage.setItem("najirkosh-" + k, v) };
  const hover = matchMedia("(hover: hover)").matches;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const smooth = (el, block = "center") => el && el.scrollIntoView({ block, behavior: reduce ? "auto" : "smooth" });

  // who is reading (viewer.js asks /api/viewer/me once and passes it on)
  const me = new Promise((ok) => {
    if (window.najirKoshViewer) { ok(window.najirKoshViewer.me); return; }
    document.addEventListener("najirkosh:me", (e) => ok(e.detail), { once: true });
    setTimeout(() => ok(null), 10000);
  });

  myNotesPage();
  const art = $("article.judgement");
  const ft = $(".fulltext");
  const lawText = ft || $(".bu-pages");              // a bulletin summary: the links stand on the printed page
  if (hover && lawText) lawCards();
  if (!art || !ft) return;
  const caseId = +art.dataset.case;
  const here = encodeURIComponent(location.pathname);
  const ann = document.getElementById("ann");

  // ---------------------------------------------------------------- the text as the reader sees it
  // Offsets count the text of .fulltext, leaving out NajirKosh's own tags inside it ("quoted by 2 later cases",
  // "question for decision"), so that the same words always have the same offsets whatever is marked.
  const SKIP = ".ft-qtag, .ft-itag";
  let IX = null;
  function index() {
    if (IX) return IX;
    const nodes = [], at = new Map();
    let text = "";
    const w = document.createTreeWalker(ft, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.parentElement && n.parentElement.closest(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    let n;
    while ((n = w.nextNode())) { nodes.push({ node: n, start: text.length }); at.set(n, text.length); text += n.data; }
    IX = { nodes, at, text };
    return IX;
  }
  const dirty = () => { IX = null; };
  // a boundary of a DOM range -> offset in the text
  function offsetOf(container, offset) {
    const ix = index();
    if (container.nodeType === 3 && ix.at.has(container)) return ix.at.get(container) + offset;
    const r = document.createRange();
    r.setStart(container, offset);
    for (const e of ix.nodes) if (r.comparePoint(e.node, 0) >= 0) return e.start;
    return ix.text.length;
  }
  // wrap the text from s to e in marks made by make() (one per text node it spans); returns them
  function wrap(s, e, make) {
    const ix = index(), out = [];
    for (let i = ix.nodes.length - 1; i >= 0; i--) {
      const { node, start } = ix.nodes[i], end = start + node.data.length;
      if (end <= s || start >= e) continue;
      let t = node;
      const a = Math.max(0, s - start), b = Math.min(node.data.length, e - start);
      if (b < t.data.length) t.splitText(b);
      if (a > 0) t = t.splitText(a);
      const m = make();
      t.replaceWith(m); m.append(t);
      out.unshift(m);
    }
    dirty();
    return out;
  }
  function unwrap(marks) {
    for (const m of marks) {
      const p = m.parentNode; if (!p) continue;
      while (m.firstChild) p.insertBefore(m.firstChild, m);
      p.removeChild(m); p.normalize();
    }
    dirty();
  }
  const DIGRX = (ch) => { const n = /[0-9]/.test(ch) ? +ch : NUMS.indexOf(ch); return `[${n}${NUMS[n]}]`; };
  const rxPart = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/[0-9०-९]/g, DIGRX).replace(/\s+/g, "\\s+");

  // ---------------------------------------------------------------- tools row: Find, reading settings
  const tools = $(".vw-tools");
  const tb = (cls, label, title) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "rd-tool " + cls; b.title = title; b.setAttribute("aria-label", title); b.innerHTML = label;
    tools && tools.prepend(b);
    return b;
  };
  const setBtn = tb("rd-set", "Aa", "Reading settings: line spacing, width, focus mode, labels");
  const findBtn = tb("rd-findbtn", '<span aria-hidden="true">⌕</span> Find', "Find in this judgement (Nepali, romanized or English)");

  // ---------------------------------------------------------------- Find in judgement
  let bar = null, hits = [], cur = -1, findSeq = 0;
  function openFind() {
    if (!bar) {
      bar = document.createElement("div");
      bar.className = "rd-find"; bar.setAttribute("role", "search"); bar.setAttribute("lang", "en");
      bar.innerHTML = `<input type="search" placeholder="Find: जग्गा, jagga or land" aria-label="Find in this judgement" autocomplete="off" spellcheck="false">
        <span class="rf-pos" aria-live="polite"></span>
        <button type="button" data-d="-1" aria-label="Previous match" title="Previous (Shift+Enter)">↑</button>
        <button type="button" data-d="1" aria-label="Next match" title="Next (Enter)">↓</button>
        <button type="button" data-x="1" aria-label="Close find" title="Close (Esc)">×</button>
        <div class="rf-note"></div>`;
      const strip = $(".vw-progress");
      (strip || ft).before(bar);
      if (strip) {      // the reading strip stays at the top: keep the find bar just under it
        const under = () => document.documentElement.style.setProperty("--rd-findtop", (strip.offsetHeight + 4) + "px");
        under(); addEventListener("resize", under);
      }
      const inp = bar.querySelector("input");
      let t = 0;
      inp.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => runFind(inp.value), 280); });
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); if (hits.length) go(e.shiftKey ? -1 : 1); else runFind(inp.value); }
        if (e.key === "Escape") { e.preventDefault(); closeFind(); }
      });
      bar.addEventListener("click", (e) => {
        const b = e.target.closest("button"); if (!b) return;
        if (b.dataset.x) closeFind(); else go(+b.dataset.d);
      });
    }
    bar.hidden = false;
    findBtn.classList.add("on");
    const inp = bar.querySelector("input");
    inp.focus(); inp.select();
  }
  function closeFind() {
    clearHits();
    if (bar) { bar.hidden = true; bar.querySelector("input").value = ""; bar.querySelector(".rf-note").textContent = ""; bar.querySelector(".rf-pos").textContent = ""; }
    findBtn.classList.remove("on");
  }
  function clearHits() { unwrap([...ft.querySelectorAll("mark.rf-hit")]); hits = []; cur = -1; }
  function go(d) {
    if (!hits.length) return;
    if (cur >= 0) hits[cur].forEach((m) => m.classList.remove("cur"));
    cur = (cur + d + hits.length) % hits.length;
    hits[cur].forEach((m) => m.classList.add("cur"));
    smooth(hits[cur][0]);
    bar.querySelector(".rf-pos").textContent = `${cur + 1} of ${hits.length}`;
  }
  async function runFind(q) {
    q = q.trim();
    const seq = ++findSeq;
    clearHits();
    const pos = bar.querySelector(".rf-pos"), note = bar.querySelector(".rf-note");
    if (q.length < 2) { pos.textContent = ""; note.textContent = ""; return; }
    // what to look for: the server turns romanized Nepali and English into the Devanagari the judgements use,
    // and adds the other spellings judgements use (the map's search does the same)
    let groups = [[q]], notes = [];
    try {
      const r = await fetch("/api/viewer/find?q=" + encodeURIComponent(q)).then((x) => (x.ok ? x.json() : null));
      if (r && r.groups && r.groups.length) { groups = r.groups; notes = r.notes || []; }
    } catch (e) { /* as typed */ }
    if (seq !== findSeq) return;
    const text = index().text;
    const alt = (g) => [...new Set(g)].sort((a, b) => b.length - a.length).map(rxPart).join("|");
    const flags = "giu";
    let rx = null, how = "";
    const tryRx = (src) => { try { const x = new RegExp(src, flags); return x.test(text) ? new RegExp(src, flags) : null; } catch (e) { return null; } };
    rx = tryRx(rxPart(q));
    if (!rx && groups.length > 1) { rx = tryRx(groups.map((g) => `(?:${alt(g)})`).join("[\\s,।]+")); how = "the words together"; }
    if (!rx) { rx = tryRx(groups.map(alt).filter(Boolean).join("|")); how = groups.length > 1 ? "any of the words" : ""; }
    const conv = notes.map((n) => `“${esc(n.from)}” as <b lang="ne">${esc(n.to)}</b>`);
    const en = groups.flat().filter((w) => /[ऀ-ॿ]/.test(w) && !/[ऀ-ॿ]/.test(q));
    note.innerHTML = conv.length ? `Found ${conv.join(", ")}${how ? ` (${how})` : ""}.`
      : en.length && /[a-z]/i.test(q) ? `Found <b lang="ne">${esc([...new Set(en)].slice(0, 4).join(", "))}</b> for “${esc(q)}”${how ? ` (${how})` : ""}.`
      : how ? `Found ${how}.` : "";
    if (!rx) { pos.textContent = "No matches"; return; }
    const spans = [];
    let m;
    while ((m = rx.exec(text)) && spans.length < 2000) { if (!m[0]) { rx.lastIndex++; continue; } spans.push([m.index, m.index + m[0].length]); }
    for (let i = spans.length - 1; i >= 0; i--) {
      const mk = wrap(spans[i][0], spans[i][1], () => { const x = document.createElement("mark"); x.className = "rf-hit"; return x; });
      hits.unshift(mk);
    }
    hits = hits.filter((h) => h.length);
    if (!hits.length) { pos.textContent = "No matches"; return; }
    // start from the first match below the reader's place, not back at the top
    const y = innerHeight * 0.25;
    cur = hits.findIndex((h) => h[0].getBoundingClientRect().top > y) - 1;
    if (cur < -1) cur = -1;
    go(1);
  }
  findBtn.onclick = () => (bar && !bar.hidden ? closeFind() : openFind());
  document.addEventListener("keydown", (e) => {
    const typing = e.target.closest && e.target.closest("input, textarea, [contenteditable]");
    if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey) { e.preventDefault(); openFind(); }
  });

  // ---------------------------------------------------------------- reading settings
  const html = document.documentElement;
  const SET = {
    lh: { label: "Line spacing", opts: [["tight", "Close"], ["", "Normal"], ["airy", "Airy"]] },
    w: { label: "Text width", opts: [["", "Normal"], ["wide", "Wide"]] },    // Narrow dropped 2026-12-12: the normal column is already a comfortable measure
    lab: { label: "Labels", opts: [["", "Both"], ["ne", "नेपाली"], ["en", "English"]] },
  };
  const pick = (k) => { const v = store.get("rd-" + k, ""); return SET[k].opts.some(([o]) => o === v) ? v : ""; };   // an old choice no longer offered = Normal
  const apply = () => {
    for (const k of Object.keys(SET)) {
      for (const [v] of SET[k].opts) if (v) html.classList.remove(`rd-${k}-${v}`);
      const v = pick(k); if (v) html.classList.add(`rd-${k}-${v}`);
    }
    html.classList.toggle("rd-focus", store.get("rd-focus", "") === "on");
  };
  apply();
  let setPop = null;
  function closeSet() { if (setPop) { setPop.remove(); setPop = null; setBtn.classList.remove("on"); } }
  function openSet() {
    closeSet();
    setPop = document.createElement("div");
    setPop.className = "rd-pop rd-setpop"; setPop.setAttribute("role", "dialog"); setPop.setAttribute("aria-label", "Reading settings"); setPop.setAttribute("lang", "en");
    const rows = Object.entries(SET).map(([k, s]) => `<div class="rs-row"><span class="rs-k">${s.label}</span><span class="rs-seg" role="group" aria-label="${s.label}">${
      s.opts.map(([v, l]) => `<button type="button" data-k="${k}" data-v="${v}" aria-pressed="${pick(k) === v}">${l}</button>`).join("")}</span></div>`).join("");
    setPop.innerHTML = `${rows}
      <label class="rs-check"><input type="checkbox" data-focus ${store.get("rd-focus", "") === "on" ? "checked" : ""}> Focus mode: hide the side panels and details</label>
      <label class="rs-check"><input type="checkbox" data-cite ${store.get("rd-copycite", "on") === "on" ? "checked" : ""}> Add the citation when copying from the judgement</label>`;
    document.body.append(setPop);
    const r = setBtn.getBoundingClientRect();
    setPop.style.top = r.bottom + scrollY + 8 + "px";
    setPop.style.left = Math.max(12, Math.min(r.right + scrollX - setPop.offsetWidth, scrollX + innerWidth - setPop.offsetWidth - 12)) + "px";
    setBtn.classList.add("on");
    setPop.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-k]"); if (!b) return;
      store.set("rd-" + b.dataset.k, b.dataset.v); apply();
      b.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    });
    setPop.addEventListener("change", (e) => {
      if (e.target.matches("[data-focus]")) { store.set("rd-focus", e.target.checked ? "on" : "off"); apply(); }
      if (e.target.matches("[data-cite]")) store.set("rd-copycite", e.target.checked ? "on" : "off");
    });
  }
  setBtn.onclick = (e) => { e.stopPropagation(); setPop ? closeSet() : openSet(); };
  document.addEventListener("click", (e) => { if (setPop && !setPop.contains(e.target) && e.target !== setBtn) closeSet(); });
  // focus mode: a quiet way back out
  const out = document.createElement("button");
  out.type = "button"; out.className = "rd-unfocus"; out.textContent = "Exit focus mode"; out.setAttribute("lang", "en");
  out.onclick = () => { store.set("rd-focus", "off"); apply(); };
  document.body.append(out);

  // ---------------------------------------------------------------- copy with citation
  const citeText = () => {
    const b = document.getElementById("copycite");
    const canon = $('link[rel="canonical"]');
    return { cite: b ? b.dataset.cite : "", url: canon ? canon.href : location.origin + location.pathname };
  };
  // an add-on may name the paragraph the words stand in (window.najirKoshPara: the text and where they begin and end in it)
  function paraOf(range) {
    if (!window.najirKoshPara) return "";
    try { return window.najirKoshPara(index().text, offsetOf(range.startContainer, range.startOffset), offsetOf(range.endContainer, range.endOffset)); } catch (e) { return ""; }
  }
  function citedCopy(words, range) {
    const { cite: ref, url } = citeText(), para = paraOf(range), cite = ref + (para ? ", " + para : "");
    const plain = `“${words.trim()}”\n— ${cite}\n${url}`;
    const rich = `<blockquote>${esc(words.trim()).replace(/\n/g, "<br>")}</blockquote><p>— ${esc(cite)}<br><a href="${esc(url)}">${esc(url)}</a></p>`;
    return { plain, rich };
  }
  document.addEventListener("copy", (e) => {
    if (store.get("rd-copycite", "on") !== "on") return;
    const sel = getSelection();
    if (!sel || sel.isCollapsed || !ft.contains(sel.anchorNode) || !ft.contains(sel.focusNode)) return;
    const words = sel.toString();
    if (words.trim().length < 12) return;
    const { plain, rich } = citedCopy(words, sel.getRangeAt(0));
    e.clipboardData.setData("text/plain", plain);
    e.clipboardData.setData("text/html", rich);
    e.preventDefault();
    toast("Copied with its citation");
  });
  let toastEl = null;
  function toast(msg) {
    if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "rd-toast"; toastEl.setAttribute("role", "status"); toastEl.setAttribute("lang", "en"); document.body.append(toastEl); }
    toastEl.textContent = msg; toastEl.classList.add("on");
    clearTimeout(toastEl.t); toastEl.t = setTimeout(() => toastEl.classList.remove("on"), 1800);
  }

  // ---------------------------------------------------------------- hover card for a cited law or section
  // in a judgement and in a bulletin summary (which is no judgement: no data-cid). A law's card shows its प्रस्तावना.
  function lawCards() {
    const LINK = ".ft-law[data-law]", caseId = art ? +art.dataset.case : "", ann = document.getElementById("ann");
    let card = null, showT = 0, hideT = 0, curEl = null;
    const drop = () => { clearTimeout(showT); clearTimeout(hideT); if (card) card.remove(); card = null; curEl = null; };
    const hideCard = () => { clearTimeout(showT); clearTimeout(hideT); hideT = setTimeout(drop, 180); };
    lawText.addEventListener("mouseover", (e) => {
      const el = e.target.closest(LINK);
      if (!el || (ann && !ann.checked) || document.body.classList.contains("sheet-open")) return;
      clearTimeout(hideT);
      if (el === curEl) return;
      curEl = el; clearTimeout(showT);
      showT = setTimeout(async () => {
        const m = await me;
        if (curEl !== el) return;
        if (card) { card.remove(); card = null; }
        if (!m || !(m.locked || m.statutes)) return;
        const c = card = document.createElement("div"), act = el.dataset.law === "act", what = act ? "law" : "section";
        c.className = "rd-pop rd-seccard"; c.setAttribute("role", "tooltip");
        const box = act ? `<section class="statute" data-act="${esc(el.dataset.v)}"></section>`
          : `<section class="statute" data-prov="${esc(el.dataset.v)}" data-cid="${caseId}"${el.dataset.guess ? ` data-guess="${esc(el.dataset.guess)}"` : ""}></section>`;
        c.innerHTML = `<p class="sc-name" lang="ne">${esc(el.title || el.dataset.v)}</p>` + (m.locked
          ? `<p class="sc-hint" lang="en">The ${what}'s official text shows here with a free account. Click the ${what} for options.</p>`
          : `${box}<p class="sc-hint" lang="en">Click the ${what} for ${act ? "more of its text" : "its full page"} and the judgements citing it.</p>`);
        document.body.append(c);
        place(c, el);
        c.addEventListener("mouseenter", () => clearTimeout(hideT));
        c.addEventListener("mouseleave", hideCard);
        const st = c.querySelector(".statute");
        if (!st) return;
        try { await (await window.najirKoshViewer.loadStatutes()).loadBox(st); if (card === c) place(c, el); }      // again: the text made it taller
        catch (err) { st.innerHTML = `<div class="st-na"><b>Official text: information unavailable</b></div>`; }
      }, 380);
    });
    lawText.addEventListener("mouseout", (e) => {
      const el = e.target.closest(LINK);
      if (el && !el.contains(e.relatedTarget) && !(card && card.contains(e.relatedTarget))) hideCard();
    });
    lawText.addEventListener("click", (e) => { if (e.target.closest(".ft-law")) drop(); });
    addEventListener("scroll", () => { if (card && !card.matches(":hover")) drop(); }, { passive: true });
  }
  function place(pop, el) {
    const r = el.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    const below = r.bottom + 8 + h < innerHeight || r.top < h + 8;
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + scrollX + "px";
    pop.style.top = (below ? r.bottom + 8 : r.top - h - 8) + scrollY + "px";
  }

  // ---------------------------------------------------------------- the holding box: go to the answer, show where
  document.addEventListener("click", (e) => {
    const a = e.target.closest(".vw-glance a[href^='#']");
    if (!a) return;
    const t = document.getElementById(a.getAttribute("href").slice(1));
    if (!t) return;
    e.preventDefault();
    history.replaceState(history.state, "", a.getAttribute("href"));
    smooth(t, "start");
    flashAt(t);
  });
  function flashAt(anchor) {
    // the line the anchor starts: mark it briefly (a mark over its words, removed again)
    const s = offsetOf(anchor.parentNode, [...anchor.parentNode.childNodes].indexOf(anchor));
    const text = index().text;
    let e = text.indexOf("\n", s); if (e < 0) e = text.length;
    const mk = wrap(s, Math.min(e, s + 600), () => { const x = document.createElement("mark"); x.className = "rd-flash"; return x; });
    setTimeout(() => unwrap(mk), 2600);
  }

  // ---------------------------------------------------------------- highlights and notes
  const COLOURS = ["yellow", "green", "blue", "pink"];
  let NOTES = [], canNote = false, token = null;
  const api = (url, method = "GET", body) => fetch(url, {
    method, credentials: "same-origin",
    headers: Object.assign({ "Content-Type": "application/json" }, token ? { "X-CSRFToken": token } : {}),
    body: body ? JSON.stringify(body) : undefined,
  });
  me.then(async (m) => {
    if (!m) return;
    token = m.token || null;
    canNote = !!(m.reader && m.reader.notes) && (!m.hosted || !!m.user);
    // highlights and notes are a Student and Pro feature on the website; for everyone else they don't show at all
    // (Suyog, 2026-12-12): selecting words offers only Copy with citation
    if (!canNote) return;
    try {
      const r = await api("/api/notes/case/" + caseId);
      if (!r.ok) { canNote = false; return; }
      NOTES = (await r.json()).items || [];
    } catch (e) { return; }
    NOTES.forEach(paint);
    sideList();
    const h = location.hash.match(/^#n-(\d+)$/);
    if (h) {
      const mk = ft.querySelector(`mark.nt-hl[data-nid="${h[1]}"]`) || document.querySelector(`.vw-mynotes li.unplaced a[data-nid="${h[1]}"]`);
      if (mk) { smooth(mk); mk.classList.add("pulse"); setTimeout(() => mk.classList.remove("pulse"), 2400); }
    }
  });
  // where a kept highlight is now: its offsets if the words there still match, else the same words nearest to it
  function locate(n) {
    const text = index().text;
    // made on the court's scan before nkp.gov.np published this judgement: the server (nkp/scweb/carry.py) has found
    // NKP's own words where it now stands (anchor), or nothing (unplaced: kept and listed, never dropped)
    if (n.from_scan) return n.anchor ? looseFind(text, n.anchor, n.frac != null ? n.frac * text.length : 0) : null;
    if (!n.quote.trim()) return null;
    if (text.slice(n.start, n.end) === n.quote) return [n.start, n.end];
    let best = -1, i = text.indexOf(n.quote);
    while (i >= 0) { if (best < 0 || Math.abs(i - n.start) < Math.abs(best - n.start)) best = i; i = text.indexOf(n.quote, i + 1); }
    return best >= 0 ? [best, best + n.quote.length] : null;
  }
  // words in the text, nearest to `near`; failing that, the same letters with the spaces and line breaks taken out
  function looseFind(text, words, near) {
    let best = -1, i = text.indexOf(words);
    while (i >= 0) { if (best < 0 || Math.abs(i - near) < Math.abs(best - near)) best = i; i = text.indexOf(words, i + 1); }
    if (best >= 0) return [best, best + words.length];
    // the page may show the same words a little differently: Devanagari digits, joiners, spaces and line breaks
    const plain = (c) => (/[\s\u200b-\u200d\u00ad]/.test(c) ? "" : /[०-९]/.test(c) ? String(c.charCodeAt(0) - 0x966) : c);
    const map = [];
    let flat = "";
    for (let k = 0; k < text.length; k++) { const c = plain(text[k]); if (c) { map.push(k); flat += c; } }
    const w = [...words].map(plain).join("");
    if (!w) return null;
    i = flat.indexOf(w);
    while (i >= 0) { if (best < 0 || Math.abs(map[i] - near) < Math.abs(map[best] - near)) best = i; i = flat.indexOf(w, i + 1); }
    return best >= 0 ? [map[best], map[best + w.length - 1] + 1] : null;
  }
  function paint(n) {
    const at = locate(n);
    n.lost = !at; n.at = at ? at[0] : null;
    if (!at) return;
    const marks = wrap(at[0], at[1], () => {
      const x = document.createElement("mark");
      x.className = `nt-hl c-${n.colour}${n.note ? " has-note" : ""}${n.placed === "near" ? " nt-pin" : ""}`; x.dataset.nid = n.id; x.tabIndex = -1;
      if (n.note) x.title = n.note.length > 160 ? n.note.slice(0, 160) + "…" : n.note;
      return x;
    });
    if (marks.length) { marks[marks.length - 1].classList.add("last"); marks[0].classList.add("first"); marks[0].id = "n-" + n.id; }
  }
  function unpaint(id) { unwrap([...ft.querySelectorAll(`mark.nt-hl[data-nid="${id}"]`)]); }

  // the toolbar over a selection: colours, Note, Copy with citation
  let selBar = null, selRange = null;
  function closeSelBar() { if (selBar) { selBar.remove(); selBar = null; } }
  // The legal dictionary (dictionary.js) is offered in this bar, for a word or short phrase, instead of by its own
  // floating chip (which stays away from the judgement's text), so the two never sit on each other.
  document.documentElement.classList.add("rd-selbar-on");
  const DEVA = /[\u0900-\u097F]/;
  function dictWords(text) {
    const t = text.replace(/\s+/g, " ").trim();
    if (!window.najirKoshDictionary || !t || t.length > 80 || t.split(" ").length > 8) return "";
    return DEVA.test(t) || /^[A-Za-z][A-Za-z '\-]*$/.test(t) ? t : "";
  }
  document.addEventListener("mouseup", (e) => { if (!(e.target.closest && e.target.closest(".rd-selbar, .rd-notepop"))) setTimeout(selectionChanged, 10); });
  document.addEventListener("keyup", (e) => { if (e.shiftKey || e.key === "Shift") setTimeout(selectionChanged, 10); });
  document.addEventListener("touchend", () => setTimeout(selectionChanged, 350), { passive: true });
  // Phones and tablets: a long press that selects words ends in touchcancel, not touchend, and dragging the selection
  // handles sends the page no touch events at all, so the bar follows the selection itself once it settles. A
  // selection that empties (a tap clears it) leaves the bar alone: the tap may be on the bar. A tap elsewhere closes it.
  const TOUCH = matchMedia("(pointer: coarse)").matches || "ontouchstart" in window;
  let selTimer = 0;
  if (TOUCH) document.addEventListener("selectionchange", () => {
    if (selBar) selBar.classList.add("moving");     // out of the way while the handles are dragged
    clearTimeout(selTimer);
    selTimer = setTimeout(() => {
      const s = getSelection();
      if (s && !s.isCollapsed) selectionChanged(); else if (selBar) selBar.classList.remove("moving");
    }, 350);
  });
  function selectionChanged() {
    const sel = getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) { closeSelBar(); return; }
    const r = sel.getRangeAt(0);
    if (!ft.contains(r.commonAncestorContainer)) { closeSelBar(); return; }
    const words = sel.toString();
    if (!words.trim()) { closeSelBar(); return; }
    selRange = r.cloneRange();
    closeSelBar();
    selBar = document.createElement("div");
    selBar.className = "rd-pop rd-selbar" + (TOUCH ? " touch" : ""); selBar.setAttribute("role", "toolbar"); selBar.setAttribute("aria-label", "Highlight"); selBar.setAttribute("lang", "en");
    const dw = dictWords(words);
    selBar.innerHTML = (canNote ? `<span class="sb-group" role="group" aria-label="Highlight">${COLOURS.map((c) => `<button type="button" class="sw c-${c}" data-c="${c}" title="Highlight (${c})" aria-label="Highlight ${c}"></button>`).join("")}</span>
      <button type="button" data-note="1" title="Highlight and write a note">✎ Note</button>` : "")
      + `<button type="button" data-copy="1" title="Copy with the case's citation and link">${TOUCH ? "Copy" : "Copy with citation"}</button>`
      + (dw ? `<button type="button" data-dict="1" title="Look up in the Law Commission's legal dictionary"><span lang="ne">शब्दकोश</span></button>` : "");
    selBar.dataset.words = dw;
    document.body.append(selBar);
    placeBar(r);
    clearDictPop(r);
    selBar.addEventListener("mousedown", (ev) => ev.preventDefault());       // keep the selection
    // a tap acts at once (the tap itself may clear the selection before its click arrives); its click is then ignored
    let tapped = false;
    selBar.addEventListener("pointerdown", (ev) => { if (ev.pointerType !== "mouse" && ev.target.closest("button")) { ev.preventDefault(); tapped = true; onSelBar(ev); } });
    selBar.addEventListener("click", (ev) => { if (tapped) { tapped = false; return; } onSelBar(ev); });
  }
  // Beside the words. With a mouse, above them. On a touch screen below them, clear of the phone's own copy menu
  // (above the words) and of the selection handles (just under them); above only when there is no room below.
  function placeBar(r) {
    const rect = r.getBoundingClientRect(), w = selBar.offsetWidth, h = selBar.offsetHeight;
    const vv = window.visualViewport, top0 = vv ? vv.offsetTop : 0, bottom0 = top0 + (vv ? vv.height : innerHeight);
    let y;
    if (TOUCH) {
      const gap = 30;                                  // the handles hang about this far below the last line
      y = rect.bottom + gap + h <= bottom0 - 8 ? rect.bottom + gap : rect.top - h - 64 >= top0 + 8 ? rect.top - h - 64 : bottom0 - h - 8;
    } else y = rect.top - h - 8 >= top0 + 4 ? rect.top - h - 8 : rect.bottom + 8;
    const x = Math.max(8, Math.min(rect.left + rect.width / 2 - w / 2, innerWidth - w - 8));
    selBar.style.left = x + scrollX + "px";
    selBar.style.top = y + scrollY + "px";
  }
  // an open dictionary box never lies under the bar: the bar moves below the words, or else the box closes
  function clearDictPop(range) {
    const dp = document.getElementById("dict-pop");
    if (!selBar || !dp || dp.classList.contains("hidden")) return;
    const hits = () => { const a = selBar.getBoundingClientRect(), b = dp.getBoundingClientRect();
      return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom; };
    if (!hits()) return;
    if (!TOUCH) { selBar.style.top = range.getBoundingClientRect().bottom + 8 + scrollY + "px"; if (!hits()) return; }
    document.getElementById("dict-close").click();
  }
  // a box by the words on a phone: when the keyboard comes up and would cover it, the page scrolls it into sight
  function keepInSight(el) {
    const vv = window.visualViewport;
    if (!vv) return;
    const check = () => {
      if (!el.isConnected) { vv.removeEventListener("resize", check); return; }
      const r = el.getBoundingClientRect(), bottom = vv.offsetTop + vv.height;
      if (r.bottom > bottom - 8) scrollBy(0, Math.min(r.bottom - bottom + 8, r.top - vv.offsetTop - 8));
    };
    vv.addEventListener("resize", check);
    el.querySelector("textarea").addEventListener("focus", () => setTimeout(check, 350));
  }
  // touch screens: a bar or box kept at the foot of what is visible, above the on-screen keyboard when it is up
  const docked = new Set();
  function dock(el) {
    el.classList.add("docked"); docked.add(el);
    redock();
  }
  function redock() {
    const vv = window.visualViewport;
    for (const el of docked) {
      if (!el.isConnected) { docked.delete(el); continue; }
      const h = el.offsetHeight, bottom = vv ? vv.offsetTop + vv.height : innerHeight;
      el.style.top = Math.max(8, bottom - h - 10) + "px";
    }
  }
  if (window.visualViewport) { visualViewport.addEventListener("resize", redock); visualViewport.addEventListener("scroll", redock); }
  addEventListener("resize", redock);
  async function onSelBar(e) {
    const b = e.target.closest("button"); if (!b || !selRange) return;
    if (b.dataset.dict) {      // the box opens by the words; the selection goes (and with it the phone's copy menu)
      const words = selBar.dataset.words, rect = selRange.getBoundingClientRect();
      closeSelBar(); closeNote(); getSelection().removeAllRanges();
      if (window.najirKoshDictionary && words) window.najirKoshDictionary.lookUp(words, rect);
      return;
    }
    if (b.dataset.copy) {
      const { plain, rich } = citedCopy(selRange.toString(), selRange);
      try {
        if (window.ClipboardItem) await navigator.clipboard.write([new ClipboardItem({ "text/plain": new Blob([plain], { type: "text/plain" }), "text/html": new Blob([rich], { type: "text/html" }) })]);
        else await navigator.clipboard.writeText(plain);
        toast("Copied with its citation");
      } catch (err) { toast("Could not copy"); }
      closeSelBar(); return;
    }
    if (!canNote) return;
    if (!canNote) { toast("Highlights aren't available here"); closeSelBar(); return; }
    const start = offsetOf(selRange.startContainer, selRange.startOffset), end = offsetOf(selRange.endContainer, selRange.endOffset);
    const quote = index().text.slice(start, end);
    if (!quote.trim()) { closeSelBar(); return; }
    const colour = b.dataset.c || "yellow";
    closeSelBar(); getSelection().removeAllRanges();
    try {
      const r = await api("/api/notes/case/" + caseId, "POST", { start, end, quote, colour, note: "" });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "");
      const n = (await r.json()).item;
      NOTES.push(n); paint(n); sideList();
      if (b.dataset.note) openNote(n.id);
    } catch (err) { toast(err.message || "Could not keep the highlight"); }
  }
  // a highlight clicked: its colour, the note, remove
  let notePop = null;
  function closeNote() { if (notePop) { notePop.remove(); notePop = null; } }
  ft.addEventListener("click", (e) => {
    const mk = e.target.closest("mark.nt-hl");
    if (!mk || (getSelection() && !getSelection().isCollapsed)) return;
    if (e.target.closest(".ft-cite, .ft-law, .ft-garb")) return;            // a link or a law inside a highlight keeps its own click
    openNote(+mk.dataset.nid);
  });
  window.najirKoshOpenNote = (id) => openNote(id);      // garbled.js: a highlight on garbled English opens from its card
  function openNote(id) {
    closeNote();
    const dp = document.getElementById("dict-pop");      // one box at a time: the dictionary's closes
    if (dp && !dp.classList.contains("hidden")) document.getElementById("dict-close").click();
    const n = NOTES.find((x) => x.id === id);
    const mk = ft.querySelector(`mark.nt-hl[data-nid="${id}"]`) || document.querySelector(`.vw-mynotes a[data-nid="${id}"]`);
    if (!n || !mk) return;
    notePop = document.createElement("div");
    notePop.className = "rd-pop rd-notepop"; notePop.setAttribute("role", "dialog"); notePop.setAttribute("aria-label", "Your note"); notePop.setAttribute("lang", "en");
    notePop.innerHTML = `<div class="np-sw">${COLOURS.map((c) => `<button type="button" class="sw c-${c}${c === n.colour ? " on" : ""}" data-c="${c}" aria-label="${c}"></button>`).join("")}
        <button type="button" class="np-del" title="Remove this highlight">Remove</button></div>
      <textarea rows="4" placeholder="Your note on this passage" aria-label="Your note">${esc(n.note)}</textarea>
      <div class="np-row"><button type="button" class="btn small primary np-save">Save note</button><button type="button" class="btn small np-close">Close</button><span class="np-state"></span></div>`;
    document.body.append(notePop);
    place(notePop, mk);         // by the highlight; on a phone kept in sight above the keyboard (keepInSight)
    if (TOUCH) keepInSight(notePop);
    const ta = notePop.querySelector("textarea");
    ta.focus();
    const state = notePop.querySelector(".np-state");
    const save = async (patch) => {
      try {
        const r = await api("/api/notes/" + n.id, "PUT", patch);
        if (!r.ok) throw new Error();
        Object.assign(n, (await r.json()).item);
        unpaint(n.id); paint(n); sideList();
        state.textContent = "Saved";
      } catch (err) { state.textContent = "Not saved, try again"; }
    };
    notePop.addEventListener("click", async (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.c) { notePop.querySelectorAll(".sw").forEach((x) => x.classList.toggle("on", x === b)); await save({ colour: b.dataset.c }); }
      if (b.classList.contains("np-save")) { await save({ note: ta.value }); closeNote(); }
      if (b.classList.contains("np-close")) closeNote();
      if (b.classList.contains("np-del")) {
        try { await api("/api/notes/" + n.id, "DELETE"); } catch (err) { /* try anyway */ }
        unpaint(n.id); NOTES = NOTES.filter((x) => x.id !== n.id); sideList(); closeNote();
      }
    });
    ta.addEventListener("keydown", (e) => { if (e.key === "Escape") closeNote(); if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) notePop.querySelector(".np-save").click(); });
  }
  const outside = (e) => {
    if (notePop && !notePop.contains(e.target) && !e.target.closest("mark.nt-hl")) closeNote();
    if (selBar && !selBar.contains(e.target)) closeSelBar();
  };
  document.addEventListener("mousedown", outside);
  if (TOUCH) document.addEventListener("touchstart", outside, { passive: true });
  // the side column: this judgement's highlights and notes, in text order, each a click away
  function sideList() {
    const side = $(".vw-side");
    if (!side) return;
    let box = side.querySelector(".vw-mynotes");
    if (!NOTES.length) { if (box) box.remove(); return; }
    if (!box) {
      box = document.createElement("section");
      box.className = "vw-list vw-mynotes";
      const toc = side.querySelector(".vw-toc");
      toc ? toc.after(box) : side.prepend(box);
    }
    const pos = (n) => (n.at != null ? n.at : n.frac != null ? n.frac * index().text.length : n.start);
    const list = NOTES.slice().sort((a, b) => (a.lost - b.lost) || (pos(a) - pos(b)));
    const lost = list.filter((n) => n.lost);
    const row = (n) => {
      const pin = !n.quote.trim();
      let meta = "";
      if (n.from_scan) {
        meta = n.lost ? `${pin ? "Pinned" : "Made"} on page ${NE(n.page || "?")} of the court's scan. Not found in this text.`
          : n.placed === "near" ? `Pinned on page ${NE(n.page)} of the court's scan; now beside the same words here.`
          : `Made on page ${NE(n.page)} of the court's scan${n.share != null && n.share < 0.9 ? "; placed where the scanned words best match" : ""}.`;
      } else if (n.page) meta = `made on page ${NE(n.page)} of the court's scan`;
      else if (n.lost) meta = "can't be placed in the text now";
      return `<li class="c-${n.colour}${n.lost ? " unplaced" : ""}"><a href="#n-${n.id}" data-nid="${n.id}">${pin ? `<span class="mq" lang="en">Pinned note</span>` : `<span class="mq" lang="ne">${esc(n.quote.length > 110 ? n.quote.slice(0, 110) + "…" : n.quote)}</span>`}${
        n.note ? `<span class="mn" lang="ne">${esc(n.note.length > 140 ? n.note.slice(0, 140) + "…" : n.note)}</span>` : ""}${meta ? `<span class="meta" lang="en">${meta}</span>` : ""}</a></li>`;
    };
    const placed = list.filter((n) => !n.lost);
    box.innerHTML = `<h2><span lang="ne">मेरा टिप्पणी</span> <span class="en" lang="en">Your highlights</span> <span class="count">${NE(list.length)}</span></h2>
      ${placed.length ? `<ul>${placed.map(row).join("")}</ul>` : ""}
      ${lost.length ? `<h3 class="nt-unplaced-h" lang="en">Not placed in this text <span class="count">${NE(lost.length)}</span></h3>
        <p class="meta nt-unplaced-why" lang="en">${lost.some((n) => n.from_scan) ? "You made these on the court's scanned copy. nkp.gov.np's text has replaced it and their words couldn't be found here with confidence, so they are kept here, unplaced, rather than put in the wrong spot." : "Their words couldn't be found in the text as it is now. They are kept here."} Click one to read, change or remove it.</p>
        <ul>${lost.map(row).join("")}</ul>` : ""}
      <p class="meta" lang="en"><a href="/notes">All my notes →</a></p>`;
    box.onclick = (e) => {
      const a = e.target.closest("a[data-nid]"); if (!a) return;
      e.preventDefault();
      const mk = ft.querySelector(`mark.nt-hl[data-nid="${a.dataset.nid}"]`);
      if (mk) { smooth(mk); mk.classList.add("pulse"); setTimeout(() => mk.classList.remove("pulse"), 2400); }
      else openNote(+a.dataset.nid);          // not placed in the text: its note opens beside the list
    };
  }

  // ---------------------------------------------------------------- highlights in the PDF
  // Download as PDF asks first when this judgement has highlights: with them, they print in their colours (the
  // notes' own words never print); without, the PDF is the plain judgement. Ctrl+P alone prints it plain.
  let pdfAsked = false;
  window.najirKoshBeforePdf = (btn) => {
    if (pdfAsked || !canNote || !NOTES.length) return false;
    document.querySelectorAll(".rd-pdfask").forEach((x) => x.remove());
    const p = document.createElement("div");
    p.className = "rd-pop rd-notepop rd-pdfask"; p.setAttribute("role", "dialog"); p.setAttribute("lang", "en");
    p.innerHTML = `<p>Include your highlights in the PDF? Your notes' text is not included.</p>
      ${window.najirKoshPartsPdf ? window.najirKoshPartsPdf.box() : ""}
      ${window.najirKoshGarbledPdf ? window.najirKoshGarbledPdf.box : ""}
      <div class="np-row"><button type="button" class="btn small primary" data-hl="1">With highlights</button><button type="button" class="btn small" data-hl="0">Without</button></div>`;
    document.body.append(p);
    const r = btn.getBoundingClientRect();
    p.style.left = Math.max(8, Math.min(r.left, innerWidth - p.offsetWidth - 8)) + scrollX + "px";
    p.style.top = r.bottom + 8 + scrollY + "px";
    p.querySelector("[data-hl='1']").focus({ preventScroll: true });
    p.addEventListener("click", (ev) => {
      const b = ev.target.closest("button"); if (!b) return;
      if (window.najirKoshPartsPdf) window.najirKoshPartsPdf.set(!!p.querySelector(".pdf-opt input:checked"));
      if (window.najirKoshGarbledPdf) window.najirKoshGarbledPdf.set(!!p.querySelector(".gp-opt input:checked"));
      p.remove();
      document.documentElement.classList.toggle("rd-print-hl", b.dataset.hl === "1");
      const off = () => { document.documentElement.classList.remove("rd-print-hl"); removeEventListener("afterprint", off); };
      addEventListener("afterprint", off);
      pdfAsked = true; btn.click(); setTimeout(() => { pdfAsked = false; }, 0);
    });
    setTimeout(() => document.addEventListener("click", function out(ev) { if (!p.contains(ev.target)) { p.remove(); document.removeEventListener("click", out); } }), 0);
    return true;
  };

  // ---------------------------------------------------------------- My notes (/notes)
  function myNotesPage() {
    const box = document.getElementById("mynotes");
    if (!box) return;
    (async () => {
      let r;
      try { r = await fetch("/api/notes", { credentials: "same-origin" }); } catch (e) { box.innerHTML = `<p class="meta">Your notes couldn't be loaded just now.</p>`; return; }
      if (!r.ok) { box.innerHTML = `<p class="meta">Your notes couldn't be loaded just now.</p>`; return; }
      const items = (await r.json()).items || [];
      if (!items.length) { box.innerHTML = `<p class="meta">No highlights yet. Open any judgement, select some words and pick a colour or Note.</p>`; return; }
      const by = new Map();
      for (const n of items) { if (!by.has(n.case_id)) by.set(n.case_id, []); by.get(n.case_id).push(n); }
      box.innerHTML = [...by.values()].map((ns) => {
        const c = ns[0];
        return `<article class="mn-case"><h2><a href="${esc(c.path)}" lang="ne">${esc(c.title || c.ref)}</a></h2><p class="meta" lang="ne">${esc(c.ref)} · ${NE(ns.length)}${c.later ? ` <span class="lbm lbm-${c.later.s}" title="${esc(NE(c.later.t))}">${esc(c.later.w)}</span>` : ""}</p>
          <ul>${ns.sort((a, b) => a.start - b.start).map((n) => `<li class="c-${n.colour}"><a href="${esc(c.path)}#n-${n.id}"><span class="mq" lang="ne">${esc(n.quote)}</span>${n.page ? `${n.quote ? " " : ""}<span class="meta" lang="en">${n.quote ? "" : "Pinned note, "}page ${NE(n.page)}${n.from_scan ? " of the court's scan (now nkp.gov.np's text)" : ""}</span>` : ""}</a>${
            n.note ? `<p class="mn">${esc(n.note)}</p>` : ""}</li>`).join("")}</ul></article>`;
      }).join("");
    })();
  }
})();
