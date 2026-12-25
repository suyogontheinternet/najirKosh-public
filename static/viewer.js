/* NajirKosh: the judgement viewer and browse pages (nkp/pages.py). The page itself is complete without this script;
   it adds the theme button, the remembered Annotations switch, Copy citation, the box a marked act or section
   opens, the account link, and (for readers allowed them) the legal dictionary. Statute text and dictionary
   entries are only ever fetched here, after a click, never written into the page. */
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const here = () => encodeURIComponent(location.pathname + location.search + location.hash);

  // opened from a search's results (app.js withResults): the way back to them, and to the result before and after. Which
  // list it was goes with this browser entry, so the address stays clean and a refresh or Back keeps it
  const from = location.hash.match(/^#r=(\w+)$/), art0 = document.querySelector("article.judgement");
  if (from) history.replaceState({ ...history.state, r: from[1] }, "", location.pathname + location.search);
  if (art0 && history.state && history.state.r) {
    let list = null;
    try { list = JSON.parse(localStorage.getItem("nkp-lists") || "[]").find((x) => x.k === history.state.r); } catch (e) { /* none */ }
    const at = list ? list.ids.indexOf(+art0.dataset.case) : -1;
    if (at >= 0) {
      const ne = (n) => String(n).replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
      const go = (step, rel, words) => {
        let i = at + step;
        while (list.ids[i] === 0) i += step;         // cited there, but not in NajirKosh
        return list.ids[i] ? `<a rel="${rel}" href="/c/${list.ids[i]}#r=${list.k}">${words}</a>` : `<span class="off">${words}</span>`;
      };
      const nav = document.createElement("nav");
      nav.id = "vw-trail"; nav.className = "vw-trail"; nav.lang = "en"; nav.setAttribute("aria-label", "Your search results");
      nav.innerHTML = `<a class="back" href="/search${list.h ? "#" + esc(list.h) : ""}">← ${list.q ? `<span class="w">Results for </span>“${esc(list.q)}”` : esc(list.title)}</a>
        <span class="steps"><span class="n">Result ${ne(at + 1)}</span>${go(-1, "prev", "‹ Previous")}${go(1, "next", "Next ›")}</span>`;
      document.querySelector("main.vw").prepend(nav);
      // a jump inside the page makes an entry of its own: it belongs to the same list
      window.addEventListener("hashchange", () => { if (!(history.state && history.state.r)) history.replaceState({ ...history.state, r: list.k }, ""); });
    }
  }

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

  // phones: the facts after the first four fold behind "More details", so the judgement's text starts sooner
  const facts = document.querySelector(".vw-facts");
  if (facts && facts.children.length > 4) {
    facts.classList.add("folded");
    const more = document.createElement("button");
    more.type = "button"; more.className = "vw-more"; more.setAttribute("lang", "en");
    more.textContent = "More details (" + (facts.children.length - 4) + ")";
    more.onclick = () => { const f = facts.classList.toggle("folded"); more.textContent = f ? "More details (" + (facts.children.length - 5) + ")" : "Fewer details"; };
    facts.append(more);
  }

  // paper or ink
  const tt = $("themetoggle");
  const flipTheme = () => {
    const ink = document.documentElement.dataset.theme !== "ink";
    document.documentElement.dataset.theme = ink ? "ink" : "paper";
    localStorage.setItem("nkp-theme", ink ? "ink" : "paper");
  };
  if (tt) tt.onclick = flipTheme;

  // the Annotations switch remembers its place on this device
  const ann = $("ann");
  if (ann) ann.addEventListener("change", () => {
    localStorage.setItem("najirkosh-ann", ann.checked ? "on" : "off");
    closePop();
  });

  // text size: A− / A+ beside the Annotations switch, remembered on this device
  const SIZES = [0.85, 0.92, 1, 1.1, 1.2, 1.35, 1.5];
  const fsBox = $("fs");
  const bumpFs = (e) => {
    const b = e.target.closest("[data-fs]");
    if (!b) return;
    const cur = +localStorage.getItem("najirkosh-fs") || 1;
    let i = SIZES.indexOf(cur); if (i < 0) i = 2;
    const next = SIZES[Math.max(0, Math.min(SIZES.length - 1, i + +b.dataset.fs))];
    document.documentElement.style.setProperty("--fs", next);
    localStorage.setItem("najirkosh-fs", next);
  };
  if (fsBox) {
    fsBox.classList.remove("hidden");
    fsBox.addEventListener("click", bumpFs);
  }

  // a judgement from the court's website: one button swaps the scanned text and the PDF's pages, staying on the same page
  const swap = $("scanswap");
  if (swap) {
    const txt = $("scantext"), pdf = $("scanpages");
    const set = (toPdf, keep) => {
      const from = [...(toPdf ? txt : pdf).querySelectorAll("[id^='t-'], [id^='p-']")];
      const at = from.filter((e) => e.getBoundingClientRect().top <= 160).pop();
      txt.hidden = toPdf; pdf.hidden = !toPdf;
      const sw = $("pgsw"); if (sw) sw.style.visibility = toPdf ? "" : "hidden";
      if (fsBox) fsBox.style.visibility = toPdf ? "hidden" : "";
      swap.textContent = toPdf ? "Show the text" : "Show the PDF";
      const to = keep && at && $((toPdf ? "p-" : "t-") + at.id.slice(2));
      if (to) to.scrollIntoView();
    };
    swap.hidden = false;
    swap.onclick = () => set(pdf.hidden, true);
    const byHash = () => {          // #pdf or #p-7 opens on the PDF, #t-7 on the text
      const m = location.hash.match(/^#(?:p(?:df|-\d+)|(t)-\d+)$/);
      if (!m) return;
      set(!m[1]);
      ($(location.hash.slice(1)) || swap).scrollIntoView();
    };
    set(true);              // the PDF first; words to find (?hl=) are marked on its pages (static/scanfind.js)
    byHash();
    markPages(pdf);
    window.addEventListener("hashchange", byHash);
  }

  // what NajirKosh found in the scanned text, marked on the court's own pages (nkp/scweb/marks.py): laws and sections open
  // like those in a text judgement, citations lead to the judgement, the questions for decision are tinted
  async function markPages(pdf) {
    const art = document.querySelector("article.judgement");
    const j = await fetch("/api/court-marks/" + art.dataset.case).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!j) return;
    ready.then(() => scanContents(pdf, j.contents || []));
    for (const p of j.poor || []) {
      const c = document.querySelector(`#p-${p} figcaption`);
      if (c) c.insertAdjacentHTML("beforeend", ` <span class="pg-poor" lang="en">This page couldn't be read clearly from the scan: words, marks and look-ups on it may be wrong or missing.</span>`);
    }
    if (!Object.keys(j.pages || {}).length) return;
    const ne = (x) => String(x).replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
    for (const [p, list] of Object.entries(j.pages)) {
      const box = document.querySelector(`#p-${p} .pg`);
      if (!box) continue;
      for (const m of list) m.r.forEach(([l, t, w, h], i) => {
        const law = m.t === "act" || m.t === "sec";
        const e = document.createElement(m.t === "cite" && m.href ? "a" : "span");
        e.className = "pm pm-" + m.t + (law ? " ft-law " + m.t : "") + (m.g ? " guess" : "");
        e.style.cssText = `left:${l}%;top:${t}%;width:${w}%;height:${h}%`;
        if (law) {
          e.dataset.law = m.t === "act" ? "act" : "prov"; e.dataset.v = m.v; if (m.g) e.dataset.guess = m.g;
          e.title = ne(m.v) + (m.g ? " (uncertain: NajirKosh's reading, please confirm)" : "");
          e.setAttribute("role", "button"); e.setAttribute("aria-label", e.title);
          if (!i) e.tabIndex = 0; else e.setAttribute("aria-hidden", "true");
        } else if (m.t === "cite") {
          e.title = (m.dn ? "नि.नं. " + ne(m.dn) : "Judgement from the Supreme Court's website") + (m.href ? "" : ": not in NajirKosh yet")
            + (m.g ? ": uncertain. Only the parties' names match this judgement, please confirm" : m.by ? ": found by the parties' names" : "");
          if (m.href) { e.href = m.href; e.setAttribute("aria-label", e.title); if (i) e.tabIndex = -1; }
          if (m.href && m.id) { e.dataset.card = m.id; if (!m.g && matchMedia("(hover: hover)").matches) e.removeAttribute("title"); }   // its card shows instead
        } else if (m.t === "unclear") e.title = ne(m.v) + ": which law this belongs to is not clear, so it is not linked";
       
        box.append(e);
      });
      const at = list.filter((m) => m.t === "q").flatMap((m) => m.r);      // one label in the margin for a page's questions
      if (at.length) {
        const g = document.createElement("span");
        g.className = "pm pm-tag"; g.lang = "en"; g.textContent = "Questions for decision";
        g.style.cssText = `right:${101.2 - Math.min(...at.map((r) => r[0]))}%;top:${Math.min(...at.map((r) => r[1]))}%`;
        box.append(g);
      }
    }
    const on = $("pgmarks"), sw = $("pgsw");
    sw.hidden = false;
    const show = () => { pdf.classList.toggle("plain", !on.checked); localStorage.setItem("najirkosh-pgmarks", on.checked ? "on" : "off"); };
    on.checked = localStorage.getItem("najirkosh-pgmarks") !== "off";
    on.onchange = show; show();
    const key = document.createElement("p");
    key.className = "pg-key"; key.lang = "en";
    key.innerHTML = `<span class="k k-act">Act</span><span class="k k-sec">Section</span>${JSON.stringify(j.pages).includes('"cite"') ? '<span class="k k-cite">Cited judgement</span>' : ""}${(j.questions || []).length ? '<span class="k k-q">Question for decision</span>' : ""}`
      + `<span class="pg-why">Click a law to read it. Found by AI in the scanned text, so some may be missed or wrong.</span>`;
    pdf.prepend(key);
    // the side column (its questions list was dropped 2026-12-21: the Contents has them)
    const side = document.querySelector(".vw-side");
    // a ↓ beside a precedent, to the first place it is cited on the pages, as in a text judgement
    if (side) {
      const first = {};
      for (const [p, list] of Object.entries(j.pages)) for (const m of list) if (m.t === "cite" && m.id && m.href && !(m.id in first)) first[m.id] = +p;
      for (const a of side.querySelectorAll(".vw-list li > a[data-card]")) {
        const p = first[a.dataset.card];
        if (p && !a.parentElement.querySelector(".jump")) {
          const meta = a.parentElement.querySelector(":scope > .meta");
          (meta || a).insertAdjacentHTML("afterend", ` <a class="jump" href="#p-${p}" data-cpg="${p}" data-cid="${a.dataset.card}" title="Where it is cited in this judgement (page ${ne(p)})">↓</a>`);
        }
      }
    }
    side && side.addEventListener("click", (e) => {
      const a = e.target.closest("a[data-cpg]"); if (!a) return;
      e.preventDefault();
      if (pdf.hidden) swap.click();
      const pg = $("p-" + a.dataset.cpg), m = pg.querySelector(`a.pm-cite[data-card="${a.dataset.cid}"]`);
      (m || pg).scrollIntoView({ block: m ? "center" : "start" });
    });
  }

  // the Contents of a scanned judgement: its parts, found in the scanned text (nkp/scweb/marks.py _contents). At the side on
  // wide screens, behind the Contents button on narrow ones, where the side column lies below all the pages. For the same
  // readers as a text judgement's outline (me.reader.progress).
  function scanContents(pdf, list) {
    const side = document.querySelector(".vw-side"), btn = $("pgtoc"), txt = $("scantext");
    if (!side || !btn) return;
    const ne = (x) => String(x).replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
    if (list.length > 1 && (ME.reader || {}).progress) {
      const nav = document.createElement("nav");
      nav.className = "vw-toc"; nav.setAttribute("aria-labelledby", "h-toc");
      nav.innerHTML = `<h2 id="h-toc"><span lang="ne">विषयसूची</span> <span class="en" lang="en">Contents</span></h2>
        <ol>${list.map((x, k) => `<li class="k-${x.kind}" data-i="${k}"><a href="#p-${x.page}">${x.label ? `<span class="own" lang="ne">${esc(ne(x.label))}</span>` : `<span lang="ne">${x.ne}</span> <span class="en" lang="en">${x.en}</span>`}</a></li>`).join("")}</ol>
        <p class="vw-tocnote meta" lang="en">Parts with an English name are NajirKosh's labels; the rest are the judgement's own headings, found by a program in the scanned pages, so one may be missing or misplaced.</p>`;
      side.prepend(nav);
      const items = [...nav.querySelectorAll("li")];
      const yOf = (x) => {
        const e = pdf.hidden ? $("t-" + x.page) : document.querySelector(`#p-${x.page} .pg`);
        if (!e) return 0;
        const r = e.getBoundingClientRect();
        return r.top + scrollY + (pdf.hidden ? 0 : r.height * (x.top || 0) / 100);
      };
      nav.addEventListener("click", (e) => {
        const li = e.target.closest("li"); if (!li) return;
        e.preventDefault();
        const x = list[+li.dataset.i];
        setTimeout(() => scrollTo({ top: Math.max(0, yOf(x) - 110) }), 0);       // after the sheet has closed
      });
      let raf = 0;
      const cur = () => {
        raf = 0;
        let k = 0;
        list.forEach((x, i) => { if (x.kind !== "issue" && yOf(x) <= scrollY + innerHeight * 0.33) k = i; });
        items.forEach((li, i) => li.classList.toggle("cur", i === k));
      };
      addEventListener("scroll", () => { if (!raf) raf = requestAnimationFrame(cur); }, { passive: true });
      cur();
    }
    const home = side.parentElement;
    let sheet = null;
    const close = () => { if (sheet) { home.append(side); sheet.remove(); sheet = null; document.body.classList.remove("vp-sheet-open"); } };
    btn.hidden = !side.children.length;
    btn.onclick = () => {
      sheet = document.createElement("div");
      sheet.className = "vp-sheet"; sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-label", "Contents");
      sheet.innerHTML = `<div class="vp-sheethead"><b>Contents</b><button type="button" aria-label="Close">×</button></div>`;
      sheet.append(side); document.body.append(sheet); document.body.classList.add("vp-sheet-open");
      sheet.querySelector("button").onclick = close;
      sheet.addEventListener("click", (e) => { if (e.target.closest("a")) setTimeout(close, 0); });
    };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  }

  // while reading: text size and paper/ink stay within reach in a small, quiet group at the lower left, shown once the
  // ones at the top have scrolled away and only while the judgement is on screen (not printed)
  const ftext = document.querySelector(".fulltext");
  if (fsBox && ftext && "IntersectionObserver" in window) {
    const dock = document.createElement("div");
    dock.className = "vw-dock"; dock.setAttribute("role", "group"); dock.setAttribute("aria-label", "Reading settings");
    dock.innerHTML = `<button type="button" data-fs="-1" title="Smaller text" aria-label="Smaller text">A−</button><button type="button" data-fs="1" title="Larger text" aria-label="Larger text">A+</button><button type="button" class="dk-theme" title="Paper or ink" aria-label="Switch between light and dark">◐</button>`;
    dock.addEventListener("click", (e) => { if (e.target.closest(".dk-theme")) flipTheme(); else bumpFs(e); });
    document.body.append(dock);
    let toolsAway = false, textHere = false;
    const show = () => dock.classList.toggle("on", toolsAway && textHere);
    new IntersectionObserver(([en]) => { toolsAway = !en.isIntersecting && en.boundingClientRect.top < 0; show(); }).observe(fsBox);
    new IntersectionObserver(([en]) => { textHere = en.isIntersecting; show(); }, { rootMargin: "-30% 0px -30% 0px" }).observe(ftext);
  }

  // ?hl=word|word (from "Show in full judgement" in the map): mark each place in the text, step through them
  const hl = new URLSearchParams(location.search).get("hl");
  const ft = document.querySelector(".fulltext, .scantext");
  if (hl && ft && !swap) {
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
          if (b.dataset.x) { marks.forEach((x) => x.replaceWith(x.textContent)); bar.remove(); history.replaceState(history.state, "", location.pathname); return; }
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
  // the section markers in the PDF, when the reader ticks it (Suyog 2026-12-21): the outline as a Contents list before
  // the text, each line linked to its part, and NajirKosh's own part names (Headnotes, Court's reasoning, Signatures …)
  // as small labels where those parts begin; the judgement's own headings are in its text already. Last choice kept.
  const tocNav = document.querySelector(".fulltext") && document.querySelector(".vw-toc");
  if (tocNav) {
    let asked = false;
    const KEY = "najirkosh-pdf-parts";
    const kept = () => { try { return localStorage.getItem(KEY) === "1"; } catch (e) { return false; } };
    const box = () => `<label class="pdf-opt"><input type="checkbox"${kept() ? " checked" : ""}><span>Add the section markers: the list of the judgement's parts at the start, and NajirKosh's part names (such as Court's reasoning) where those parts begin.</span></label>`;
    const clear = () => {
      document.documentElement.classList.remove("pdf-parts");
      document.querySelectorAll(".pdf-toc, .ft-seclab").forEach((x) => x.remove());
      removeEventListener("afterprint", clear);
    };
    const set = (on) => {
      clear(); asked = true;
      setTimeout(() => { asked = false; }, 0);
      try { localStorage.setItem(KEY, on ? "1" : "0"); } catch (e) { /* private mode */ }
      if (!on) return;
      const lis = [...tocNav.querySelectorAll("li")].map((li) => {
        const a = li.querySelector("a"), k = [...li.classList].filter((c) => c.startsWith("k-")).join(" ");
        if (li.dataset.k && !a.querySelector(".own") && !li.classList.contains("k-open")) {
          const at = $("s-" + li.dataset.k);
          if (at) at.insertAdjacentHTML("beforebegin", `<span class="ft-seclab">${a.innerHTML}</span>`);
        }
        return `<li class="${k}"><a href="${a.getAttribute("href")}">${a.innerHTML}</a></li>`;
      });
      const nav = document.createElement("nav");
      nav.className = "pdf-toc";
      nav.innerHTML = `<h2><span lang="ne">विषयसूची</span> <span class="en" lang="en">Contents</span></h2><ol>${lis.join("")}</ol>
        <p lang="en">Parts with an English name are NajirKosh's labels; the rest are the judgement's own headings.</p>`;
      (document.querySelector(".vw-texthead") || document.querySelector(".fulltext")).before(nav);
      document.documentElement.classList.add("pdf-parts");
      addEventListener("afterprint", clear);
    };
    window.najirKoshPartsPdf = {
      box, set,
      ask(btn) {
        if (asked) return false;
        closePop();
        const g = window.najirKoshGarbledPdf;
        pop = document.createElement("div");
        pop.className = "law-pop pdf-ask"; pop.lang = "en";
        pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Download as PDF");
        pop.innerHTML = `<button class="lp-close" aria-label="Close">×</button><p class="lp-name">Download as PDF</p>${box()}${g ? g.box : ""}
          <div class="lp-row"><button type="button" class="btn small primary">Continue</button></div>`;
        document.body.appendChild(pop);
        const r = btn.getBoundingClientRect();
        pop.style.left = Math.max(12, Math.min(r.left + scrollX, scrollX + innerWidth - pop.offsetWidth - 12)) + "px";
        pop.style.top = (r.bottom + scrollY + 8) + "px";
        pop.querySelector(".lp-close").onclick = closePop;
        const go = pop.querySelector(".btn"), me = pop;
        go.onclick = () => {
          const mine = me.querySelector(".pdf-opt input").checked, garb = me.querySelector(".gp-opt input");
          closePop(); set(mine);
          if (g && garb) g.set(garb.checked);
          btn.click();
        };
        go.focus({ preventScroll: true });
        return true;
      },
    };
  }

  const pdf = $("pdfbtn");
  if (pdf && typeof window.print === "function") {
    pdf.hidden = false;
    pdf.onclick = async (e) => {
      e.stopPropagation();
      await ready;
      if (ME.hosted && !ME.user) { pdfPrompt(); return; }
      if (window.najirKoshBeforePdf && window.najirKoshBeforePdf(pdf)) return;     // reader.js asks about highlights first
      if (window.najirKoshPartsPdf && window.najirKoshPartsPdf.ask(pdf)) return;   // the section markers (and the garbled English)
      if (window.najirKoshGarbledPdf && window.najirKoshGarbledPdf.ask(pdf)) return;     // garbled.js: the English readings too?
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
    if (!m) { document.dispatchEvent(new CustomEvent("najirkosh:me", { detail: null })); return; }
    ME = m;
    if (m.hosted) {
      if (m.user) { const a = $("acct"); a.textContent = "Account"; a.title = m.user; a.classList.remove("hidden"); }
      else { const s = $("signin"); s.href = "/login?next=" + here(); s.classList.remove("hidden"); }
    }
    if (m.dictionary || (m.locked && m.v)) loadDictionary(m);
    window.najirKoshViewer = { me: m, esc, here, loadStatutes: () => loadStatutes(), closePop };   // for add-on scripts (m.addons, reader.js)
    document.dispatchEvent(new CustomEvent("najirkosh:me", { detail: m }));
    for (const u of m.addons || []) { const s = document.createElement("script"); s.src = u; s.defer = true; document.body.appendChild(s); }
  });
  function loadDictionary(m) {
    if (!document.querySelector(".fulltext, .judgement.scan, .bw")) return;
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
    const mapCites = caseId && !el.dataset.new ? `/search#case=${caseId}&cites=${kind}:${encodeURIComponent(name)}` : null;      // none for a bulletin summary: it isn't a judgement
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
      <div class="lp-row">${mapCites ? `<a class="btn small" href="${mapCites}">Where this judgement cites it</a>` : ""}
      <a class="btn small" href="${othersCiting(kind, name)}">${mapCites ? "Other judgements" : "Judgements"} citing it</a></div>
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
        try { cinf = JSON.parse((art && art.dataset.const) || "{}"); } catch (e) { /* none */ }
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
      : `<section class="statute" data-prov="${esc(name)}" data-cid="${esc(caseId || "")}"${el.dataset.guess ? ` data-guess="${esc(el.dataset.guess)}"` : ""}></section>`;
    sheet.innerHTML = `<div class="ls-top"><p class="lp-name">${esc(shown)}</p><button class="lp-close" aria-label="Close">×</button></div>
      <div class="lp-row">${mapCites ? `<a class="btn small" href="${mapCites}">Where this judgement cites it</a>` : ""}
      <a class="btn small" href="${othersCiting(kind, name)}">${mapCites ? "Other judgements" : "Judgements"} citing it</a></div>
      ${box}`;
    document.body.appendChild(sheet);
    document.body.classList.add("sheet-open");
    sheet.querySelector(".lp-close").onclick = closeSheet;
    sheet.querySelector(".lp-close").focus({ preventScroll: true });
    const b = sheet.querySelector(".statute");
    try { (await loadStatutes()).loadBox(b); }
    catch (e) { b.innerHTML = `<div class="st-na"><b>Official text: information unavailable</b><div class="st-why">It couldn't be loaded just now.</div></div>`; }
  }

  // the bulletin's lists: resting the mouse on a summary or an issue (or reaching it with Tab) shows what is inside
  // (nkp/bulletins/shown.py peek). Phones have no hover: a tap opens the page.
  if (matchMedia("(hover: hover)").matches && document.querySelector(".bu-list, .bu-issues")) {
    const LINK = ".bu-list a[href^='/bulletin/'], .bu-issues a[href^='/bulletin/']", kept = new Map();
    let card = null, cur = null, showT = 0, hideT = 0;
    const on = (t) => { const p = t.closest(".bu-list .bu-parties"); return p ? p.closest("li").querySelector("a") : t.closest(LINK); };      // the parties' names under a heading count as it
    const drop = () => { clearTimeout(showT); clearTimeout(hideT); if (card) card.remove(); card = cur = null; };
    const later = () => { clearTimeout(showT); clearTimeout(hideT); hideT = setTimeout(drop, 200); };
    const open = async (a) => {
      const u = a.getAttribute("href").replace("/bulletin/", "/api/bulletin-peek/");
      try { if (!kept.has(u)) { const r = await fetch(u); if (!r.ok) return; kept.set(u, (await r.json()).html); } } catch (e) { return; }
      if (cur !== a) return;
      if (card) card.remove();
      card = document.createElement("div");
      card.className = "bu-peek"; card.setAttribute("role", "tooltip");
      card.innerHTML = `<div class="bp-in">${kept.get(u)}</div><p class="bp-hint" lang="en">Click to open ${/\/\d+\/\d+$/.test(u) ? "the summary with its printed page" : "the issue"}</p>`;
      document.body.append(card);
      const r = a.getBoundingClientRect(), under = innerHeight - r.bottom, up = under < card.offsetHeight + 12 && r.top > under;
      card.style.maxHeight = Math.min(400, (up ? r.top : under) - 16) + "px";
      card.style.left = Math.max(8, Math.min(r.left, document.documentElement.clientWidth - card.offsetWidth - 8)) + scrollX + "px";
      card.style.top = (up ? r.top - card.offsetHeight - 6 : r.bottom + 6) + scrollY + "px";
      card.addEventListener("mouseenter", () => clearTimeout(hideT));
      card.addEventListener("mouseleave", later);
    };
    const want = (a, ms) => {
      clearTimeout(hideT);
      if (a === cur) return;
      clearTimeout(showT); cur = a; showT = setTimeout(() => open(a), ms);
    };
    document.addEventListener("mouseover", (e) => { const a = on(e.target); if (a) want(a, 300); });
    document.addEventListener("mouseout", (e) => { const a = on(e.target); if (a && !(e.relatedTarget && on(e.relatedTarget) === a)) { if (card) later(); else drop(); } });
    document.addEventListener("focusin", (e) => { const a = e.target.closest(LINK); if (a && a.matches(":focus-visible")) want(a, 300); else if (!(card && card.contains(e.target))) drop(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") drop(); });
    addEventListener("scroll", () => { if (card && !card.matches(":hover")) drop(); }, { passive: true });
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
  // the label beside a later judgement: a click shows the sentence it was read from (nkp/goodlaw.py)
  document.addEventListener("click", async (e) => {
    const b = e.target.closest && e.target.closest("[data-used]");
    if (!b) return;
    const li = b.closest("li"), was = li.querySelector(".usedtext");
    if (was) { was.remove(); b.setAttribute("aria-expanded", "false"); return; }
    const box = document.createElement("div"); box.className = "usedtext"; box.textContent = "Loading…"; li.append(box);
    b.setAttribute("aria-expanded", "true");
    try {
      const r = await fetch("/api/used/" + b.dataset.used).then((x) => { if (!x.ok) throw 0; return x.json(); });
      box.innerHTML = `<blockquote lang="ne">${r.html}</blockquote>${r.not_verbatim ? `<p class="meta" lang="en">From NajirKosh's cleaned copy, not the exact nkp.gov.np wording.</p>` : ""}<a href="${esc(r.path)}" lang="en">read it there ↗</a>`;
    } catch (x) { box.textContent = "The sentence couldn't be loaded."; }
  });

  // ---- reading progress: how far through, which part, time left; the place kept so the reader can carry on later.
  // The parts are nkp/pages.py sections(): the judgement's own headings, or NajirKosh's plain labels where it has none.
  // On the website (hosted/tiers.py): resume = any account (kept on the server, so on any device; signed out, a prompt
  // to create a free account instead) and the strip with the outline = any account too. The local app has both.
  // Not printed: viewer.css hides the strip and the outline in the PDF.
  ready.then(() => {
    const R = ME.reader || {};
    // a scanned judgement from the court's website (nkp/pages.py render_scan): the same strip and place, counted in
    // pages, so the page images and the text read from them (the #scanswap button) keep one place between them
    const SCAN = document.querySelector("article.judgement.scan");
    const scanArea = () => {
      if (!SCAN) return null;
      const pg = document.getElementById("scanpages"), tx = document.getElementById("scantext");
      if (pg && !pg.hidden && pg.querySelector("figure")) return pg;
      if (tx && !tx.hidden && tx.querySelector(".st-page")) return tx;
      return null;
    };
    const ft = document.querySelector(".fulltext") || scanArea();
    const toc = SCAN ? null : document.querySelector(".vw-toc");
    if (!ft || !caseId) return;
    let area = ft;              // what is being read now: on a scan, the pages or their text, whichever is showing
    const pagesOf = (a) => [...a.querySelectorAll(":scope > figure[id^='p-'], .st-page")];
    const NPAGES = SCAN ? pagesOf(ft).length : 0;
    const marks = SCAN ? [] : [...ft.querySelectorAll(".ft-sec")];
    const items = toc ? [...toc.querySelectorAll("li[data-k]")] : [];
    const chars = items.map((li) => +li.dataset.chars || 0);
    const scanText = SCAN && document.querySelector("#scantext .scantext");
    const total = SCAN ? (scanText && scanText.textContent.length > 500 ? scanText.textContent.length : NPAGES * 2200)
      : (chars.reduce((a, b) => a + b, 0) || ft.textContent.length);
    const NUMS = "०१२३४५६७८९", NEP = (x) => String(x).replace(/[0-9]/g, (c) => NUMS[c]);
    const label = (k) => (SCAN ? `Page ${k + 1} of ${NPAGES}` : items[k] ? items[k].querySelector("a").textContent.replace(/\s+/g, " ").trim() : "");
    const short = (k) => { if (SCAN) return "पृष्ठ " + NEP(k + 1); const li = items[k]; if (!li) return ""; const o = li.querySelector(".own, [lang=en]"); return (o || li).textContent.trim(); };
    const KEY = "najirkosh-read:" + caseId;
    const CPM = 1000;          // characters a minute: an unhurried reading pace for Devanagari prose
    const mins = (c) => Math.max(1, Math.round(c / CPM));
    // what a "Continue reading" row shows when the place is only in this browser (static/continue.js)
    const h1 = document.querySelector(".vw-head h1"), cite = document.querySelector(".vw-cite");
    const ROW = { t: h1 ? h1.textContent.trim() : "", r: cite && cite.firstChild ? cite.firstChild.textContent.trim() : "", u: location.pathname };

    // the strip above the text: part · percent · time left, a thin fill, Contents (phones), and the resume offer
    const strip = document.createElement("div");
    strip.className = "vw-progress"; strip.setAttribute("lang", "en");
    strip.innerHTML = `<div class="vp-row"><span class="vp-sec" aria-live="off"></span><span class="vp-pct"></span><span class="vp-left"></span>
      <button type="button" class="vp-toc" aria-label="Contents and related cases">Contents</button></div>
      <div class="vp-offer" hidden></div><div class="vp-bar" aria-hidden="true"><i></i></div>`;
    const bar = SCAN && document.querySelector(".vw-scan .st-bar");
    if (bar) { bar.classList.add("has-progress"); bar.prepend(strip); }        // both stay at the top: one sticky row
    else (SCAN ? ft : ft.parentElement.querySelector(".vw-jumps") || ft).before(strip);
    const $s = (q) => strip.querySelector(q);
    strip.classList.toggle("noprog", !R.progress);
    // narrower screens, where the margin beside the text is too thin for the floating group: text size and paper/ink
    // sit at the end of this strip instead (it stays at the top while reading)
    const dock = document.querySelector(".vw-dock");
    if (dock) {
      const slim = matchMedia("(max-width: 1100px)");
      const place = () => {
        if (slim.matches) { $s(".vp-row").insertBefore(dock, $s(".vp-toc")); dock.classList.add("inline"); strip.classList.add("hasdock"); }
        else { document.body.append(dock); dock.classList.remove("inline"); strip.classList.remove("hasdock"); }
      };
      place();
      slim.addEventListener("change", place);
    }
    if (toc && R.progress) toc.hidden = false;

    // phones: the outline and the citing lists live in a sheet the Contents button opens (wider screens: the side column)
    const side = document.querySelector(".vw-side");
    const narrow = matchMedia("(max-width: 900px)");
    let sheet = null;
    const openSheet = () => {
      if (!side) return;
      sheet = document.createElement("div");
      sheet.className = "vp-sheet"; sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-label", "Contents");
      sheet.innerHTML = `<div class="vp-sheethead"><b>Contents</b><button type="button" aria-label="Close">×</button></div>`;
      sheet.append(side);
      document.body.append(sheet);
      document.body.classList.add("vp-sheet-open");
      sheet.querySelector("button").onclick = closeSheetP;
      sheet.addEventListener("click", (e) => { if (e.target.closest("a")) setTimeout(closeSheetP, 0); });
    };
    const home = side ? side.parentElement : null;
    const closeSheetP = () => {
      if (!sheet) return;
      home.append(side); sheet.remove(); sheet = null; document.body.classList.remove("vp-sheet-open");
    };
    $s(".vp-toc").onclick = () => (sheet ? closeSheetP() : openSheet());
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheetP(); });
    if (!side) $s(".vp-toc").remove();

    // where the reader is: the line a third of the way down the window; the end of the page counts as the end
    let tops = [], ftTop = 0, ftH = 1, pages = [];
    const measure = () => {
      if (SCAN) area = scanArea() || area;
      const r = area.getBoundingClientRect();
      ftTop = r.top + scrollY; ftH = Math.max(1, area.offsetHeight);
      tops = marks.map((m) => m.getBoundingClientRect().top + scrollY - ftTop);
      // on a scan: each page's top and height, so a place is "page i, this far down it" in either view
      pages = SCAN ? pagesOf(area).map((e) => { const b = e.getBoundingClientRect(); return [b.top + scrollY, Math.max(1, b.height)]; }) : [];
    };
    const posNow = () => {
      if (innerHeight + scrollY >= document.documentElement.scrollHeight - 4 && scrollY > 0) return 1;
      const y = scrollY + innerHeight * 0.33;
      if (SCAN && pages.length) {
        let i = 0; pages.forEach((g, k) => { if (g[0] <= y) i = k; });
        return Math.max(0, Math.min(1, (i + Math.max(0, Math.min(1, (y - pages[i][0]) / pages[i][1]))) / pages.length));
      }
      return Math.max(0, Math.min(1, (y - ftTop) / ftH));
    };
    const secAt = (p) => {
      if (SCAN) return Math.min(NPAGES - 1, Math.floor(p * NPAGES));
      let k = 0; const y = p * ftH; tops.forEach((t, i) => { if (t <= y + 2) k = i; }); return k;
    };
    const secEnd = (k) => (k + 1 < tops.length ? tops[k + 1] / ftH : 1);

    let state = { pos: 0, furthest: 0, section: "", updated: 0 };
    if (R.resume) try { state = Object.assign(state, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) { /* none */ }
    let offer = null;            // the saved place, while "Continue from …" is on offer
    let moved = false;           // the reader has scrolled since the page opened

    const draw = () => {
      const p = posNow(), k = secAt(p);
      $s(".vp-sec").textContent = label(k) || "";
      $s(".vp-pct").textContent = Math.round(p * 100) + "%";
      const left = (1 - p) * total;
      $s(".vp-left").textContent = p >= 0.995 ? "finished" : p < 0.01 ? `about ${mins(total)} min read` : `about ${mins(left)} min left`;
      $s(".vp-bar i").style.width = (p * 100).toFixed(1) + "%";
      const far = Math.max(state.furthest || 0, moved ? p : 0);
      items.forEach((li, i) => { li.classList.toggle("cur", i === k); li.classList.toggle("read", far >= secEnd(i) - 0.003); });
      return { p, k };
    };

    // keeping the place: this browser at once; the server every few seconds while reading, and when the page goes away
    const canSync = () => R.resume && (!ME.hosted || ME.user);
    const send = (keepalive) => {
      if (!canSync() || !state.updated) return;
      fetch("/api/reading/" + caseId, { method: "PUT", keepalive: !!keepalive, credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": ME.token || "" },
        body: JSON.stringify({ pos: state.pos, furthest: state.furthest, section: state.section, updated: state.updated }) }).catch(() => {});
    };
    let lastSent = 0, sendT = 0, dirty = false;
    const keep = (p, k) => {
      if (!R.resume) { if (p > 0.15) resumeHint(); return; }
      if (offer && p <= offer.pos) return;        // a glance at the top doesn't lose the saved place
      if (offer && p > offer.pos) hideOffer();
      state = Object.assign({ pos: +p.toFixed(4), furthest: +Math.max(state.furthest || 0, p).toFixed(4), section: short(k), updated: Math.floor(Date.now() / 1000) }, ROW);
      try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* full or private */ }
      dirty = true;
      clearTimeout(sendT);
      const wait = Math.max(0, 8000 - (Date.now() - lastSent));
      sendT = setTimeout(() => { lastSent = Date.now(); dirty = false; send(); }, Math.max(wait, 1500));
    };
    const flush = () => { if (dirty) { dirty = false; clearTimeout(sendT); send(true); } };
    addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flush(); });

    let raf = 0;
    addEventListener("scroll", () => {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0; moved = true;
        const { p, k } = draw();
        if (p > 0.01 || state.updated) keep(p, k);
      });
    }, { passive: true });
    const remeasure = () => { measure(); draw(); };
    addEventListener("resize", remeasure);
    new ResizeObserver(remeasure).observe(SCAN ? SCAN.querySelector(".vw-scan") : ft);   // text size, fonts arriving, annotations, pages ⇄ text
    measure(); draw();

    // "Continue from …": the newer of this browser's place and the account's
    const scrollToPos = (p) => {
      measure();
      let y = ftTop + p * ftH - innerHeight * 0.33;
      if (SCAN && pages.length) {
        const i = Math.min(pages.length - 1, Math.floor(p * pages.length)), g = pages[i];
        y = g[0] + (p * pages.length - i) * g[1] - innerHeight * 0.33;
      }
      scrollTo({ top: Math.max(0, y), behavior: "auto" });
    };
    function hideOffer() { offer = null; $s(".vp-offer").hidden = true; strip.classList.remove("offering"); }
    const showOffer = (s) => {
      offer = s;
      const o = $s(".vp-offer");
      const where = s.section ? `<b lang="ne">${esc(s.section)}</b> · ` : "";
      const was = s.from_scan ? " on the court's scanned copy (now nkp.gov.np's text; about the same place)" : "";
      o.innerHTML = `<span>You were reading ${where}${Math.round(s.pos * 100)}%${was}</span>
        <button type="button" class="btn small primary" data-go>Continue</button><button type="button" class="btn small" data-x>Start from the top</button>`;
      o.hidden = false; strip.classList.add("offering");
      o.querySelector("[data-go]").onclick = () => { const p = s.pos; hideOffer(); scrollToPos(p); };
      o.querySelector("[data-x]").onclick = () => { hideOffer(); };
    };
    // signed out on the website: resuming needs an account, so once well into the text, say so (until dismissed)
    let hinted = false;
    function resumeHint() {
      if (hinted || offer || !ME.hosted || ME.user) return;
      hinted = true;
      try { if (localStorage.getItem("najirkosh-resume-hint") === "off") return; } catch (e) { /* show it */ }
      const o = $s(".vp-offer");
      o.innerHTML = `<span>Create a free account to see how far you've read, the outline of each judgement, and to pick up where you left off on any device.</span>
        <a class="btn small primary" href="/signup?next=${here()}">Create a free account</a><a class="btn small" href="/login?next=${here()}">Sign in</a>
        <button type="button" class="btn small" data-x aria-label="Not now">×</button>`;
      o.hidden = false; strip.classList.add("offering");
      o.querySelector("[data-x]").onclick = () => {
        o.hidden = true; strip.classList.remove("offering");
        try { localStorage.setItem("najirkosh-resume-hint", "off"); } catch (e) { /* ignore */ }
      };
    }
    (async () => {
      if (!R.resume) return;
      let saved = state.updated ? state : null;
      if (canSync()) {
        const r = await fetch("/api/reading/" + caseId, { credentials: "same-origin" }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
        const srv = r && r.item;
        if (srv && (!saved || srv.updated > saved.updated)) {
          saved = srv;
          state = Object.assign({}, srv, ROW, { furthest: Math.max(srv.furthest || 0, state.furthest || 0) });
          try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
        } else if (saved && (!srv || saved.updated > srv.updated)) send();     // this browser read further offline / before signing in
      }
      draw();
      const jumped = location.hash.length > 1 || new URLSearchParams(location.search).has("hl");
      if (saved && saved.pos > 0.03 && saved.pos < 0.985 && !jumped && posNow() < saved.pos - 0.02) showOffer(saved);
    })();
  });
})();

