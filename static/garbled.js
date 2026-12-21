// English that nkp.gov.np shows as meaningless Devanagari ("त्जभ क्तबतभ" for "The State"): the text stays as the page has it,
// and a click or tap on it shows what it probably says and why it looks like that (nkp/garbled.py). For the judgement
// viewer (nkp/pages.py).
(() => {
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const css = document.createElement("style");
  css.textContent = `
.garb-pop { position: absolute; z-index: 2000; box-sizing: border-box; width: min(400px, calc(100vw - 24px)); max-height: min(70vh, 560px); overflow-y: auto;
  background: var(--surface, var(--paper)); color: var(--ink); border: 1px solid var(--ink); box-shadow: 0 8px 28px rgba(0, 0, 0, .18);
  padding: 14px 16px; font: 13.5px/1.5 var(--grotesk, var(--sans, sans-serif)); text-align: left; white-space: normal; }
.garb-pop .gp-k { margin: 0 24px 4px 0; font-size: 12px; color: var(--ink-3); }
.garb-pop .gp-en { margin: 0 0 10px; font-family: var(--serif); font-size: 16.5px; line-height: 1.55; overflow-wrap: anywhere; user-select: text; }
.garb-pop .gp-en u { text-decoration: underline dotted var(--gold); text-underline-offset: 4px; }
.garb-pop .gp-en u::after { content: "?"; font-size: .7em; vertical-align: super; color: var(--gold); }
.garb-pop p.gp-why { margin: 8px 0 0; color: var(--ink-2); }
.garb-pop .gp-links { margin: 0 0 10px; padding: 8px 0 0; border-top: 1px solid var(--rule, rgba(0,0,0,.15)); }
.garb-pop .gp-links p { margin: 0 0 6px; font-size: 12px; color: var(--ink-3); }
.garb-pop .gp-go { display: block; width: 100%; margin: 0 0 6px; padding: 6px 8px; text-align: left; font: inherit; color: var(--ink);
  background: none; border: 1px solid var(--rule, rgba(0,0,0,.25)); cursor: pointer; }
.garb-pop .gp-go:hover, .garb-pop .gp-go:focus-visible { border-color: var(--ink); }
.garb-pop .gp-go small { display: block; color: var(--ink-3); font-size: 12px; }
.garb-pop .gp-x { position: absolute; top: 4px; right: 6px; width: 32px; height: 32px; background: none; border: 0; font-size: 20px; color: var(--ink-2); cursor: pointer; }
@media (max-width: 900px) { .garb-pop { position: fixed; left: 0; right: 0; bottom: 0; width: 100%; max-height: 55vh; border-width: 1px 0 0; padding-bottom: calc(16px + env(safe-area-inset-bottom)); } }
.garb-ask { max-height: none; width: min(380px, calc(100vw - 24px)); }
.gp-opt { display: flex; gap: 8px; align-items: flex-start; margin: 8px 0; font-size: 13.5px; line-height: 1.45; cursor: pointer; }
.gp-opt input { margin-top: 3px; flex: none; }
.garb-ask .gp-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.garb-notes { display: none; }
@media print {
  .garb-pop { display: none !important; }
  .garb-print .ft-garb[data-n]::after { content: "[" attr(data-n) "]"; font: .62em var(--grotesk, sans-serif); vertical-align: super; }
  .garb-print .garb-notes { display: block; margin-top: 18px; font-family: var(--grotesk, sans-serif); font-size: 9pt; line-height: 1.5; }
  .garb-notes h2 { break-after: avoid; } .garb-notes p { margin: 0 0 8px; }
  .garb-notes .gn { margin: 0 0 5px; overflow-wrap: anywhere; } .garb-notes .gn b { font-weight: 600; }
}`;
  document.head.appendChild(css);
  let pop = null, from = null;
  function close(back) {
    if (!pop) return;
    pop.remove(); pop = null;
    if (from) { from.classList.remove("on"); if (back) from.focus({ preventScroll: true }); from = null; }
  }
  function open(el, y) {
    close();
    from = el; el.classList.add("on");
    const doubt = new Set((el.dataset.doubt || "").split(" ").filter(Boolean));
    const en = esc(el.dataset.en).replace(/&[#\w]+;|[A-Za-z]+/g, (w) => (doubt.has(w) ? `<u>${w}</u>` : w));
    pop = document.createElement("div");
    pop.className = "garb-pop"; pop.lang = "en";
    pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Garbled English");
    // what else sits in this passage: a highlight of the reader's, and the treaties and judgements it names (those links
    // show garbled signs too, so the card names them in readable words)
    const same = [...document.querySelectorAll(`.fulltext .ft-garb[data-run="${el.dataset.run}"]`)];
    const mk = new Set();
    [el, ...same].forEach((x) => { const m = x.closest("mark.nt-hl") || x.querySelector("mark.nt-hl"); if (m) mk.add(m); });
    const links = [];
    for (const a of document.querySelectorAll(`.fulltext .ft-law[data-run="${el.dataset.run}"], .fulltext .ft-cite[data-run="${el.dataset.run}"]`)) {
      if (!links.some((b) => (b.dataset.v || b.title) === (a.dataset.v || a.title))) links.push(a);
    }
    let extra = "";
    const marks = [...mk];
    if (marks.length && window.najirKoshOpenNote) {
      extra += `<div class="gp-links"><p>Your highlight</p>${marks.map((m, i) => `<button type="button" class="gp-go" data-hl="${i}">Open your highlight${marks.length > 1 ? " " + (i + 1) : ""}: its colour, note, or remove it</button>`).join("")}</div>`;
    }
    if (links.length) {
      extra += `<div class="gp-links"><p>Linked in this passage</p>${links.map((a, i) => `<button type="button" class="gp-go" data-ln="${i}" lang="ne">${esc(a.dataset.v || a.title || a.textContent)}<small lang="en">${a.classList.contains("ft-law") ? "Open the law or treaty" : "Open the judgement"}</small></button>`).join("")}</div>`;
    }
    pop.innerHTML = `<button type="button" class="gp-x" aria-label="Close">×</button>
      <p class="gp-k">Probably reads (garbled by a likely font conversion error in the original)</p><p class="gp-en">${en}</p>${extra}
      <p class="gp-why"><b>Probable cause:</b> a font conversion error in the original. Judgements used to be typed in Nepali fonts such as Preeti, where each English key draws a Nepali sign. When the text was converted to Unicode, this English was probably converted along with the Nepali, so every letter became a Nepali sign.</p>
      <p class="gp-why">nkp.gov.np has these same characters. The English is NajirKosh's reading by a program, not checked against the printed magazine${doubt.size ? "; words marked ? are uncertain" : ""}. Please confirm before quoting.</p>`;
    pop.addEventListener("click", (e) => {
      const b = e.target.closest(".gp-go"); if (!b) return;
      e.stopPropagation();
      if (b.dataset.hl != null) { const m = marks[+b.dataset.hl]; close(); window.najirKoshOpenNote(+m.dataset.nid); return; }
      const a = links[+b.dataset.ln]; close();
      a.scrollIntoView({ block: "center" }); a.click();
    });
    document.body.appendChild(pop);
    if (innerWidth > 900) {        // beside the line that was clicked (a passage can be longer than the screen); phones: along the bottom, below
      const all = [...el.getClientRects()], h = pop.offsetHeight;
      const r = (y != null && all.find((x) => y >= x.top - 4 && y <= x.bottom + 4)) || all[0];
      const top = r.bottom + 8 + h <= innerHeight ? r.bottom + 8 : r.top - 8 - h >= 0 ? r.top - 8 - h : Math.max(8, innerHeight - h - 8);
      pop.style.left = Math.max(12, Math.min(r.left, document.documentElement.clientWidth - pop.offsetWidth - 12)) + scrollX + "px";
      pop.style.top = top + scrollY + "px";
    }
    pop.querySelector(".gp-x").onclick = () => close(true);
    pop.querySelector(".gp-x").focus({ preventScroll: true });
  }
  const off = () => { const a = document.getElementById("ann"); return a && a.type === "checkbox" && !a.checked; };   // Annotations switched off
  document.addEventListener("click", (e) => {
    const el = e.target.closest && e.target.closest(".ft-garb");
    if (el) { if (!off() && getSelection().isCollapsed) { if (el === from) close(); else open(el, e.clientY); } return; }
    if (pop && !pop.contains(e.target)) close();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && pop) close(true);
    if ((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches(".ft-garb") && !off()) { e.preventDefault(); open(e.target); }
  });
  // Download as PDF: the readings as numbered notes after the judgement, when the reader asks for them. The judgement's own
  // text is never touched (the numbers are drawn by the styles above), and Ctrl+P alone prints it plain.
  const all = [...document.querySelectorAll(".fulltext .ft-garb")];
  if (all.length) {
    let asked = false;
    const runs = new Map();
    for (const x of all) { if (!runs.has(x.dataset.run)) runs.set(x.dataset.run, []); runs.get(x.dataset.run).push(x); }
    const clear = () => {
      document.documentElement.classList.remove("garb-print");
      all.forEach((x) => x.removeAttribute("data-n"));
      document.querySelectorAll(".garb-notes").forEach((x) => x.remove());
      removeEventListener("afterprint", clear);
    };
    const set = (on) => {
      clear(); asked = true;
      setTimeout(() => { asked = false; }, 0);
      if (!on) return;
      const nums = new Map(), rows = [];       // the same words with the same reading share one number
      for (const parts of runs.values()) {
        const r = document.createRange(); r.setStartBefore(parts[0]); r.setEndAfter(parts[parts.length - 1]);
        const was = r.toString().replace(/\s+/g, " ").trim(), en = parts[0].dataset.en, key = was + "|" + en;
        if (!nums.has(key)) {
          nums.set(key, nums.size + 1);
          const doubt = new Set((parts[0].dataset.doubt || "").split(" ").filter(Boolean));
          const read = esc(en).replace(/&[#\w]+;|[A-Za-z]+/g, (w) => (doubt.has(w) ? w + " (?)" : w));
          rows.push(`<div class="gn"><b>[${nums.size}]</b> <span lang="ne">${esc(was.length > 60 ? was.slice(0, 60) + "…" : was)}</span>: ${read}</div>`);
        }
        parts[parts.length - 1].dataset.n = nums.get(key);
      }
      const box = document.createElement("section");
      box.className = "garb-notes"; box.lang = "en";
      box.innerHTML = `<h2>Garbled English: probable readings</h2>
        <p>Not part of the judgement. nkp.gov.np shows these English words in Nepali signs, probably because of a font conversion error in the original. The English is NajirKosh's reading by a program, not checked against the printed magazine. Words marked (?) are uncertain. Please confirm before quoting.</p>${rows.join("")}`;
      const src = document.querySelector(".vw-source");
      if (src) src.after(box); else ft0().after(box);
      document.documentElement.classList.add("garb-print");
      addEventListener("afterprint", clear);
    };
    const ft0 = () => document.querySelector(".fulltext");
    const box = `<label class="gp-opt"><input type="checkbox"><span>Add the probable English of the garbled passages (${runs.size}) as numbered notes at the end. The judgement's text stays as published.</span></label>`;
    window.najirKoshGarbledPdf = {
      box, set,
      ask(btn) {
        if (asked) return false;
        close();
        pop = document.createElement("div");
        pop.className = "garb-pop garb-ask"; pop.lang = "en";
        pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Download as PDF");
        pop.innerHTML = `<button type="button" class="gp-x" aria-label="Close">×</button><p class="gp-k">Download as PDF</p>${box}
          <div class="gp-row"><button type="button" class="btn small primary">Continue</button></div>`;
        document.body.appendChild(pop);
        if (innerWidth > 900) {
          const r = btn.getBoundingClientRect();
          pop.style.left = Math.max(12, Math.min(r.left, document.documentElement.clientWidth - pop.offsetWidth - 12)) + scrollX + "px";
          pop.style.top = r.bottom + 8 + scrollY + "px";
        }
        pop.querySelector(".gp-x").onclick = () => close();
        const go = pop.querySelector(".btn"), me = pop;
        go.onclick = () => { const on = me.querySelector("input").checked; close(); set(on); btn.click(); };
        go.focus({ preventScroll: true });
        return true;
      },
    };
  }
  // words searched for that are only in the English (?hl=, from the map): those places are tinted, and the first is shown
  const hl = new URLSearchParams(location.search).get("hl");
  const ft = document.querySelector(".fulltext");
  if (hl && ft) {
    const terms = hl.toLowerCase().split("|").map((t) => t.trim()).filter((t) => t.length > 1 && /[a-z]/.test(t));
    const hits = [...ft.querySelectorAll(".ft-garb")].filter((x) => terms.some((t) => x.dataset.en.toLowerCase().includes(t)));
    hits.forEach((x) => x.classList.add("hit"));
    if (hits.length && !ft.querySelector("mark.hl")) hits[0].scrollIntoView({ block: "center" });
  }
})();
