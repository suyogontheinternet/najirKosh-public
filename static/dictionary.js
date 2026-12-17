/* NajirKosh: the Law Commission's कानूनी शब्दकोश. Select a word anywhere (a judgement, a headnote) and press the
   "शब्दकोश" chip, or open the box with the masthead button or the D key. Entries are shown exactly as the dictionary prints
   them, with the page and a link to that page of the official PDF. Matches found only by removing an ending are marked
   uncertain; near spellings are offered as "possibly", never as the answer.
   Loaded only when data/dictionary.sqlite3 exists (nkp/laws.py). */
(() => {
  const $ = document.getElementById.bind(document);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NUM = "०१२३४५६७८९";
  const ne = (n) => String(n).replace(/\d/g, (d) => NUM[d]);
  const DEV = /[ऀ-ॿ]/;
  // phones and tablets: a long press selects a word without any mouseup, and the phone's own copy menu sits above it
  const TOUCH = matchMedia("(pointer: coarse)").matches || "ontouchstart" in window;
  let lastTouch = 0;
  addEventListener("touchstart", () => { lastTouch = Date.now(); }, { passive: true, capture: true });

  // the box opens from the श button in the masthead, the D key, or a selected word
  // (on the map, beside the masthead buttons; on a judgement page, in its #dict-slot)
  const fz = document.getElementById("fz-btn"), slot = document.getElementById("dict-slot");
  const openBtn = `<button id="dict-open" class="iconbtn dictbtn" title="Legal dictionary: कानूनी शब्दकोश, Nepal Law Commission (D). Or select a word and press the शब्दकोश chip" aria-label="Legal dictionary">श</button>`;
  if (fz) fz.insertAdjacentHTML("beforebegin", openBtn);
  else if (slot) slot.innerHTML = openBtn;
  document.body.insertAdjacentHTML("beforeend",
    `<button id="dict-chip" class="dict-chip hidden" type="button" title="Look up the selected words in the Law Commission's legal dictionary">शब्दकोश</button>
     <div id="dict-pop" class="dict-pop hidden" role="dialog" aria-label="Legal dictionary">
       <div class="dict-head"><span class="dict-title">कानूनी शब्दकोश <span class="dict-sub">Nepal Law Commission</span></span>
         <button id="dict-close" class="linkbtn" aria-label="Close dictionary" title="Close (Esc)">×</button></div>
       <div class="dict-search"><input id="dict-q" type="search" placeholder="Type a word: अंश, हदम्याद, adalat, family…" autocomplete="off" aria-label="Word to look up">
         <div id="dict-complete" class="dict-complete hidden"></div></div>
       <div id="dict-body" class="dict-body" aria-live="polite"></div>
     </div>`);
  const chip = $("dict-chip"), pop = $("dict-pop"), body = $("dict-body"), input = $("dict-q"), comp = $("dict-complete");
  // hosted, signed out (nkp/laws.py): every look-up asks for a free account instead of answering
  const LOCKED = !!window.NAJIRKOSH_LAWS_LOCKED;
  const back = () => encodeURIComponent(location.pathname + location.search + location.hash);
  const lockedNote = (q) => `<div class="dict-lock"><p>${q ? `See what <b>${esc(q)}</b> means in` : "Look up any word in"} the Nepal Law Commission's कानूनी शब्दकोश, exactly as printed, with its page. Free with an account.</p>
    <a class="btn small primary" href="/signup?next=${back()}">Create a free account</a> <a class="linkbtn" href="/login?next=${back()}">Sign in</a></div>`;

  // ------------------------------------------------------------------ selecting a word
  let selText = "", selRect = null;
  function selectionText() {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return null;
    const node = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (!node || node.closest("input, textarea, select, #dict-pop, .dict-chip")) return null;
    const t = sel.toString().replace(/\s+/g, " ").trim();
    if (!t || t.length > 80 || t.split(" ").length > 8) return null;
    if (!DEV.test(t) && !/^[A-Za-z][A-Za-z '\-]*$/.test(t)) return null;
    return { t, rect: sel.getRangeAt(0).getBoundingClientRect() };
  }
  function placeNear(el, rect, below = true) {
    const w = el.offsetWidth, h = el.offsetHeight, m = 8;
    let x = Math.min(Math.max(m, rect.left), innerWidth - w - m);
    let y = below ? rect.bottom + 6 : rect.top - h - 6;
    if (y + h > innerHeight - m) y = Math.max(m, rect.top - h - 6);
    if (y < m) y = Math.min(innerHeight - h - m, rect.bottom + 6);
    el.style.left = x + "px"; el.style.top = y + "px";
  }
  // in a judgement's text the reader's selection bar (reader.js) offers the dictionary itself, beside the words, so
  // the chip stays out of the way there: one control per selection, never two on top of each other
  const readerOwns = () => {
    if (!document.documentElement.classList.contains("rd-selbar-on")) return false;
    const sel = window.getSelection(), n = sel && sel.anchorNode;
    const el = n && (n.nodeType === 1 ? n : n.parentElement);
    return !!(el && el.closest(".fulltext, .pg-words"));
  };
  function maybeChip() {
    if (readerOwns()) { chip.classList.add("hidden"); return; }
    const s = selectionText();
    if (!s) { chip.classList.add("hidden"); return; }
    selText = s.t; selRect = s.rect;
    chip.classList.remove("hidden");
    // on a touch screen below the words, clear of the phone's own copy menu above them
    placeNear(chip, { left: s.rect.right - 10, right: s.rect.right, top: s.rect.top, bottom: s.rect.bottom }, TOUCH);
  }
  document.addEventListener("mouseup", (e) => { if (!(e.target.closest && e.target.closest("#dict-chip"))) setTimeout(maybeChip, 0); });
  document.addEventListener("keyup", (e) => { if (e.shiftKey || e.key === "Shift") setTimeout(maybeChip, 0); });
  let selTimer = null;
  document.addEventListener("selectionchange", () => {
    if (!chip.classList.contains("hidden") && !selectionText()) chip.classList.add("hidden");
    if (TOUCH) { clearTimeout(selTimer); selTimer = setTimeout(maybeChip, 350); }    // once the long press settles
  });
  function chipGo() { if (chip.classList.contains("hidden")) return; chip.classList.add("hidden");
    if (TOUCH) window.getSelection().removeAllRanges();    // and with it the phone's copy menu over the box
    open(selRect); look(selText); }
  chip.addEventListener("mousedown", (e) => e.preventDefault());       // keep the selection
  // a tap acts at once: the tap itself may clear the selection (and so hide the chip) before its click arrives
  chip.addEventListener("pointerdown", (e) => { if (e.pointerType !== "mouse") { e.preventDefault(); chipGo(); } });
  chip.addEventListener("click", chipGo);
  // reader.js: look these words up, the box placed by the words (rect, in the viewport)
  // scan: the words come from a scanned page (pdfnotes.js): {unsure: they may be misread}
  window.najirKoshDictionary = { lookUp(text, rect, scan) { chip.classList.add("hidden"); open(rect); look(text, scan); }, isOpen: () => !pop.classList.contains("hidden") };

  // ------------------------------------------------------------------ the box
  let popRect = null;
  function open(rect) {
    pop.classList.remove("hidden");
    popRect = rect || null;
    if (rect) placeNear(pop, rect, true);
    else { pop.style.left = Math.max(8, innerWidth - pop.offsetWidth - 24) + "px"; pop.style.top = "64px"; }
  }
  // the box grows once its entries arrive (State has many): place it again so it stays on screen and scrolls inside
  function fit() {
    if (pop.classList.contains("hidden")) return;
    if (popRect) placeNear(pop, popRect, true);
    // the visible height: on a phone, what the on-screen keyboard leaves
    const vh = window.visualViewport ? visualViewport.height : innerHeight;
    pop.style.maxHeight = TOUCH ? Math.max(160, vh - pop.getBoundingClientRect().top - 8) + "px" : "";
    const r = pop.getBoundingClientRect();
    if (r.bottom > vh - 8) pop.style.top = Math.max(8, vh - r.height - 8) + "px";
  }
  addEventListener("resize", fit);
  if (window.visualViewport) visualViewport.addEventListener("resize", fit);
  function close() { pop.classList.add("hidden"); comp.classList.add("hidden"); }
  if ($("dict-open")) $("dict-open").addEventListener("click", () => {
    if (!pop.classList.contains("hidden")) { close(); return; }
    open(null); input.focus(); input.select();
    if (LOCKED) { body.innerHTML = lockedNote(""); return; }
    if (!body.innerHTML) body.innerHTML = `<p class="dict-note">Definitions are shown exactly as printed in the Law Commission's कानूनी शब्दकोश (first edition, २०८२), with the page. Select a word in a judgement to look it up.</p>`;
  });
  $("dict-close").addEventListener("click", close);
  document.addEventListener("keydown", function onDictKey(e) {
    if (e.key === "Escape" && !pop.classList.contains("hidden")) { e.stopImmediatePropagation(); close(); return; }
    if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
    if ((e.key === "d" || e.key === "D") && $("dict-open")) { e.preventDefault(); $("dict-open").click(); }
  }, true);
  document.addEventListener("mousedown", (e) => {
    if (pop.classList.contains("hidden") || (e.target.closest && e.target.closest("#dict-pop, #dict-open, #dict-chip"))) return;
    close();
    // a tap outside only closes the box: it must not also open the case or link under the finger
    if (Date.now() - lastTouch < 800) {
      const eat = (ev) => { ev.preventDefault(); ev.stopPropagation(); };
      document.addEventListener("click", eat, { capture: true, once: true });
      setTimeout(() => document.removeEventListener("click", eat, true), 600);
    }
  });

  let compTimer = null, compSeq = 0;
  input.addEventListener("input", () => {
    clearTimeout(compTimer);
    const q = input.value.trim();
    if (!q || LOCKED) { comp.classList.add("hidden"); return; }
    compTimer = setTimeout(async () => {
      const my = ++compSeq;
      const list = await fetch("/api/dictionary/complete?q=" + encodeURIComponent(q)).then((r) => r.json()).catch(() => []);
      if (my !== compSeq) return;
      // headwords found from romanized letters (adalat -> अदालत) come last, under a "sounds like" label
      let labelled = false;
      comp.innerHTML = list.map((x) => {
        if (!x.roman) return `<button type="button" data-id="${x.id}" data-head="${esc(x.head)}" lang="ne">${esc(x.head)}</button>`;
        const lab = labelled ? "" : `<div class="dict-comp-label">Sounds like “${esc(q)}”: suggestions</div>`;
        labelled = true;
        return lab + `<button type="button" data-id="${x.id}" data-head="${esc(x.head)}"><span lang="ne">${esc(x.head)}</span> <span class="dict-rom">${esc(x.roman)}</span></button>`;
      }).join("");
      comp.classList.toggle("hidden", !list.length);
    }, 150);
  });
  comp.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-id]");
    if (b) { comp.classList.add("hidden"); input.value = b.dataset.head; showEntry(b.dataset.id); }
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); comp.classList.add("hidden"); look(input.value); }
    if (e.key === "ArrowDown" && !comp.classList.contains("hidden")) { e.preventDefault(); comp.querySelector("button")?.focus(); }
  });

  // ------------------------------------------------------------------ a hint under a search
  // a search of a few words that is (or contains) a dictionary headword: offer its meaning. Signed out on the hosted
  // site, the hint is a reason to create a free account (the look-up there shows the sign-up note).
  document.addEventListener("najirkosh:searched", async (e) => {
    const { q, r, prov, seq, box, current } = e.detail;
    const text = (r && r.converted ? r.converted.to : q).trim();
    // a law's name gets the official-text hint (statutes.js) instead
    if (prov || !text || text.split(/\s+/).length > 4 || /[0-9०-९]/.test(text) || /ऐन|संहिता|संविधान|नियमावली|अध्यादेश/.test(text)) return;
    const d = await fetch("/api/dictionary/has?q=" + encodeURIComponent(text)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    if (!d || !d.heads || !d.heads.length || current() !== seq || !box.isConnected) return;
    const hints = box.querySelector(".lawhints") || box.appendChild(Object.assign(document.createElement("div"), { className: "lawhints" }));
    const btns = d.heads.map((h) => `<button class="linkbtn" type="button" data-head="${esc(h.q)}" lang="ne">${esc(h.head)}</button>`);
    const words = btns.length > 1 ? btns.slice(0, -1).join(", ") + " and " + btns[btns.length - 1] : btns[0];
    const mean = btns.length > 1 ? "mean" : "means";
    hints.insertAdjacentHTML("beforeend", `<div class="searchtip lawhint" data-hint="dict"><span class="lh-tag" lang="ne">शब्दकोश</span> ` + (LOCKED
      ? `See what ${words} ${mean} in the Nepal Law Commission's legal dictionary. Free with an account: <a href="/signup?next=${back()}">create a free account</a> or <a href="/login?next=${back()}">sign in</a>.`
      : `What ${words} ${mean} in the Nepal Law Commission's legal dictionary.`) + `</div>`);
    for (const b of hints.querySelectorAll('[data-hint="dict"] [data-head]')) b.onclick = () => { open(null); look(b.dataset.head); };
  });

  // ------------------------------------------------------------------ results
  let seq = 0;
  async function look(q, scan) {
    q = (q || "").trim();
    if (!q) return;
    input.value = q;
    const my = ++seq;
    if (LOCKED) { body.innerHTML = lockedNote(q); return; }
    body.innerHTML = `<p class="dict-note">Looking up…</p>`;
    const r = await fetch("/api/dictionary?q=" + encodeURIComponent(q)).then((x) => x.json()).catch(() => null);
    if (my === seq) render(r, q, scan);
  }
  async function showEntry(id) {
    const my = ++seq;
    const r = await fetch("/api/dictionary/entry/" + encodeURIComponent(id)).then((x) => x.json()).catch(() => null);
    if (my === seq) render(r, r && r.query);
  }
  function cite(e, src) {
    const pages = e.page_end && e.page_end !== e.page ? `pp. ${ne(e.page)}–${ne(e.page_end)}` : `p. ${ne(e.page)}`;
    return `<div class="dict-cite">${esc(src.title)} (${esc(src.publisher)}, ${esc(src.edition)}), ${pages}
      · <a href="/api/dictionary/pdf#page=${e.pdf_page}" target="_blank" rel="noopener" title="Open this page of the official PDF">see the page ↗</a></div>`;
  }
  function entryHtml(e, src) {
    // the entry's own text, untouched; only its opening headword is set in bold (the text begins with it)
    const t = e.text, h = e.head;
    const txt = t.startsWith(h) ? `<b>${esc(h)}</b>${esc(t.slice(h.length))}` : esc(t);
    return `<article class="dict-entry"><p lang="ne">${txt}</p>
      ${e.unclear ? `<p class="dict-warn small">A character here could not be read from the PDF and is shown as [?]. Check the page.</p>` : ""}
      ${cite(e, src)}</article>`;
  }
  function render(r, q, scan) {
    if (!r) { body.innerHTML = `<p class="dict-warn">Couldn't reach the dictionary. Is NajirKosh still running?</p>`; return; }
    if (r.status === "unavailable") { body.innerHTML = `<p class="dict-warn">The dictionary hasn't been set up on this computer yet.</p>`; return; }
    const src = r.source || {};
    let h = "";
    if (scan && scan.unsure) h += `<p class="dict-uncertain"><b>Not read clearly from the scan.</b> It was read as “${esc(q)}”, which may be wrong. Compare it with the page and correct it in the box above if needed.</p>`;
    else if (scan && r.status === "none") h += `<p class="dict-note">This was read from a scanned page. If it differs from the page, correct it in the box above.</p>`;
    if (r.status === "none") {
      if (r.roman && r.roman.length) {
        // romanized Nepali: the dictionary is in Devanagari, so offer headwords that sound like it, never as the answer
        h += `<p class="dict-none">“${esc(q)}” is not an entry as typed. The dictionary is in Nepali script.</p>
              <p class="dict-note">Suggestions: headwords that sound like “${esc(q)}”. Pick one to see its entry.</p>
              <div class="dict-sugg">${r.roman.map((s) => `<button type="button" class="chip" data-id="${s.id}" data-head="${esc(s.head)}"><span lang="ne">${esc(s.head)}</span> <span class="dict-rom">${esc(s.roman)}</span></button>`).join("")}</div>`;
      } else
      h += `<p class="dict-none">“${esc(q)}” is not in the Law Commission dictionary.</p>`;
      if (r.suggestions && r.suggestions.length)
        h += `<p class="dict-note">Possibly a different spelling of one of these. They are <b>not</b> a match for your word:</p>
              <div class="dict-sugg">${r.suggestions.map((s) => `<button type="button" class="chip" data-id="${s.id}">${esc(s.head)}</button>`).join("")}</div>`;
    }
    for (const m of r.matches || []) {
      if (m.how === "stemmed")
        h += `<p class="dict-uncertain"><b>Uncertain match.</b> “${esc(m.from)}” is not itself an entry. Shown below is “${esc(m.matched)}”, found by removing the ending ${m.removed.map((x) => "-" + esc(x)).join(" ")}. Check that this is the word meant.</p>`;
      else if (m.how === "phrase")
        h += `<p class="dict-note">Entry found inside your selection: “${esc(m.matched)}”</p>`;
      h += m.entries.map((e) => entryHtml(e, src)).join("");
    }
    body.innerHTML = h;
    fit();
    body.querySelectorAll(".dict-sugg [data-id]").forEach((b) => b.addEventListener("click", () => { input.value = b.dataset.head || b.textContent; showEntry(b.dataset.id); }));
    body.scrollTop = 0;
  }
})();