// Case card: hovering (or focusing) a judgement in the side lists ("Precedents it cites", "Later judgements citing it")
// or a cited judgement marked on a scanned page shows its card: number, subject, type, parties, reference and date, outcome, its first headnote (as stored), and how
// many later judgements cite it. Mouse and keyboard only; on touch screens the link just opens the case.
(() => {
  if (!window.matchMedia("(hover: hover)").matches) return;
  const NUMS = "०१२३४५६७८९", NE = (x) => String(x ?? "").replace(/[0-9]/g, (c) => NUMS[c]);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  const cache = new Map();
  const card = document.createElement("div");
  card.className = "vw-card"; card.setAttribute("role", "tooltip"); card.hidden = true;
  document.body.appendChild(card);
  let cur = null, showT = 0, hideT = 0;
  const get = (id) => {
    if (!cache.has(id)) cache.set(id, fetch("/api/viewer/card/" + id).then((r) => (r.ok ? r.json() : null)).catch(() => null));
    return cache.get(id);
  };
  const draw = (d) => {
    // the same parts and look as a card in the search page's list (static/app.js renderKeyList)
    const tag = (t) => {
      const col = t.t === "area" ? `var(--fam-${d.fam})` : t.t === "law" ? `var(--${t.law === "prov" ? "sec" : "act"})` : "";
      return `<span class="atag ${t.t}${t.s ? " " + t.s : ""}${t.u ? " unc" : ""}${col ? " col" : ""}"${col ? ` style="--tc:${col}"` : ""} title="${esc(t.en)}">${esc(NE(t.l))}</span>`;
    };
    card.innerHTML = `<div class="kt"><span class="nn">नि.नं. ${esc(NE(d.dn))}</span> ${esc(d.subject)}${d.later ? ` <span class="lbm lbm-${d.later.say}">${esc(d.later.word)}</span>` : ""}${d.old ? ` <span class="lbm lbm-old">${esc(d.old.word)}</span>` : ""}</div>
      ${d.tags.length ? `<div class="rtags">${d.tags.map(tag).join("")}</div>` : ""}
      <div class="kr">${esc(d.ref)}${d.year ? ` · ${esc(NE(d.year))}` : ""}${d.bench ? ` · ${esc(d.bench)}` : ""}${d.outcome ? ` · ${esc(d.outcome)}` : ""}</div>
      <div class="kc"><i class="fam" style="background:var(--fam-${d.fam})"></i><span>cited by later judgements</span><span class="dots"></span><b>${esc(NE(d.cited_by))}</b></div>
      ${d.parties ? `<div class="kparty">${esc(d.parties)}</div>` : ""}
      ${d.key ? `<div class="kp">${esc(NE(d.key))}</div>` : ""}`;
  };
  const place = (a) => {
    const r = a.getBoundingClientRect(), w = card.offsetWidth, h = card.offsetHeight;
    // beside a side list: to its left, over the margin, not the text being read; a citation on a scanned page: under or over its line
    let x = a.matches(".pm-cite") ? -1 : r.left - w - 14;
    if (x < 8) x = Math.min(window.innerWidth - w - 8, r.left);
    let y = Math.max(8, Math.min(r.top - 12, window.innerHeight - h - 8));
    if (x === Math.min(window.innerWidth - w - 8, r.left)) y = r.bottom + 6 + h > window.innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6;
    card.style.left = x + "px"; card.style.top = y + "px";
  };
  const show = (a) => {
    clearTimeout(hideT); clearTimeout(showT);
    showT = setTimeout(async () => {
      const d = await get(a.dataset.card);
      if (!d || cur !== a) return;
      draw(d); card.hidden = false; place(a); card.classList.add("on");
    }, 220);
  };
  const hide = () => { clearTimeout(showT); clearTimeout(hideT); hideT = setTimeout(() => { card.classList.remove("on"); card.hidden = true; cur = null; }, 160); };
  // on a scanned page the words to select lie over the marks (static/pdfnotes.js), so the citation is looked up under the pointer
  const pick = (e) => e.target.closest && (e.target.closest("a[data-card]")
    || (e.type === "mouseover" && e.target.closest("#scanpages .pg") && document.elementsFromPoint(e.clientX, e.clientY).find((x) => x.matches("a.pm-cite[data-card]"))) || null);
  document.addEventListener("mouseover", (e) => {
    const a = pick(e);
    if (a) { clearTimeout(hideT); if (a !== cur || card.hidden) { cur = a; show(a); } }
    else if (cur && cur.matches(".pm-cite") && !card.contains(e.target)) hide();
  });
  document.addEventListener("mouseout", (e) => { const a = pick(e); if (a ? !a.contains(e.relatedTarget) && !card.contains(e.relatedTarget) : cur && !e.relatedTarget) hide(); });
  document.addEventListener("focusin", (e) => { const a = pick(e); if (a) { cur = a; show(a); } });
  document.addEventListener("focusout", (e) => { if (pick(e)) hide(); });
  card.addEventListener("mouseenter", () => clearTimeout(hideT));
  card.addEventListener("mouseleave", hide);
  addEventListener("scroll", () => { if (!card.hidden) hide(); }, { passive: true });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && !card.hidden) hide(); });
})();
