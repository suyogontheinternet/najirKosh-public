/* NajirKosh: the official text of a cited section, from lawcommission.gov.np (or, for a law it lacks, another
   government site, named with the text). Shown only as images of the official PDF page: the files' text layer is
   garbled, so nothing is retyped. Loaded before app.js only when the laws are downloaded (nkp/laws.py); app.js calls
   window.najirKoshStatutes with the parts of the app this needs. */
window.najirKoshStatutes = (core) => {
  const { NE, esc, caseById } = core;
  // hosted, signed out (nkp/laws.py): the box says what it would show and asks for a free account
  const LOCKED = !!window.NAJIRKOSH_LAWS_LOCKED;
  const here = () => `${location.pathname}${location.search}${location.hash}`;   // this page, to come back to after signing in
  const lockedHtml = (what) => `<div class="st-lock"><b>${what}</b>
      <div class="st-why">The section's text from the Nepal Law Commission's official file, exactly as published, beside the judgement. Free with an account.</div>
      <a class="btn small primary" href="/signup?next=${encodeURIComponent(here())}">Create a free account</a>
      <a class="linkbtn" href="/login?next=${encodeURIComponent(here())}">Sign in</a></div>`;
  const fmtDates = (ds) => ds.map((x) => NE(x)).join(", ");
  function statuteHtml(r) {
    if (r.status !== "found") {
      return `<div class="st-na"><b>Official text: ${esc(r.message || "information unavailable")}</b>
        <div class="st-why">${esc(r.reason || "")}.</div>
        ${r.doc ? `<div class="st-why">Official file: <a href="${esc(r.doc.pdf_url)}" target="_blank" rel="noopener">${esc(r.doc.source_label || r.doc.source)}: ${esc(r.doc.title)} (PDF) ↗</a></div>` : ""}
        <div class="st-why"><a href="/missing-laws" target="_blank" rel="noopener">All laws still without an official file ↗</a></div>
        ${r.downloading ? `<div class="st-why">The laws are still being downloaded from lawcommission.gov.np; more may be available later.</div>` : ""}</div>`;
    }
    const d = r.doc;
    const sheet = d.sheet || 1;   // a booklet printed two pages to a sheet is stored split: page n is sheet n/2
    const pdfPage = Math.floor((r.crops[0] ? r.crops[0].page : 0) / sheet) + 1;
    const pdf = `${d.pdf_url}#page=${pdfPage}`;
    const unit = r.unit ? " " + r.unit : "";
    const imgs = r.crops.map((c) => `${c.part === "footnotes" ? `<div class="st-part">Footnotes on page ${NE(Math.floor(c.page / sheet) + 1)} of the file</div>` : ""}
        <a href="/api/statute/img/${d.id}/${c.page}/${c.y0}/${c.y1}.png" target="_blank" rel="noopener" title="Open larger"><img class="st-img${c.part === "footnotes" ? " st-foot" : ""}" loading="lazy" src="/api/statute/img/${d.id}/${c.page}/${c.y0}/${c.y1}.png"${c.w ? ` width="${Math.round(c.w)}" height="${Math.round(c.y1 - c.y0)}"` : ""}
          alt="${esc((r.word + " " + r.section + unit).trim())} of ${esc(d.title)}, page ${Math.floor(c.page / sheet) + 1} of the official PDF (image)"></a>`).join("");
    return `<div class="st-head"><span class="st-label">Official text</span> ${esc(d.title)} · ${esc(r.word)}${r.section ? " " + NE(r.section) : ""}${esc(unit)}</div>
      ${r.flags.length ? `<div class="st-unc"><b>Uncertain</b><ul>${r.flags.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>` : ""}
      ${(r.info || []).map((x) => `<div class="st-why">${esc(x)}</div>`).join("")}
      ${r.sub ? `<div class="st-why">The judgement cites ${esc(r.word)} ${NE(r.section)}${NE(esc(r.sub))}${esc(unit)}; the whole ${r.unit ? esc(r.unit) : esc(r.word)} is shown.</div>` : ""}
      <div class="st-imgs">${imgs}</div>
      <div class="st-src">Exactly as in the official file (an image of the page, not retyped).<br>
        Source: <a href="${esc(pdf)}" target="_blank" rel="noopener">${esc(d.source_label || d.source)} — ${esc(d.title)} (PDF, page ${NE(pdfPage)}) ↗</a>
        ${d.content_url ? ` · <a href="${esc(d.content_url)}" target="_blank" rel="noopener">its page ↗</a>` : ""}<br>
        ${d.source === "supplied" ? `${esc(d.note || "")}<br>` : d.source !== "lawcommission.gov.np" ? `${d.first_published ? `lawcommission.gov.np has only the amended law, without this section, so the first version on ${esc(d.source)} is shown.` : `lawcommission.gov.np doesn't list this law, so the copy on ${esc(d.source)} is shown.`}${d.note ? " " + esc(d.note) : ""}${sheet > 1 ? " The file is printed two pages to a sheet; NajirKosh shows one page of it." : ""}<br>` : ""}
        Version: ${d.uploaded ? `the file put on the site ${esc(d.uploaded)}` : "the file on the site when downloaded"}${d.amend_dates.length ? `; dates on its first page (enacted, then amended): ${fmtDates(d.amend_dates)}` : ""}.
        Downloaded ${esc((d.fetched_at || "").slice(0, 10))}.</div>`;
  }
  // answers are kept for the session, so a page redrawn on Back fills at once and keeps its scroll place
  const ST_CACHE = new Map();
  async function loadStatute(box) {
    const prov = box.dataset.prov, act = box.dataset.act, cid = +box.dataset.cid || 0;
    const c = cid ? caseById(cid) : null;
    const inf = c && c.const_inf && c.const_inf[prov.split(" — ")[0]];
    // a case's section page (dated by the decision), a section's own page, or an act's प्रस्तावना
    const url = act != null ? `/api/statute/preamble?act=${encodeURIComponent(act)}`
      : `/api/statute?${cid ? `case=${cid}&` : ""}prov=${encodeURIComponent(prov)}${inf ? "&const=" + inf : ""}${box.dataset.guess ? "&guess=" + encodeURIComponent(box.dataset.guess) : ""}`;
    // an act's box has two parts, its प्रस्तावना and the प्रारम्भिक chapter after it, filled from one answer
    const fill = (html, r) => {
      const pre = box.querySelector('[data-part="pre"]'), pl = box.querySelector('[data-part="prelim"]');
      if (!pre) { box.innerHTML = html; return; }
      pre.innerHTML = html;
      if (pl) pl.innerHTML = r ? statuteHtml(r.prelim || { status: "unavailable" }) : html;
    };
    const show = (r) => fill(statuteHtml(r), r);
    if (LOCKED) { fill(lockedHtml(act != null ? "Official text of this act" : "Official text of this section"), { prelim: null }); box.querySelectorAll('[data-part="prelim"]').forEach((p) => { p.innerHTML = lockedHtml("Official text of the preliminary chapter"); }); return; }
    if (ST_CACHE.has(url)) { show(ST_CACHE.get(url)); return; }
    fill(`<div class="st-why">Looking for the official text…</div>`);
    try {
      const r = await fetch(url).then((x) => x.json());
      if (!r.downloading) ST_CACHE.set(url, r);
      if (box.isConnected) show(r);
    } catch (e) {
      if (box.isConnected) fill(`<div class="st-na"><b>Official text: information unavailable</b><div class="st-why">The app couldn't look it up just now.</div></div>`);
    }
  }
  function wireStatutes(d) {
    // the "How this judgement cites the section" panel gets the section's official text
    const all = d.querySelector('.actions button[data-ent="prov"]'), cs = d.querySelector(".meta [data-case]");
    if (all && cs && !d.querySelector(".statute")) {
      all.closest(".actions").insertAdjacentHTML("afterend", `<section class="statute" data-prov="${esc(all.dataset.v)}" data-cid="${cs.dataset.case}"></section>`);
      loadStatute(d.querySelector(".statute"));
    }
    // a section's own page (opened from an act's page, a search or the graph): its official text, undated
    const meta = d.querySelector(":scope > .meta");
    const secPage = d.querySelector('.nnhead [data-filter="prov"]');
    if (secPage && meta && !d.querySelector(".statute")) {
      meta.insertAdjacentHTML("afterend", `<section class="statute" data-prov="${esc(secPage.dataset.v)}"></section>`);
      loadStatute(d.querySelector(".statute"));
    }
    // an act's page, or how a judgement cites the act: its प्रस्तावना (preamble) and प्रारम्भिक chapter, each folded away in one click
    // (on the judgement's page the chapter starts folded, so the passages aren't pushed far down)
    const actPage = d.querySelector('.nnhead [data-filter="act"]'), actCite = cs && d.querySelector('.actions button[data-ent="act"]');
    const actAt = actPage ? meta : actCite ? actCite.closest(".actions") : null;
    if (actAt && !d.querySelector(".statute")) {
      actAt.insertAdjacentHTML("afterend", `<div class="statute st-act" data-act="${esc((actPage || actCite).dataset.v)}">
        <details class="st-pre" open><summary>प्रस्तावना <span class="st-label">preamble · official text</span></summary><div class="st-body" data-part="pre"></div></details>
        <details class="st-pre"${actPage ? " open" : ""}><summary>प्रारम्भिक <span class="st-label">preliminary chapter · official text</span></summary><div class="st-body" data-part="prelim"></div></details></div>`);
      loadStatute(d.querySelector(".statute"));
    }
    const lawsHint = d.querySelector('.tabpane[data-pane="laws"] .hint');
    if (lawsHint && !lawsHint.dataset.st) {
      lawsHint.dataset.st = "1";
      lawsHint.insertAdjacentText("beforeend", " A section also shows its official text from lawcommission.gov.np (or, for a law it lacks, another government site, named with the text).");
    }
  }

  // ------------------------------------------------------------------ a hint under a search for a law
  // "मुलुकी अपराध संहिता", "muluki ain", "संविधान धारा १६": offer the official text of that act (or section) when
  // NajirKosh has its file. Signed out on the hosted site, the hint is a reason to create a free account.
  const LAW_WORD = /ऐन|संहिता|संविधान|नियमावली|नियम|अध्यादेश/;
  const STOP = new Set(["को", "का", "की", "र", "तथा"]);
  function actFor(text) {
    const words = core.NE(text).replace(/[,।()]/g, " ").split(/\s+/).filter((w) => w.length > 1 && !STOP.has(w));
    if (!words.length) return null;
    const hit = core.actCounts().find(([a]) => { const A = a.replace(/[,।()]/g, " "); return words.every((w) => A.includes(w)); });
    return hit ? hit[0] : null;
  }
  document.addEventListener("najirkosh:searched", async (e) => {
    const { q, r, prov, seq, box, current } = e.detail;
    const text = (r && r.converted ? r.converted.to : q).trim();
    const act = prov ? prov.split(" — ")[0] : LAW_WORD.test(text) ? actFor(text) : null;
    if (!act) return;
    const d = await fetch("/api/statute/has?act=" + encodeURIComponent(act)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    if (!d || !d.found || current() !== seq || !box.isConnected) return;
    const what = prov ? `${esc(core.NE(prov.replace(" — ", " ")))}` : esc(act);
    const hints = box.querySelector(".lawhints") || box.appendChild(Object.assign(document.createElement("div"), { className: "lawhints" }));
    hints.insertAdjacentHTML("afterbegin", `<div class="searchtip lawhint" data-hint="statute"><span class="lh-tag">Official text</span> ` + (LOCKED
      ? `Read ${what} as the Nepal Law Commission publishes it, beside the judgements. Free with an account: <a href="/signup?next=${encodeURIComponent(here())}">create a free account</a> or <a href="/login?next=${encodeURIComponent(here())}">sign in</a>.`
      : `${what}, as the Nepal Law Commission publishes it. <button class="linkbtn" type="button">Read it</button>`) + `</div>`);
    const b = hints.querySelector('[data-hint="statute"] button');
    if (b) b.onclick = () => core.openEntity(prov ? "prov" : "act", prov || act);
  });

  return {
    wirePanel: wireStatutes,
    loadBox: loadStatute,   // the judgement viewer (static/viewer.js) fills its own box
    tourSteps: [
      { el: "#panel", tab: "laws", spot: "#detail .tabpane[data-pane=\"laws\"]", title: "The law itself, beside the judgement", text: "In a case, the Laws tab lists every act and section it cites. Click a section to see where and how the judgement uses it, together with the section's official text from the Law Commission (shown exactly as published, page by page)." },
    ],
  };
};
