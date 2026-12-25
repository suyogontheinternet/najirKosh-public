/* NajirKosh: Find on the court's scanned pages (nkp/pages.py render_scan). The words come from the text read by OCR and are
   marked where they are printed (/api/court-find, nkp/scweb/marks.py find). Opened by the Find button, by "/", or by a link
   from the map with the words searched there (?hl=word|word). Nothing here is printed. */
(() => {
  const art = document.querySelector("article.judgement.scan"), pdf = document.getElementById("scanpages"), btn = document.getElementById("pgfind");
  if (!art || !pdf || !btn || !pdf.querySelector(".pg")) return;
  const id = art.dataset.case, st = document.querySelector(".st-bar");
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  const NE = (x) => String(x).replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let bar = null, hits = [], cur = -1, seq = 0;
  const el = (s) => bar.querySelector(s);

  function open() {
    if (!bar) {
      bar = document.createElement("div");
      bar.className = "rd-find"; bar.setAttribute("role", "search"); bar.lang = "en";
      bar.innerHTML = `<input type="search" placeholder="Find: जग्गा, jagga or land" aria-label="Find on the scanned pages" autocomplete="off" spellcheck="false">
        <span class="rf-pos" aria-live="polite"></span>
        <button type="button" data-d="-1" aria-label="Previous match" title="Previous (Shift+Enter)">↑</button>
        <button type="button" data-d="1" aria-label="Next match" title="Next (Enter)">↓</button>
        <button type="button" data-x="1" aria-label="Close find" title="Close (Esc)">×</button>
        <div class="pf-pages"></div><div class="rf-note"></div>`;
      st.after(bar);
      const under = () => bar.style.setProperty("--pf-top", (parseFloat(getComputedStyle(st).top) || 0) + (innerWidth > 700 ? st.offsetHeight : 0) + "px");
      under(); new ResizeObserver(under).observe(st);     // the toolbar grows when the reading-progress line joins it
      addEventListener("resize", under);
      let t = 0;
      const inp = el("input");
      inp.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => run("q=" + encodeURIComponent(inp.value.trim()), inp.value.trim()), 320); });
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); if (hits.length) go(cur + (e.shiftKey ? -1 : 1)); }
        if (e.key === "Escape") { e.preventDefault(); close(); }
      });
      bar.addEventListener("click", (e) => {
        const b = e.target.closest("button"); if (!b) return;
        if (b.dataset.x) close(); else if (b.dataset.p) go(hits.findIndex((h) => h.p === +b.dataset.p)); else go(cur + +b.dataset.d);
      });
    }
    bar.hidden = false; btn.classList.add("on");
  }
  function clear() { document.querySelectorAll(".pf").forEach((x) => x.remove()); hits = []; cur = -1; }
  function close() {
    seq++; clear();
    if (bar) { bar.hidden = true; el("input").value = ""; for (const s of [".rf-pos", ".rf-note", ".pf-pages"]) el(s).textContent = ""; }
    btn.classList.remove("on");
    if (new URLSearchParams(location.search).has("hl")) history.replaceState(history.state, "", location.pathname + location.hash);
  }
  function go(k) {
    if (!hits.length) return;
    if (pdf.hidden) document.getElementById("scanswap").click();       // the marks are on the pages, not in the text
    if (hits[cur]) hits[cur].els.forEach((e) => e.classList.remove("cur"));
    cur = (k + hits.length) % hits.length;
    const h = hits[cur];
    h.els.forEach((e) => e.classList.add("cur"));
    (h.els[0] || document.getElementById("p-" + h.p)).scrollIntoView({ block: h.els[0] ? "center" : "start", behavior: still ? "auto" : "smooth" });
    el(".rf-pos").textContent = `${cur + 1} of ${hits.length} · page ${h.p}`;
    el(".pf-pages").querySelectorAll("button").forEach((b) => {
      const on = +b.dataset.p === h.p, row = b.parentNode;
      b.classList.toggle("on", on);
      if (on && row.scrollWidth > row.clientWidth) row.scrollLeft = b.offsetLeft - row.offsetLeft - row.clientWidth / 2;
    });
  }
  async function run(args, typed, page) {
    const mine = ++seq;
    clear();
    for (const s of [".rf-pos", ".rf-note", ".pf-pages"]) el(s).textContent = "";
    if (typed.length < 2) return;
    const r = await fetch(`/api/court-find/${id}?${args}`).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    if (mine !== seq) return;
    if (!r) { el(".rf-pos").textContent = "Couldn't search. Is the connection working?"; return; }
    for (const pg of r.pages) {
      const box = document.querySelector(`#p-${pg.p} .pg`);
      if (!box) continue;
      for (const rs of pg.hits) hits.push({ p: pg.p, els: rs.map(([l, t, w, h]) => {
        const e = document.createElement("span");
        e.className = "pf"; e.style.cssText = `left:${l}%;top:${t}%;width:${w}%;height:${h}%`;
        box.append(e);
        return e;
      }) });
    }
    const read = (r.notes || []).map((n) => `“${esc(n.from)}” as <b lang="ne">${esc(n.to)}</b>`), ne = (r.forms || []).filter((w) => /[ऀ-ॿ]/.test(w));
    el(".rf-note").innerHTML = (read.length ? `Looked for ${read.join(", ")}. ` : /[a-z]/i.test(typed) && ne.length ? `Looked for <b lang="ne">${esc(ne.slice(0, 4).join(", "))}</b>. ` : "")
      + (hits.length ? (r.together ? "" : "The words don't stand together here, so each is marked. ") + "A program read these pages, so a place may be missed." : "A program read these pages, so the word may still be there.");
    if (!hits.length) { el(".rf-pos").textContent = "No matches"; return; }
    if (r.pages.length > 1) el(".pf-pages").innerHTML = "Pages " + r.pages.map((x) => `<button type="button" data-p="${x.p}" title="${x.hits.length} on page ${x.p}">${NE(x.p)}</button>`).join("");
    const y = innerHeight * 0.25;
    let k = page ? hits.findIndex((h) => h.p === page) : hits.findIndex((h) => (h.els[0] || document.getElementById("p-" + h.p)).getBoundingClientRect().top > y);
    if (pdf.hidden || k < 0) k = 0;
    go(k);
  }

  btn.hidden = false;
  btn.onclick = () => { if (bar && !bar.hidden) close(); else { open(); el("input").focus(); } };
  document.addEventListener("keydown", (e) => {
    const typing = e.target.closest && e.target.closest("input, textarea, [contenteditable]");
    if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey) { e.preventDefault(); open(); el("input").focus(); }
  });
  const hl = new URLSearchParams(location.search).get("hl");
  if (hl) {
    open();
    const ws = hl.split("|").filter((w) => w.trim().length > 1);
    el("input").value = ws[0] || "";
    run("t=" + encodeURIComponent(ws.join("|")), ws[0] || "", +(location.hash.match(/^#p-(\d+)$/) || [])[1] || 0);
  }
})();
