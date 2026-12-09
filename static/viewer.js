/* NajirKosh: the judgement viewer and browse pages (nkp/pages.py). The page itself is complete without this script;
   it adds the theme button, the remembered Annotations switch, Copy citation, the box a marked act or section
   opens, the account link, and (for readers allowed them) the legal dictionary. Statute text and dictionary
   entries are only ever fetched here, after a click, never written into the page. */
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const here = () => encodeURIComponent(location.pathname + location.search + location.hash);

  // phones: back to the top of a long judgement (the button shows once well down the page; CSS hides it on wider screens)
  const top = $("totop");
  if (top) {
    let raf = 0;
    const show = () => { raf = 0; top.hidden = window.scrollY < 1400; };
    window.addEventListener("scroll", () => { if (!raf) raf = requestAnimationFrame(show); }, { passive: true });
    top.onclick = (e) => { e.preventDefault(); window.scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); };
  }

  // phones: "Open in the map" shows the map itself, centred on this case, not the case's page again
  // (wider screens get the map focused on the case, with the case open beside it)
  if (matchMedia("(max-width: 760px), (max-height: 500px) and (max-width: 1000px)").matches) {
    for (const a of document.querySelectorAll('.vw-actions a[href^="/search#focus=case:"]')) {
      const id = a.getAttribute("href").match(/case:(\d+)/);
      if (id) a.href = `/search#focus=case:${id[1]}&mview=map`;
    }
  }

  // paper or ink
  const tt = $("themetoggle");
  if (tt) tt.onclick = () => {
    const ink = document.documentElement.dataset.theme !== "ink";
    document.documentElement.dataset.theme = ink ? "ink" : "paper";
    localStorage.setItem("nkp-theme", ink ? "ink" : "paper");
  };

  // the Annotations switch remembers its place on this device
  const ann = $("ann");
  if (ann) ann.addEventListener("change", () => {
    localStorage.setItem("najirkosh-ann", ann.checked ? "on" : "off");
    closePop();
  });

  // text size: A− / A+ beside the Annotations switch, remembered on this device
  const SIZES = [0.85, 0.92, 1, 1.1, 1.2, 1.35, 1.5];
  const fsBox = $("fs");
  if (fsBox) {
    fsBox.classList.remove("hidden");
    fsBox.addEventListener("click", (e) => {
      const b = e.target.closest("[data-fs]");
      if (!b) return;
      const cur = +localStorage.getItem("najirkosh-fs") || 1;
      let i = SIZES.indexOf(cur); if (i < 0) i = 2;
      const next = SIZES[Math.max(0, Math.min(SIZES.length - 1, i + +b.dataset.fs))];
      document.documentElement.style.setProperty("--fs", next);
      localStorage.setItem("najirkosh-fs", next);
    });
  }

  // ?hl=word|word (from "Show in full judgement" in the map): mark each place in the text, step through them
  const hl = new URLSearchParams(location.search).get("hl");
  const ft = document.querySelector(".fulltext");
  if (hl && ft) {
    const DIG = "०१२३४५६७८९";
    const part = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/[0-9०-९]/g, (d) => {
      const n = /[0-9]/.test(d) ? +d : DIG.indexOf(d); return `[${n}${DIG[n]}]`; });
    const terms = hl.split("|").map((t) => t.trim()).filter((t) => t.length > 1);
    if (terms.length) {
      const rx = new RegExp(terms.map(part).join("|"), "g");
      const walker = document.createTreeWalker(ft, NodeFilter.SHOW_TEXT);
      const nodes = []; let n;
      while ((n = walker.nextNode())) { rx.lastIndex = 0; if (rx.test(n.data)) nodes.push(n); }
      for (const node of nodes) {
        const frag = document.createDocumentFragment(); let pos = 0, m;
        rx.lastIndex = 0;
        while ((m = rx.exec(node.data))) {
          frag.append(node.data.slice(pos, m.index));
          const mk = document.createElement("mark"); mk.className = "hl"; mk.textContent = m[0]; frag.append(mk);
          pos = m.index + m[0].length;
        }
        frag.append(node.data.slice(pos));
        node.replaceWith(frag);
      }
      const marks = [...ft.querySelectorAll("mark.hl")];
      if (marks.length) {
        const bar = document.createElement("div");
        bar.className = "hlbar"; bar.setAttribute("lang", "en");
        bar.innerHTML = `<span><b>${esc(terms.join(", "))}</b>: <span class="pos"></span></span><button type="button" data-d="-1" aria-label="Previous">↑</button><button type="button" data-d="1" aria-label="Next">↓</button><button type="button" data-x="1" aria-label="Clear">×</button>`;
        ft.before(bar);
        let k = -1;
        const go = (d) => {
          k = (k + d + marks.length) % marks.length;
          marks.forEach((x, i) => x.classList.toggle("cur", i === k));
          marks[k].scrollIntoView({ block: "center", behavior: "smooth" });
          bar.querySelector(".pos").textContent = `${k + 1} of ${marks.length}`;
        };
        bar.addEventListener("click", (e) => {
          const b = e.target.closest("button"); if (!b) return;
          if (b.dataset.x) { marks.forEach((x) => x.replaceWith(x.textContent)); bar.remove(); history.replaceState(null, "", location.pathname); return; }
          go(+b.dataset.d);
        });
        go(1);
      }
    }
  }

  // Copy citation
  const cc = $("copycite");
  if (cc && navigator.clipboard) {
    cc.hidden = false;
    cc.onclick = async () => {
      try { await navigator.clipboard.writeText(cc.dataset.cite); cc.firstElementChild.textContent = "Copied"; }
      catch (e) { cc.firstElementChild.textContent = "Could not copy"; }
      setTimeout(() => { cc.firstElementChild.textContent = "Copy citation"; }, 1600);
    };
  }

  // Download as PDF: the browser's own "Save as PDF" (it sets Devanagari exactly as on screen, and the text stays
  // searchable and copyable); viewer.css's print styles leave only the heading, the facts, the source and the plain
  // text. On the website a signed-out reader is asked to make a free account first.
  const pdf = $("pdfbtn");
  if (pdf && typeof window.print === "function") {
    pdf.hidden = false;
    pdf.onclick = async (e) => {
      e.stopPropagation();
      await ready;
      if (ME.hosted && !ME.user) { pdfPrompt(); return; }
      closePop();
      const title = document.title;
      document.title = pdf.dataset.file || title;          // the suggested file name
      const back = () => { document.title = title; window.removeEventListener("afterprint", back); };
      window.addEventListener("afterprint", back);
      try { await document.fonts.ready; } catch (err) { /* print anyway */ }
      window.print();
      setTimeout(back, 1500);   // phones that fire no afterprint
    };
  }
  function pdfPrompt() {
    closePop();
    pop = document.createElement("div");
    pop.className = "law-pop"; pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Download as PDF");
    pop.innerHTML = `<button class="lp-close" aria-label="Close">×</button><p class="lp-name">Download as PDF</p>
      <p>Save any judgement as a PDF, exactly as published on nkp.gov.np, with its source. Free with a NajirKosh account.</p>
      <div class="lp-row"><a class="btn small primary" href="/signup?next=${here()}">Create a free account</a><a class="btn small" href="/login?next=${here()}">Sign in</a></div>`;
    document.body.appendChild(pop);
    const r = pdf.getBoundingClientRect();
    pop.style.left = Math.max(12, Math.min(r.left + scrollX, scrollX + innerWidth - pop.offsetWidth - 12)) + "px";
    pop.style.top = (r.bottom + scrollY + 8) + "px";
    pop.querySelector(".lp-close").onclick = closePop;
    pop.querySelector(".lp-close").focus({ preventScroll: true });
  }

  // who is reading, and what they may open
  let ME = { statutes: false, dictionary: false, locked: false, user: null };
  const ready = fetch("/api/viewer/me", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((m) => {
    if (!m) return;
    ME = m;
    if (m.hosted) {
      if (m.user) { const a = $("acct"); a.textContent = "Account"; a.title = m.user; a.classList.remove("hidden"); }
      else { const s = $("signin"); s.href = "/login?next=" + here(); s.classList.remove("hidden"); }
    }
    if (m.dictionary || (m.locked && m.v)) loadDictionary(m);
    window.najirKoshViewer = { me: m, esc, here };   // for add-on scripts (m.addons) to build on
    for (const u of m.addons || []) { const s = document.createElement("script"); s.src = u; s.defer = true; document.body.appendChild(s); }
  });
  function loadDictionary(m) {
    if (!document.querySelector(".fulltext")) return;
    if (m.locked) window.NAJIRKOSH_LAWS_LOCKED = true;
    const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "/static/dictionary.css?v=" + (m.v["dictionary.css"] || 0);
    document.head.appendChild(l);
    const s = document.createElement("script"); s.src = "/static/dictionary.js?v=" + (m.v["dictionary.js"] || 0); s.defer = true;
    document.body.appendChild(s);
  }

  // a marked act or section: what it is, where else it is cited, and its official text
  const art = document.querySelector("article.judgement");
  const caseId = art ? art.dataset.case : null;
  let pop = null;
  function closePop() { if (pop) { pop.remove(); pop = null; } }
  async function openPop(el) {
    closePop();
    await ready;
    const kind = el.dataset.law, name = el.dataset.v;
    const shown = el.title || name;
    const mapCites = `/search#case=${caseId}&cites=${kind}:${encodeURIComponent(name)}`;
    // signed in (or the free edition): the law's official text opens in a sheet beside the judgement
    if (ME.statutes && !ME.locked && (kind === "prov" || kind === "act")) { openSheet(kind, name, shown, mapCites, el); return; }
    let official = "";
    if (ME.locked) {
      official = `<p>The ${kind === "act" ? "act's" : "section's"} official text from the Nepal Law Commission, beside the judgement. Free with an account.</p>
        <div class="lp-row"><a class="btn small primary" href="/signup?next=${here()}">Create a free account</a><a class="btn small" href="/login?next=${here()}">Sign in</a></div>`;
    }
    pop = document.createElement("div");
    pop.className = "law-pop"; pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", shown);
    pop.innerHTML = `<button class="lp-close" aria-label="Close">×</button><p class="lp-name">${esc(shown)}</p>
      <div class="lp-row"><a class="btn small" href="${mapCites}">Where this judgement cites it</a>
      <a class="btn small" href="${othersCiting(kind, name)}">Other judgements citing it</a></div>
      ${official}`;
    document.body.appendChild(pop);
    const r = el.getBoundingClientRect();
    const w = pop.offsetWidth;
    pop.style.left = Math.max(12, Math.min(r.left + scrollX, scrollX + innerWidth - w - 12)) + "px";
    pop.style.top = (r.bottom + scrollY + 8) + "px";
    pop.querySelector(".lp-close").onclick = closePop;
    pop.querySelector(".lp-close").focus({ preventScroll: true });
  }
  // the official text of an act or section, in a sheet at the side (static/statutes.js does the fetching and drawing)
  const NUMS = "०१२३४५६७८९";
  const NE = (x) => String(x ?? "").replace(/[0-9]/g, (d) => NUMS[d]);
  let statutes = null;
  function loadStatutes() {
    if (statutes) return statutes;
    const v = ME.v || {};
    const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "/static/statutes.css?v=" + (v["statutes.css"] || 0);
    document.head.appendChild(l);
    statutes = new Promise((ok, fail) => {
      const s = document.createElement("script"); s.src = "/static/statutes.js?v=" + (v["statutes.js"] || 0);
      s.onload = () => {
        let cinf = {};
        try { cinf = JSON.parse(art.dataset.const || "{}"); } catch (e) { /* none */ }
        ok(window.najirKoshStatutes({ NE, esc, caseById: (id) => (String(id) === String(caseId) ? { const_inf: cinf } : null),
          actCounts: () => [], openEntity: () => {} }));
      };
      s.onerror = fail;
      document.body.appendChild(s);
    });
    return statutes;
  }
  // the map with that act or section as a filter (its name typed as words found nothing: "संविधान (अनिश्चित) — धारा 23")
  const othersCiting = (kind, name) => `/search#${kind === "prov" ? "prov" : "act"}=${encodeURIComponent(name)}`;
  let sheet = null, sheetFrom = null;
  function closeSheet() {
    if (!sheet) return;
    sheet.remove(); sheet = null; document.body.classList.remove("sheet-open");
    if (sheetFrom) { sheetFrom.classList.remove("on"); sheetFrom.focus({ preventScroll: true }); sheetFrom = null; }
  }
  async function openSheet(kind, name, shown, mapCites, el) {
    closeSheet();
    sheetFrom = el; el.classList.add("on");
    sheet = document.createElement("aside");
    sheet.className = "law-sheet"; sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-label", shown);
    const box = kind === "act"
      ? `<div class="statute st-act" data-act="${esc(name)}">
          <details class="st-pre" open><summary>प्रस्तावना <span class="st-label">preamble · official text</span></summary><div class="st-body" data-part="pre"></div></details>
          <details class="st-pre"><summary>प्रारम्भिक <span class="st-label">preliminary chapter · official text</span></summary><div class="st-body" data-part="prelim"></div></details></div>`
      : `<section class="statute" data-prov="${esc(name)}" data-cid="${esc(caseId)}"${el.dataset.guess ? ` data-guess="${esc(el.dataset.guess)}"` : ""}></section>`;
    sheet.innerHTML = `<div class="ls-top"><p class="lp-name">${esc(shown)}</p><button class="lp-close" aria-label="Close">×</button></div>
      <div class="lp-row"><a class="btn small" href="${mapCites}">Where this judgement cites it</a>
      <a class="btn small" href="${othersCiting(kind, name)}">Other judgements citing it</a></div>
      ${box}`;
    document.body.appendChild(sheet);
    document.body.classList.add("sheet-open");
    sheet.querySelector(".lp-close").onclick = closeSheet;
    sheet.querySelector(".lp-close").focus({ preventScroll: true });
    const b = sheet.querySelector(".statute");
    try { (await loadStatutes()).loadBox(b); }
    catch (e) { b.innerHTML = `<div class="st-na"><b>Official text: information unavailable</b><div class="st-why">It couldn't be loaded just now.</div></div>`; }
  }

  document.addEventListener("click", (e) => {
    const el = e.target.closest && e.target.closest(".ft-law[data-law]");
    if (el) { if (ann && !ann.checked) return; e.preventDefault(); openPop(el); return; }
    if (pop && !pop.contains(e.target)) closePop();
    if (sheet && !sheet.contains(e.target) && !e.target.closest(".ft-law")) closeSheet();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closePop(); closeSheet(); }
    if ((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches(".ft-law[data-law]")) { e.preventDefault(); openPop(e.target); }
  });
})();
