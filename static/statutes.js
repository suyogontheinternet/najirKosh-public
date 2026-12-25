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
  // an international treaty or declaration (nkp/statutes/treaties.py): the English official text, with the Nepali
  // translation (where there is one) folded below it, each an image of its published page, and whether Nepal joined it
  const MEMBER = { yes: ["Nepal is a party", "yes"], signed: ["Nepal signed, but isn't listed as a party", "part"], no: ["Nepal isn't a party", "no"] };
  function nepalHtml(r) {
    const n = r.nepal, m = r.kind === "declaration" ? ["A declaration, not a treaty", "part"] : MEMBER[n.member] || ["Nepal's status: information unavailable", "part"];
    return `<div class="st-nepal"><span class="st-badge ${m[1]}">${m[0]}</span> ${esc(n.text)}${n.url ? ` <a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.source)} ↗</a>` : ""}</div>`;
  }
  function treatyHtml(r) {
    const sec = r.num ? "धारा " + NE(r.num) : "opening", parts = r.parts.map((p) => {
      const head = `<div class="st-part"><b>${esc(p.what)}</b>${p.lang === "ne" && p.areas.length ? " · Nepali isn't an official language of this treaty, so this is a translation" : ""}</div>`;
      if (!p.areas.length) return `${head}<div class="st-why">Information unavailable: ${esc(p.reason)}.${p.doc ? ` <a href="${esc(p.doc.url)}" target="_blank" rel="noopener">The whole file (PDF) ↗</a>` : ""}</div>`;
      const imgs = p.areas.map((a) => `<a href="${esc(a.src)}" target="_blank" rel="noopener" title="Open larger"><img class="st-img" loading="lazy" src="${esc(a.src)}" width="${a.w}" height="${a.h}" alt="${esc((r.num ? "Article " + r.num : "Opening") + " of " + r.en + ", page " + a.page + " of the published file (image)")}"></a>`).join("");
      const body = `${p.how === "runs-on" ? `<div class="st-why">The next article's number isn't in this file, so more than this article may be shown.</div>` : ""}<div class="st-imgs">${imgs}</div>
        <div class="st-src">Source: <a href="${esc(p.doc.url)}#page=${p.areas[0].page}" target="_blank" rel="noopener">${esc(p.doc.label)} (PDF, page ${p.areas[0].page}) ↗</a>${p.doc.page_url ? ` · <a href="${esc(p.doc.page_url)}" target="_blank" rel="noopener">its page ↗</a>` : ""} · an image of the published page, not retyped · downloaded ${esc(p.doc.fetched_at)}</div>`;
      return p.lang === "ne" && r.parts.length > 1 ? `<details class="st-ne"><summary>Nepali translation · नेपाली अनुवाद</summary>${head}${body}</details>` : head + body;
    }).join("");
    return `<div class="st-head"><span class="st-label">${r.kind === "declaration" ? "Declaration" : "International treaty"}</span> ${esc(r.en)}${r.num ? ", Article " + r.num : ""}<div class="st-en">${esc(r.name)}${r.num ? " · " + sec : ""}</div></div>
      ${nepalHtml(r)}
      ${r.problem ? `<div class="st-na"><b>Official text: information unavailable</b><div class="st-why">The judgement's citation doesn't match this instrument: ${esc(r.problem)}.</div></div>` : ""}
      ${r.sub && r.num ? `<div class="st-why">The judgement cites ${sec}${NE(esc(r.sub))}; the whole article is shown.</div>` : ""}${parts}`;
  }
  function statuteHtml(r) {
    if (r.status === "treaty") return treatyHtml(r);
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
      if (r && r.status === "treaty") { box.innerHTML = html; return; }   // no प्रस्तावना and प्रारम्भिक chapter of its own
      const pre = box.querySelector('[data-part="pre"]'), pl = box.querySelector('[data-part="prelim"]');
      if (!pre) { box.innerHTML = html; return; }
      pre.innerHTML = html;
      if (pl) pl.innerHTML = r ? statuteHtml(r.prelim || { status: "unavailable" }) : html;
    };
    // a treaty's card says when it is filled, so that something else on the page can add to it: whatever is put in
    // "wait" is given a moment before the card is placed beside its word
    const show = async (r) => {
      fill(statuteHtml(r), r);
      if (r.status !== "treaty") return;
      const wait = [];
      box.dispatchEvent(new CustomEvent("najirkosh:lawtext", { bubbles: true, detail: { r, wait } }));
      if (wait.length) await Promise.race([Promise.allSettled(wait), new Promise((ok) => setTimeout(ok, 1500))]);
    };
    if (LOCKED) { fill(lockedHtml(act != null ? "Official text of this act" : "Official text of this section"), { prelim: null }); box.querySelectorAll('[data-part="prelim"]').forEach((p) => { p.innerHTML = lockedHtml("Official text of the preliminary chapter"); }); return; }
    if (ST_CACHE.has(url)) { await show(ST_CACHE.get(url)); return; }
    fill(`<div class="st-why">Looking for the official text…</div>`);
    try {
      const r = await fetch(url).then((x) => x.json());
      if (!r.downloading) ST_CACHE.set(url, r);
      if (box.isConnected) await show(r);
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
    const lawsHint = d.querySelector('.tabpane[data-pane="laws"] .hint:not(.lawnote)');
    if (lawsHint && !lawsHint.dataset.st) {
      lawsHint.dataset.st = "1";
      lawsHint.insertAdjacentText("beforeend", " A section also shows its official text from lawcommission.gov.np (or, for a law it lacks, another government site, named with the text).");
    }
  }

  // ------------------------------------------------------------------ hover card for a law or section linked in the panel's text
  // the same card as the reading page's (static/reader.js lawCards); only the map passes selCase, so only there is it set up
  if (core.selCase && matchMedia("(hover: hover)").matches) {
    const LINK = "#detail .ft-law[data-law]";
    let card = null, cur = null, showT = 0, hideT = 0;
    const drop = () => { clearTimeout(showT); clearTimeout(hideT); if (card) card.remove(); card = null; cur = null; };
    const later = () => { clearTimeout(showT); clearTimeout(hideT); hideT = setTimeout(drop, 180); };
    const place = (el) => {
      const r = el.getBoundingClientRect(), w = card.offsetWidth, h = card.offsetHeight;
      const y = r.bottom + 8 + h < innerHeight ? r.bottom + 8 : r.top - h - 8;
      card.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
      card.style.top = Math.max(8, y) + "px";
      if (y < 8) card.style.left = Math.max(8, r.left - w - 12) + "px";      // no room under or over it: beside it
    };
    document.addEventListener("mouseover", (e) => {
      const el = e.target.closest && e.target.closest(LINK);
      if (!el || (el.dataset.law === "prov" && !el.dataset.v.includes(" — "))) return;
      clearTimeout(hideT);
      if (el === cur) return;
      cur = el; clearTimeout(showT);
      showT = setTimeout(async () => {
        if (cur !== el || !el.isConnected) return;
        if (card) card.remove();
        const c = card = document.createElement("div"), act = el.dataset.law === "act";
        c.className = "lawcard"; c.setAttribute("role", "tooltip");
        c.innerHTML = `<p class="lc-name">${esc(NE(el.title || el.dataset.v))}</p>
          <section class="statute" ${act ? `data-act="${esc(el.dataset.v)}"` : `data-prov="${esc(el.dataset.v)}" data-cid="${core.selCase() || ""}"${el.dataset.guess ? ` data-guess="${esc(el.dataset.guess)}"` : ""}`}></section>
          <p class="lc-hint">Click the ${act ? "law" : "section"} for more, with the judgements citing it.</p>`;
        document.body.append(c);
        place(el);
        c.addEventListener("mouseenter", () => clearTimeout(hideT));
        c.addEventListener("mouseleave", later);
        await loadStatute(c.querySelector(".statute"));
        if (card === c) place(el);
      }, 380);
    });
    document.addEventListener("mouseout", (e) => {
      const el = e.target.closest && e.target.closest(LINK);
      if (el && !el.contains(e.relatedTarget) && !(card && card.contains(e.relatedTarget))) later();
    });
    document.addEventListener("click", (e) => { if (cur && !(card && card.contains(e.target))) drop(); }, true);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") drop(); });
    document.addEventListener("scroll", (e) => { if (card && !card.contains(e.target)) drop(); }, { capture: true, passive: true });
  }

  // ------------------------------------------------------------------ a hint under a search for a law
  // "मुलुकी अपराध संहिता", "muluki ain", "संविधान धारा १६": offer the official text of that act (or section) when
  // NajirKosh has its file. Signed out on the hosted site, the hint is a reason to create a free account.
  const LAW_WORD = /ऐन|संहिता|संविधान|नियमावली|नियम|अध्यादेश|महासन्धि|प्रतिज्ञापत्र|घोषणापत्र|बडापत्र/;
  function actFor(text) {
    const named = core.lawTest(text);      // (the Civil Code is not the Civil Procedure Code: static/app.js)
    const hit = core.actCounts().find(([a]) => named(a));
    return hit ? hit[0] : null;
  }
  document.addEventListener("najirkosh:searched", async (e) => {
    const { q, r, prov, act: part, seq, box, current } = e.detail;
    const text = (r && r.converted ? r.converted.to : q).trim();
    const act = part && !prov ? part : prov ? prov.split(" — ")[0] : LAW_WORD.test(text) ? actFor(text) : null;
    if (!act) return;
    const d = await fetch("/api/statute/has?act=" + encodeURIComponent(act)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    if (!d || !d.found || current() !== seq || !box.isConnected) return;
    const pub = d.treaty ? "as the United Nations and the Law Commission publish it" : "as the Nepal Law Commission publishes it";
    const what = prov ? `${esc(core.NE(prov.replace(" — ", " ")))}` : esc(act);
    const hints = box.querySelector(".lawhints") || box.appendChild(Object.assign(document.createElement("div"), { className: "lawhints" }));
    hints.insertAdjacentHTML("afterbegin", `<div class="searchtip lawhint" data-hint="statute"><span class="lh-tag">Official text</span> ` + (LOCKED
      ? `Read ${what} ${pub}, beside the judgements. Free with an account: <a href="/signup?next=${encodeURIComponent(here())}">create a free account</a> or <a href="/login?next=${encodeURIComponent(here())}">sign in</a>.`
      : `${what}, ${pub}. <button class="linkbtn" type="button">Read it</button>`) + `</div>`);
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
