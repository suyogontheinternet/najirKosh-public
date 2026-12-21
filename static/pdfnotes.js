/* NajirKosh: the reader's own highlights and notes on the court's scanned pages (nkp/pages.py render_scan), the same ones
   the text judgements have (static/reader.js, nkp/notes.py). Over each page lies a see-through layer of its words, read by
   OCR and placed where they are printed (/api/court-words), so they can be selected; a highlight is kept as boxes in % of
   the page, with the words. A pin is a note on a spot, for stamps, handwriting and whatever the OCR misread.
   Nothing here changes the court's pages, and none of it is printed. */
(() => {
  const art = document.querySelector("article.judgement.scan"), pdf = document.getElementById("scanpages");
  if (!art || !pdf || !pdf.querySelector(".pg")) return;
  const caseId = +art.dataset.case;
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  const NE = (x) => String(x ?? "").replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
  const COLOURS = ["yellow", "green", "blue", "pink"];
  const TOUCH = matchMedia("(pointer: coarse)").matches || "ontouchstart" in window;
  const pageNo = (pg) => +pg.parentElement.id.slice(2);
  const pgOf = (n) => document.querySelector(`#p-${n} .pg`);
  let NOTES = [], canNote = false, token = null;

  const api = (url, method = "GET", body) => fetch(url, { method, credentials: "same-origin",
    headers: Object.assign({ "Content-Type": "application/json" }, token ? { "X-CSRFToken": token } : {}), body: body ? JSON.stringify(body) : undefined });
  const post = async (b) => {
    const r = await api("/api/notes/case/" + caseId, "POST", b), j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || "Could not keep it");
    return j.item;
  };
  function toast(t) {
    document.querySelectorAll(".rd-toast").forEach((x) => x.remove());
    const d = document.createElement("div"); d.className = "rd-toast"; d.lang = "en"; d.setAttribute("role", "status"); d.textContent = t;
    document.body.append(d); requestAnimationFrame(() => d.classList.add("on")); setTimeout(() => d.remove(), 2600);
  }

  // ---------------------------------------------------------------- the words of a page, laid over it when it comes near
  const seen = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { seen.unobserve(e.target); layer(e.target); } }), { rootMargin: "900px 0px" });
  pdf.querySelectorAll(".pg").forEach((pg) => seen.observe(pg));
  async function layer(pg) {
    const ws = await fetch(`/api/court-words/${caseId}/${pageNo(pg)}`).then((r) => (r.ok ? r.json() : null)).then((j) => j && j.words).catch(() => null);
    if (!ws || !ws.length) return;
    pg._words = ws;                                   // [word, left, top, width, height, printed line, 1: may be misread], or [word] where its place isn't sure
    const img = pg.querySelector("img"), ratio = img.height && img.width ? img.height / img.width : 1.414;
    const lines = new Map();
    ws.forEach((w, k) => { if (w.length > 1) { if (!lines.has(w[5])) lines.set(w[5], []); lines.get(w[5]).push(k); } });
    // each word's catch area reaches to the next word and half way to the lines above and below, so a drag never falls between
    const rows = [...lines.values()].map((ks) => ({ ks: ks.sort((a, b) => ws[a][1] - ws[b][1]), t: ws[ks[0]][2], b: ws[ks[0]][2] + ws[ks[0]][4], l: Math.min(...ks.map((k) => ws[k][1])), r: Math.max(...ks.map((k) => ws[k][1] + ws[k][3])) }));
    const area = new Map();
    for (const row of rows) {
      const beside = (o) => o !== row && o.l < row.r && o.r > row.l;
      const up = Math.max(0, ...rows.filter((o) => beside(o) && o.b <= row.t + 0.3).map((o) => o.b)), dn = Math.min(100, ...rows.filter((o) => beside(o) && o.t >= row.b - 0.3).map((o) => o.t));
      const t = row.t - Math.min(1.2, Math.max(0, (row.t - up) / 2)), b = row.b + Math.min(1.2, Math.max(0, (dn - row.b) / 2));
      row.ks.forEach((k, i) => { const x = ws[k][1], nx = i + 1 < row.ks.length ? ws[row.ks[i + 1]][1] : ws[k][1] + ws[k][3] + 1.5; area.set(k, [x, t, Math.max(0.3, nx - x), b - t]); });
    }
    const tl = document.createElement("div");
    tl.className = "pg-words"; tl.lang = "ne"; tl.setAttribute("aria-hidden", "true");
    ws.forEach((w, k) => {
      const a = area.get(k); if (!a) return;
      const s = document.createElement("span");
      s.dataset.k = k; s.textContent = w[0] + " ";
      s.style.cssText = `left:${a[0]}%;top:${a[1]}%;width:${a[2]}%;height:${a[3]}%;font-size:${(w[4] * ratio * 0.62).toFixed(2)}cqw;line-height:${(a[3] * ratio).toFixed(2)}cqw`;
      tl.append(s);
    });
    pg.append(tl);
  }
  // the words lie over the marks: a click on a word over a law, a citation or a highlight goes to that
  const under = (x, y) => document.elementsFromPoint(x, y).find((e) => e.matches(".pm.ft-law, a.pm-cite, .pn, .pm-unclear"));
  pdf.addEventListener("mouseover", (e) => {
    if (!e.target.matches(".pg-words span")) return;
    const m = under(e.clientX, e.clientY);
    e.target.style.cursor = m ? (m.matches(".pm-unclear") ? "help" : "pointer") : "";
    e.target.title = m ? m.title : "";
  });
  pdf.addEventListener("click", (e) => {
    if (pinning) return;
    const pn = e.target.closest(".pn-go");
    if (pn) { openNote(+pn.dataset.nid, pn); return; }
    if (!e.target.closest(".pg-words")) return;
    if (!getSelection().isCollapsed) return;
    const m = under(e.clientX, e.clientY);
    if (!m) return;
    if (m.matches(".pn")) { openNote(+m.dataset.nid, m); return; }
    e.stopPropagation();
    m.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey }));
  });

  // ---------------------------------------------------------------- hover card for a cited section (2026-12-21)
  // the same card a text judgement shows (static/reader.js "hover card for a cited section"): the section's official text,
  // loaded by the viewer's statute box. Mouse only; the marks lie under the words layer, so they are found under the pointer.
  if (matchMedia("(hover: hover)").matches) {
    const me = new Promise((ok) => {
      if (window.najirKoshViewer) { ok(window.najirKoshViewer.me); return; }
      document.addEventListener("najirkosh:me", (e) => ok(e.detail), { once: true });
      setTimeout(() => ok(null), 10000);
    });
    let card = null, cur = null, showT = 0, hideT = 0;
    const same = (a, b) => a && b && a.dataset.v === b.dataset.v && a.parentElement === b.parentElement;   // one section can be several boxes
    const drop = () => { clearTimeout(showT); clearTimeout(hideT); if (card) card.remove(); card = null; cur = null; };
    const hideCard = () => { clearTimeout(showT); clearTimeout(hideT); hideT = setTimeout(drop, 180); };
    const place = (pop, el) => {
      const r = el.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
      const below = r.bottom + 8 + h < innerHeight || r.top < h + 8;
      pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + scrollX + "px";
      pop.style.top = (below ? r.bottom + 8 : r.top - h - 8) + scrollY + "px";
    };
    const secAt = (e) => (e.target.closest && e.target.closest(".pg") && !pdf.classList.contains("plain") && !pinning)
      ? document.elementsFromPoint(e.clientX, e.clientY).find((x) => x.matches(".pm.ft-law[data-law='prov']")) || null : null;
    pdf.addEventListener("mousemove", (e) => {
      if (card && card.contains(e.target)) return;
      const el = secAt(e);
      if (!el) { if (cur) hideCard(); return; }
      clearTimeout(hideT);
      if (same(el, cur) || document.body.classList.contains("sheet-open") || !getSelection().isCollapsed) return;
      if (card) { card.remove(); card = null; }
      cur = el; clearTimeout(showT);
      showT = setTimeout(async () => {
        const m = await me;
        if (cur !== el) return;
        const c = document.createElement("div");
        c.className = "rd-pop rd-seccard"; c.setAttribute("role", "tooltip");
        const name = el.title || NE(el.dataset.v);
        if (m && m.statutes && !m.locked) {
          c.innerHTML = `<p class="sc-name" lang="ne">${esc(name)}</p><section class="statute" data-prov="${esc(el.dataset.v)}" data-cid="${caseId}"${el.dataset.guess ? ` data-guess="${esc(el.dataset.guess)}"` : ""}></section><p class="sc-hint" lang="en">Click the section for its full page and the judgements citing it.</p>`;
        } else if (m && m.locked) {
          c.innerHTML = `<p class="sc-name" lang="ne">${esc(name)}</p><p class="sc-hint" lang="en">The section's official text shows here with a free account. Click the section for options.</p>`;
        } else return;
        card = c;
        document.body.append(c);
        place(c, el);
        c.addEventListener("mouseenter", () => clearTimeout(hideT));
        c.addEventListener("mouseleave", (ev) => { if (!secAt(ev) || !same(secAt(ev), cur)) hideCard(); });
        const box = c.querySelector(".statute");
        if (box) {
          try { (await window.najirKoshViewer.loadStatutes()).loadBox(box); if (card === c) place(c, el); }
          catch (err) { box.innerHTML = `<div class="st-na"><b>Official text: information unavailable</b></div>`; }
        }
      }, 380);
    });
    pdf.addEventListener("mouseleave", (e) => { if (cur && !(card && card.contains(e.relatedTarget))) hideCard(); });
    pdf.addEventListener("click", drop, true);
    addEventListener("scroll", () => { if (card && !card.matches(":hover")) drop(); }, { passive: true });
    addEventListener("keydown", (e) => { if (e.key === "Escape" && card) drop(); });
  }

  // ---------------------------------------------------------------- selecting words
  // [{page, first, last, rects, quote}] for what is selected, whole words, one entry a page
  function picked() {
    const sel = getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return [];
    const r = sel.getRangeAt(0), out = [];
    if (!pdf.contains(r.startContainer) && !pdf.contains(r.endContainer)) return [];
    const one = (n, o, end) => {              // the word a boundary falls in, unless it only touches it
      const s = n.nodeType === 3 && n.parentElement.matches(".pg-words span") ? n.parentElement : null;
      return s && (end ? o === 0 : o >= n.data.length) ? s : null;
    };
    const skip = [one(r.startContainer, r.startOffset, false), one(r.endContainer, r.endOffset, true)];
    for (const pg of pdf.querySelectorAll(".pg")) {
      if (!pg._words || !r.intersectsNode(pg)) continue;
      const ks = [...pg.querySelectorAll(".pg-words span")].filter((s) => r.intersectsNode(s) && !skip.includes(s)).map((s) => +s.dataset.k);
      if (ks.length) out.push({ page: pageNo(pg), rects: boxes(pg._words, ks), quote: pg._words.slice(Math.min(...ks), Math.max(...ks) + 1).map((w) => w[0]).join(" "),
        unsure: pg._words.slice(Math.min(...ks), Math.max(...ks) + 1).some((w) => w.length < 2 || w[6]) });
    }
    return out;
  }
  function boxes(ws, ks) {
    const by = new Map();
    for (const k of ks) {
      const [, l, t, w, h, ln] = ws[k], b = by.get(ln);
      if (b) { b[0] = Math.min(b[0], l); b[2] = Math.max(b[2], l + w); } else by.set(ln, [l, t, l + w, h]);
    }
    return [...by.values()].map(([l, t, r, h]) => [l, t, r - l, h].map((v) => Math.round(v * 100) / 100));
  }
  const box = (cls, [l, t, w, h]) => {
    const d = document.createElement("span"); d.className = cls;
    d.style.cssText = `left:${l}%;top:${t}%;width:${w}%;height:${h}%`;
    return d;
  };
  // the legal dictionary (dictionary.js), for a word or short phrase; its own floating chip stays away from the pages
  document.documentElement.classList.add("rd-selbar-on");
  const dictWords = (got) => {
    const t = got.map((g) => g.quote).join(" ").replace(/^[\s"'“”‘’(),.।:;?!-]+|[\s"'“”‘’(),.।:;?!-]+$/g, "");
    return window.najirKoshDictionary && t && t.length <= 80 && t.split(" ").length <= 8 && (/[\u0900-\u097F]/.test(t) || /^[A-Za-z][A-Za-z '\-]*$/.test(t)) ? t : "";
  };
  let live = [], bar = null, raf = 0, timer = 0;
  const clearLive = () => { live.forEach((x) => x.remove()); live = []; };
  const closeBar = () => { if (bar) { bar.remove(); bar = null; } };
  document.addEventListener("selectionchange", () => {
    if (!raf) raf = requestAnimationFrame(() => {
      raf = 0; clearLive();
      for (const p of picked()) for (const b of p.rects) { const d = box("pn-live", b); pgOf(p.page).append(d); live.push(d); }
    });
    if (!TOUCH) return;
    if (bar) bar.classList.add("moving");
    clearTimeout(timer);
    timer = setTimeout(() => { if (!getSelection().isCollapsed) showBar(); else if (bar) bar.classList.remove("moving"); }, 350);
  });
  document.addEventListener("mouseup", (e) => { if (!TOUCH && !(e.target.closest && e.target.closest(".rd-pop"))) setTimeout(showBar, 10); });
  document.addEventListener("keyup", (e) => { if (e.shiftKey || e.key === "Shift") setTimeout(showBar, 10); });
  function showBar() {
    const got = picked();
    closeBar();
    if (!got.length) return;
    const dw = dictWords(got), unsure = got.some((g) => g.unsure);
    bar = document.createElement("div");
    bar.className = "rd-pop rd-selbar" + (TOUCH ? " touch" : ""); bar.setAttribute("role", "toolbar"); bar.setAttribute("aria-label", "Highlight"); bar.lang = "en";
    bar.innerHTML = (canNote ? `<span class="sb-group" role="group" aria-label="Highlight">${COLOURS.map((c) => `<button type="button" class="sw c-${c}" data-c="${c}" title="Highlight (${c})" aria-label="Highlight ${c}"></button>`).join("")}</span><button type="button" data-note="1" title="Highlight and write a note">✎ Note</button>` : "")
      + `<button type="button" data-copy="1" title="Copy the scanned text with the case's citation, page and link">${TOUCH ? "Copy" : "Copy with citation"}</button>`
      + (dw ? `<button type="button" data-dict="1" title="Look up in the Law Commission's legal dictionary"><span lang="ne">शब्दकोश</span></button>` : "")
      + (unsure ? `<span class="sb-unsure" title="Copied or looked-up words may differ from the page">Not read clearly from the scan: check against the page</span>` : "");
    document.body.append(bar);
    const last = live.length ? live : [...pgOf(got[0].page).children], a = last[0].getBoundingClientRect(), z = last[last.length - 1].getBoundingClientRect();
    const w = bar.offsetWidth, h = bar.offsetHeight;
    let y = TOUCH ? (z.bottom + 34 + h < innerHeight ? z.bottom + 34 : a.top - h - 64) : (a.top - h - 8 > 64 ? a.top - h - 8 : z.bottom + 8);
    y = Math.max(8, Math.min(y, innerHeight - h - 8));
    bar.style.left = Math.max(8, Math.min(a.left + a.width / 2 - w / 2, innerWidth - w - 8)) + scrollX + "px";
    bar.style.top = y + scrollY + "px";
    bar.addEventListener("mousedown", (e) => e.preventDefault());
    let tapped = false;
    const act = async (e) => {
      const b = e.target.closest("button"); if (!b) return;
      const rect = { left: a.left, right: z.right, top: a.top, bottom: z.bottom };
      closeBar(); getSelection().removeAllRanges(); clearLive();
      if (b.dataset.dict) { window.najirKoshDictionary.lookUp(dw, rect, { unsure }); return; }
      if (b.dataset.copy) {
        const cite = ($("copycite") || { dataset: {} }).dataset.cite || "", url = location.origin + location.pathname + "#p-" + got[0].page;
        const t = got.map((g) => g.quote).join(" ");
        try { await navigator.clipboard.writeText(`“${t}”\n${cite}, पृष्ठ ${NE(got[0].page)}\n${url}`); toast(unsure ? "Copied, but the scan isn't clear here. Check every word against the page" : "Copied. Check it against the page before quoting"); }
        catch (err) { toast("Could not copy"); }
        return;
      }
      try {
        const made = [];
        for (const g of got) { const n = await post({ page: g.page, rects: g.rects, quote: g.quote, colour: b.dataset.c || "yellow", note: "" }); NOTES.push(n); paint(n); made.push(n); }
        sideList();
        if (b.dataset.note) openNote(made[0].id);
      } catch (err) { toast(err.message || "Could not keep the highlight"); }
    };
    bar.addEventListener("pointerdown", (e) => { if (e.pointerType !== "mouse" && e.target.closest("button")) { e.preventDefault(); tapped = true; act(e); } });
    bar.addEventListener("click", (e) => { if (tapped) { tapped = false; return; } act(e); });
  }

  // ---------------------------------------------------------------- kept highlights and pins
  const unpaint = (id) => pdf.querySelectorAll(`[data-nid="${id}"]`).forEach((x) => x.remove());
  function paint(n) {
    const pg = n.page && pgOf(n.page);
    if (!pg || !n.rects) return;
    const tip = n.note ? (n.note.length > 160 ? n.note.slice(0, 160) + "…" : n.note) : "Your highlight";
    const go = (cls, l, t) => {                     // what opens the note, over everything else on the page
      const b = document.createElement("button");
      b.type = "button"; b.className = "pn-go " + cls + " c-" + n.colour; b.dataset.nid = n.id; b.title = tip; b.textContent = "✎";
      b.setAttribute("aria-label", "Your note: " + tip); b.style.left = l + "%"; b.style.top = t + "%"; pg.append(b);
    };
    if (!n.rects[0][2]) { go("pn-pin", n.rects[0][0], n.rects[0][1]); return; }
    n.rects.forEach((r) => { const d = box("pn c-" + n.colour, r); d.dataset.nid = n.id; d.title = tip; pg.append(d); });
    const z = n.rects[0];
    if (n.note) go("pn-end", 96.5, z[1]);       // in the margin, clear of the words
  }
  let pop = null;
  const closeNote = () => { if (pop) { const p = pop; pop = null; p.remove(); if (p._gone) p._gone(); } };
  function noteBox(el, n, save, remove) {
    closeNote(); closeBar();
    pop = document.createElement("div");
    const me = pop;
    pop.className = "rd-pop rd-notepop"; pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Your note"); pop.lang = "en";
    pop.innerHTML = `<div class="np-sw">${COLOURS.map((c) => `<button type="button" class="sw c-${c}${c === n.colour ? " on" : ""}" data-c="${c}" aria-label="${c}"></button>`).join("")}${remove ? `<button type="button" class="np-del">Remove</button>` : ""}</div>
      <textarea rows="4" placeholder="Your note" aria-label="Your note">${esc(n.note)}</textarea>
      <div class="np-row"><button type="button" class="btn small primary np-save">Save note</button><button type="button" class="btn small np-close">Close</button><span class="np-state" role="status"></span></div>`;
    document.body.append(pop);
    const r = el.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + scrollX + "px";
    pop.style.top = (r.bottom + 8 + h > innerHeight && r.top - h - 8 > 60 ? r.top - h - 8 : r.bottom + 8) + scrollY + "px";
    const ta = pop.querySelector("textarea"), state = pop.querySelector(".np-state");
    ta.focus({ preventScroll: true });
    if (TOUCH && window.visualViewport) setTimeout(() => {        // clear of the on-screen keyboard
      const b = me.getBoundingClientRect(), foot = visualViewport.offsetTop + visualViewport.height;
      if (me.isConnected && b.bottom > foot - 8) scrollBy(0, b.bottom - foot + 8);
    }, 400);
    const run = async (f) => { try { await f(); return true; } catch (e) { state.textContent = e.message || "Not saved, try again"; return false; } };
    me.addEventListener("click", async (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.c) { me.querySelectorAll(".sw").forEach((x) => x.classList.toggle("on", x === b)); await run(() => save({ colour: b.dataset.c }, false)); }
      else if (b.classList.contains("np-save")) { if (await run(() => save({ note: ta.value }, true))) closeNote(); }
      else if (b.classList.contains("np-close")) closeNote();
      else if (b.classList.contains("np-del")) { if (await run(remove)) closeNote(); }
    });
    ta.addEventListener("keydown", (e) => { if (e.key === "Escape") closeNote(); if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) me.querySelector(".np-save").click(); });
    return pop;
  }
  function openNote(id, at) {
    const n = NOTES.find((x) => x.id === id), el = at || pdf.querySelector(`[data-nid="${id}"]`);
    if (!n || !el) return;
    noteBox(el, n, async (patch) => {
      const r = await api("/api/notes/" + id, "PUT", patch);
      if (!r.ok) throw new Error("Not saved, try again");
      Object.assign(n, (await r.json()).item); unpaint(id); paint(n); sideList();
    }, async () => {
      const r = await api("/api/notes/" + id, "DELETE");
      if (!r.ok) throw new Error("Not removed, try again");
      NOTES = NOTES.filter((x) => x.id !== id); unpaint(id); sideList();
    });
  }
  document.addEventListener("mousedown", (e) => {
    if (pop && !pop.contains(e.target) && !e.target.closest(".pn-go")) { if (pop.querySelector("textarea").value.trim() && pop._gone) return; closeNote(); }   // a new pin's words are not thrown away by a click beside it
    if (bar && !bar.contains(e.target)) closeBar();
  });

  // ---------------------------------------------------------------- a pin: the button, then a click on the spot
  let pinning = false;
  const pinBtn = document.createElement("button");
  pinBtn.type = "button"; pinBtn.className = "btn small pg-pin"; pinBtn.lang = "en"; pinBtn.hidden = true;
  const setPin = (on) => {
    pinning = on; pdf.classList.toggle("pinning", on); pinBtn.setAttribute("aria-pressed", on);
    pinBtn.textContent = on ? "Click a spot…" : "✎ Pin a note";
    pinBtn.title = on ? "Click anywhere on a page, or press Esc" : "Put a note on any spot of a page, such as a stamp or handwriting";
  };
  setPin(false);
  pinBtn.onclick = () => setPin(!pinning);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && pinning) setPin(false); });
  pdf.addEventListener("click", (e) => {
    const pg = pinning && e.target.closest(".pg");
    if (!pg) return;
    e.preventDefault(); e.stopPropagation(); setPin(false);
    const r = pg.getBoundingClientRect(), at = [(e.clientX - r.left) / r.width * 100, (e.clientY - r.top) / r.height * 100].map((v) => Math.round(v * 100) / 100);
    const tmp = document.createElement("button");
    tmp.type = "button"; tmp.className = "pn-pin pn-new c-yellow"; tmp.textContent = "✎"; tmp.style.left = at[0] + "%"; tmp.style.top = at[1] + "%"; pg.append(tmp);
    const n = { colour: "yellow", note: "" };
    const p = noteBox(tmp, n, async (patch, words) => {
      Object.assign(n, patch); tmp.className = "pn-pin pn-new c-" + n.colour;
      if (!words) return;
      if (!n.note.trim()) throw new Error("Write something first");
      const it = await post({ page: pageNo(pg), rects: [[...at, 0, 0]], quote: "", colour: n.colour, note: n.note });
      NOTES.push(it); paint(it); sideList();
    }, null);
    p._gone = () => tmp.remove();
  }, true);

  // ---------------------------------------------------------------- the list at the side, and arriving at one (#n-12)
  function sideList() {
    const side = document.querySelector(".vw-side"); if (!side) return;
    let b = side.querySelector(".vw-mynotes");
    const list = NOTES.filter((n) => n.page).sort((x, y) => x.page - y.page || x.rects[0][1] - y.rects[0][1]);
    if (!list.length) { if (b) b.remove(); return; }
    if (!b) { b = document.createElement("section"); b.className = "vw-list vw-mynotes"; const toc = side.querySelector(".vw-toc"); toc ? toc.after(b) : side.prepend(b); }
    const cut = (t, n) => esc(t.length > n ? t.slice(0, n) + "…" : t);
    b.innerHTML = `<h2><span lang="ne">मेरा टिप्पणी</span> <span class="en" lang="en">Your highlights</span> <span class="count">${NE(list.length)}</span></h2>
      <ul>${list.map((n) => `<li class="c-${n.colour}"><a href="#n-${n.id}" data-nid="${n.id}">${n.quote ? `<span class="mq" lang="ne">${cut(n.quote, 110)}</span>` : ""}${n.note ? `<span class="mn">${cut(n.note, 140)}</span>` : ""}<span class="meta" lang="en">page ${NE(n.page)}</span></a></li>`).join("")}</ul>
      <p class="meta" lang="en"><a href="/notes">All my notes →</a></p>`;
    b.onclick = (e) => { const a = e.target.closest("a[data-nid]"); if (a) { e.preventDefault(); goTo(+a.dataset.nid); } };
  }
  function goTo(id) {
    if (pdf.hidden) $("scanswap").click();
    const els = [...pdf.querySelectorAll(`[data-nid="${id}"]`)];
    if (!els.length) return;
    els[0].scrollIntoView({ block: "center" });
    els.forEach((x) => x.classList.add("pulse")); setTimeout(() => els.forEach((x) => x.classList.remove("pulse")), 2400);
  }

  const start = async (m) => {
    if (!m) return;
    token = m.token || null;
    canNote = !!(m.reader && m.reader.notes) && (!m.hosted || !!m.user);
    if (!canNote) return;
    const r = await api("/api/notes/case/" + caseId).catch(() => null);
    if (!r || !r.ok) { canNote = false; return; }
    NOTES = (await r.json()).items || [];
    NOTES.forEach(paint); sideList();
    const sw = $("pgsw"); if (sw) sw.after(pinBtn);
    pinBtn.hidden = pdf.hidden;
    new MutationObserver(() => { pinBtn.hidden = pdf.hidden; if (pdf.hidden) setPin(false); }).observe(pdf, { attributes: true, attributeFilter: ["hidden"] });
    const h = location.hash.match(/^#n-(\d+)$/); if (h) goTo(+h[1]);
  };
  if (window.najirKoshViewer) start(window.najirKoshViewer.me);
  else document.addEventListener("najirkosh:me", (e) => start(e.detail), { once: true });
})();
