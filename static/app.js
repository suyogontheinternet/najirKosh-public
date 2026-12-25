/* NajirKosh front-end: key precedents at a glance, drill-down, entity pages, focus graphs. */
(() => {
  const $ = (id) => document.getElementById(id);
  const NE = (s) => String(s ?? "").replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
  const ASCII = (s) => String(s ?? "").replace(/[०-९]/g, (d) => "०१२३४५६७८९".indexOf(d));
  const FONT = '"Noto Sans Devanagari", "Nirmala UI", "Mangal", sans-serif';
  let LZ = 1;   // graph-label size factor from the text-size control (capped)
  const DISPLAY = '"Mukta", "Nirmala UI", "Inter Tight", sans-serif';
  const MONO = '"IBM Plex Mono", "Cascadia Mono", Consolas, monospace';
  const PALETTE = [];   // filled from the theme in readTheme()
  // node colours per theme (hue order = the original colour code: blue, red, green, violet, orange, cyan, pink,
  // lime, brown, slate, yellow, green, red, blue)
  const NODE_COLOURS = {
    paper: {
      topics: ["#3D5F8F", "#A64B3C", "#5D7A3A", "#7A4F7E", "#B0632A", "#2F7473", "#A85A78", "#76782A", "#7E6250", "#5E6E78", "#9A741C", "#4E7F5C", "#8E3B3B", "#4A78A8"],
      judge: "#9A7420", act: "#2F7378", prov: "#3E64A0", inst: "#7E4E86", prin: "#5D7A3A",
      gold: "#A0701A", extKey: "#5E6672", ext: "#7A8390", citer: "#7C8794",
      fam: { pub: "#2B5C9E", land: "#1F7A66", fam: "#3A86B8", com: "#A8528F", vio: "#9E3A1A", fin: "#B07F12", none: "#8A8378" },
    },
    ink: {
      topics: ["#7FA3D1", "#D88A7C", "#9DBB7E", "#B996BE", "#DFA06A", "#7DBDBA", "#D69AB2", "#C2C27A", "#B89A84", "#9AAAB3", "#D9B86A", "#8DBF9C", "#CF7F7F", "#8DB5DC"],
      judge: "#D9B86A", act: "#7DBDBA", prov: "#8DB5DC", inst: "#B996BE", prin: "#9DBB7E",
      gold: "#E0B45A", extKey: "#B5BDC8", ext: "#9AA3AE", citer: "#7C8796",
      fam: { pub: "#7FA8E0", land: "#5CC0A6", fam: "#9AD2F2", com: "#D493C4", vio: "#F08A62", fin: "#E6BE55", none: "#7D776E" },
    },
  };
  // Case families: the 45 case types grouped into six fixed colours (cool = civil / public law, warm = crimes),
  // the same in every view and in both themes, and checked to stay apart for red-green and blue-yellow colour-blindness.
  // To move a case type to another family, change its line below (keyed by the English half of the label).
  const FAMILIES = [
    { k: "pub", en: "Public law & writs", ne: "सार्वजनिक कानून / रिट" },
    { k: "land", en: "Land & property", ne: "जग्गा / सम्पत्ति" },
    { k: "fam", en: "Family & succession", ne: "अंश / परिवार" },
    { k: "com", en: "Contract, debt & business", ne: "करार / लेनदेन" },
    { k: "vio", en: "Violent & personal crime", ne: "ज्यान / शरीर विरुद्ध" },
    { k: "fin", en: "Financial & other crime", ne: "जालसाजी / भ्रष्टाचार" },
  ];
  const CAT_FAMILY = {
    pub: ["Certiorari", "Mandamus", "Habeas corpus", "Prohibition", "Quo warranto", "Contempt", "Fundamental rights", "Citizenship",
          "Elections", "Service & employment", "Tax & revenue", "Environment"],
    land: ["Land & property"],
    fam: ["Partition", "Inheritance", "Divorce"],
    com: ["Lending & debt", "Contract", "Company & commercial"],
    vio: ["Murder", "Attempted murder", "Rape", "Robbery", "Assault", "Looting (lutpit)", "Kidnapping", "Human trafficking",
          "Vehicle accident", "Arms & explosives", "Coercion (karkap)", "Marriage offences", "Domestic violence"],
    fin: ["Forgery", "Corruption", "Narcotics", "Theft", "Fraud", "Banking offence", "Money laundering", "Forest & wildlife",
          "Defamation", "Religious defilement", "Public offence", "Cyber crime"],
  };
  const FAM_OF = new Map(Object.entries(CAT_FAMILY).flatMap(([f, cs]) => cs.map((c) => [c, f])));
  const famOf = (cat) => (cat ? FAM_OF.get(cat.split(" / ").slice(1).join(" / ")) || "pub" : "(none)");
  const FAM_LABEL = new Map(FAMILIES.map((f) => [f.k, f]));
  const isCatUnc = (c) => !!(c.categories.length && (c.cat_unc || c.category_basis === "headnote" || c.category_basis === "subject-unclear"));
  const ENT = {       // entity node styles
    judge: { color: "#e6c07b", shape: "diamond", label: "Judge", ne: "न्यायाधीश" },
    act: { color: "#56b6c2", shape: "square", label: "Act", ne: "ऐन" },
    prov: { color: "#61afef", shape: "square", label: "Section", ne: "दफा" },
    inst: { color: "#c678dd", shape: "triangle", label: "Institution", ne: "संस्था" },
    prin: { color: "#98c379", shape: "diamond", label: "Principle", ne: "सिद्धान्त" },
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // the decision number (नि.नं.) is always shown as the same highlighted badge
  // a ruling that a later full or larger bench overruled or disagreed with says so beside its number (nkp/laterbench.py)
  const laterMark = (dn) => { const m = (window.NK_LATER || {})[dn]; return m ? `<span class="lbm lbm-${m.s}" title="${esc(NE(m.t))}">${esc(m.w)}</span>` : ""; };
  // a ruling whose headnote names a law since replaced: a grey mark, unlike the red one (nkp/oldlaws.py)
  const oldMark = (dn) => { const o = window.NK_OLD, m = o && o.t[o.of[dn]]; return m ? `<span class="lbm lbm-old" title="${esc(NE(m[1]))}">${esc(m[0])}</span>` : ""; };
  const nn = (dn, cls = "") => (dn ? `<span class="nn ${cls}">नि.नं. ${NE(dn)}</span>${laterMark(dn)}${oldMark(dn)}` : "");
  const trunc = (s, n) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s || "");
  const id = (x) => (typeof x === "object" ? x.id : x);
  const instNames = (c) => c.institutions.map((i) => i.name);
  const actOf = (p) => p.split(" — ")[0];
  // a constitution worked out from a bare "संविधान" / "नेपालको संविधान" (nkp/constitution.py): say so, with the
  // original wording and the reason, so it is never mistaken for what the judgement itself wrote
  function constMark(c, a) {
    const n = (c.const_notes || {})[a];
    if (!n) return "";
    const wrote = (n.wrote || []).map((w) => `“${w}”`).join(", ");
    const tip = n.basis === "uncertain"
      ? `The judgement writes ${wrote} and it is unclear which constitution it means: ${(n.why || []).join("; ")}`
      : `The judgement writes ${wrote}${n.explicit ? " in places (and names this constitution elsewhere)" : ""}; read as this one because: ${(n.why || []).join("; ")}`;
    const label = n.basis === "uncertain" ? "uncertain" : n.explicit ? "named + inferred" : "inferred";
    return ` <span class="cmark ${n.basis === "uncertain" ? "unc" : ""}" title="${esc(tip)}">${label}</span>${n.explicit ? "" : `<div class="cwrote">as written: ${esc(wrote)}</div>`}`;
  }
  // a law the judgement names without its year: the version was picked by the decision date (nkp/lawfind.py)
  function yearMark(c, a) {
    const n = (c.act_notes || {})[a];
    if (!n) return "";
    if (n.uncertain) return ` <span class="cmark unc" title="${esc("Uncertain: " + n.uncertain + ".")}">uncertain</span>`;      // tools/match_act_links.py
    const vs = (n.versions || []).map(NE).join(", ");
    const tip = `The judgement writes “${n.wrote}” without a year; read as ${n.why}.${vs ? ` Known versions: ${vs}.` : ""}`;
    return ` <span class="cmark" title="${esc(tip)}">year inferred</span>`;   // the wording shows under it ("as written here")
  }
  // case-type label guessed only from a word in the headnotes (nkp/extract.py categorize): never shown as settled
  const catUnc = (c) => {
    if (!isCatUnc(c)) return "";
    const bare = c.cat_unc === 2 || c.category_basis === "subject-unclear";
    const tip = bare
      ? "The मुद्दा line says only the broad matter; it doesn't say whether this is murder, attempted murder or accidental killing"
      : "The मुद्दा line doesn't name the matter; this label is only guessed from a word in the headnotes and may be wrong";
    return ` <span class="cmark unc" title="${tip}">uncertain</span>`;
  };
  // known problems with the record itself (nkp/flags.py): said plainly on the case, nothing is altered or hidden
  function recordNotes(c) {
    const f = c.flags || {};
    const links = (l) => l.map((x) => `<span class="clickable" data-case="${x.id}">नि.नं. ${NE(x.no || "?")} (page ${x.id})</span>`).join(", ");
    const rows = [
      ["text_belongs_to", (l) => `<b>This may be the wrong judgement.</b> The text under this number is the same as ${links(l)}, whose number is printed at the top of it. nkp.gov.np shows it this way.`],
      ["text_unclear", (l) => `<b>Uncertain:</b> the text is identical to ${links(l)}, and it does not show which number it belongs to.`],
      ["text_repeated_at", (l) => `The same text also appears under ${links(l)}. The number printed in the text is this one.`],
      ["copy_of", (l) => `This decision is stored twice on nkp.gov.np. The other copy is ${links(l)}.`],
      ["has_copy", (l) => `This decision is stored twice on nkp.gov.np. The other copy is ${links(l)}.`],
      ["shared_no", (l) => `Another decision carries this same number: ${links(l)}. Check the parties and date before citing.`],
    ];
    return rows.filter(([k]) => f[k]).map(([k, say]) => `<p class="cnote">${say(f[k])}</p>`).join("");
  }
  // a later full, special or larger bench on the same question (nkp/laterbench.py): the statement, the later case, and
  // that judgement's own sentence where it overrules or disagrees
  function laterBench(c) {
    const l = c.later_bench || [];
    if (!l.length) return "";
    return `<ul class="laterbench">${l.map((x) => {
      const t = byId.get(x.id);
      return `<li class="lb-${x.say}"><b>${esc(x.en)}</b>${x.unsure ? ` <span class="cmark unc" title="${esc(x.note)}">uncertain</span>` : ""}
        <div class="lb-case">${nn(x.no)}<span class="clickable" data-case="${x.id}">${esc(t ? trunc(t.subject, 60) : "Open it")}</span> <span class="lb-date">${NE(x.date || "")} · ${esc(x.bench || "")}</span></div>
        ${x.quote ? `<blockquote lang="ne">${esc(x.quote)} <a href="${esc(x.spot)}" target="_blank" rel="noopener">read it there ↗</a></blockquote>` : ""}
        ${x.note ? `<div class="hint">${esc(x.note)}</div>` : ""}</li>`;
    }).join("")}</ul>`;
  }
  // the laws its headnote names that were replaced since (nkp/oldlaws.py); a new law's name opens its official text
  const newLaws = (r) => r.by.map((b) => `<span class="clickable" data-ent="act" data-v="${esc(b.v)}" title="Open its official text">${esc(b.t)}</span>`).join(", ");
  const uncMark = (r) => (r.sure ? "" : ` <span class="cmark unc" title="${esc(NE(r.tip))}">uncertain</span>`);
  function oldNote(c) {
    const l = c.old_note || [];
    if (!l.length) return "";
    return `<div class="oldnote"><p>The headnote names ${l.length > 1 ? "laws that have" : "a law that has"} since been replaced. Check whether the rule is still the same.</p>
      <ul>${l.map((r) => `<li title="${esc(NE(r.tip))}"><b>${esc(r.law)}</b>, ${esc(r.en)} ${newLaws(r)}${uncMark(r)}</li>`).join("")}</ul></div>`;
  }
  const oldMarkLaw = (c, a) => { const r = (c.old_laws || {})[a]; return r ? `<span class="oldby" title="${esc(NE(r.tip))}">${esc(r.en)} ${newLaws(r)}${uncMark(r)}</span>` : ""; };
  // how each later judgement used this ruling (nkp/goodlaw.py): a count, and a label that opens the sentence
  function usedSum(c, all) {
    if (!c.used) return "";
    const left = all - Object.keys(c.used.of).length;
    return `<p class="usedsum">Used by ${NE(all)} later judgement${all === 1 ? "" : "s"}: ${c.used.sum.map(([k, en, n]) => `<span class="us-${k}">${esc(en)} <b>${NE(n)}</b></span>`).join(", ")}${left > 0 ? `, scanned and not read <b>${NE(left)}</b>` : ""}.</p>
      <div class="hint">Labels are made by a program from the wording. Click one to read the sentence.</div>`;
  }
  const usedTag = (c, i) => { const u = c.used && c.used.of[i]; return u ? `<button type="button" class="usedtag us-${u[0]}" data-used="${c.decision_no}/${i}" title="${esc(u[2])}">${esc(u[1])}</button>` : ""; };
  async function openUsed(b) {
    const li = b.closest("li"), was = li.querySelector(".usedtext");
    if (was) { was.remove(); b.setAttribute("aria-expanded", "false"); return; }
    const box = document.createElement("div"); box.className = "usedtext"; box.textContent = "Loading…"; li.append(box);
    b.setAttribute("aria-expanded", "true");
    try {
      const r = await fetch("/api/used/" + b.dataset.used).then((x) => { if (!x.ok) throw 0; return x.json(); });
      box.innerHTML = `<blockquote lang="ne">${r.html}</blockquote>${r.not_verbatim ? `<div class="hint">From the app's cleaned copy, not the exact nkp.gov.np wording.</div>` : ""}<a href="${esc(r.path)}" target="_blank" rel="noopener">read it there ↗</a>`;
    } catch (e) { box.textContent = "The sentence couldn't be loaded."; }
  }
  // the other way round, on the later judgement: the rulings it overruled or disagreed with
  function overrulesList(c) {
    const l = c.overrules || [];
    if (!l.length) return "";
    return `<ul class="laterbench over">${l.map((x) => {
      const t = byId.get(x.id);
      return `<li><b>${esc(x.en)}</b>
        <div class="lb-case"><span class="nn">नि.नं. ${NE(x.no)}</span><span class="clickable" data-case="${x.id}">${esc(t ? trunc(t.subject, 60) : "Open it")}</span> <span class="lb-date">${NE(x.date || "")}</span>${x.spot ? ` <a href="${esc(x.spot)}" target="_blank" rel="noopener">read where ↗</a>` : ""}</div></li>`;
    }).join("")}</ul>`;
  }
  // one "case type": nkp.gov.np's own मुद्दाको किसिम, then the route to this court read from the judgement
  // (पुनरावेदन, मुद्दा दोहोर्‍याई, साधक ...), left out when it only repeats the type ("रिट · रिट").
  // Same rule as case_kind() in nkp/tags.py, which the tag row's links use.
  const procNe = (c) => (c.procedure || "").split(" / ")[0];
  const kindOf = (c) => {
    const t = c.site_case_type, p = procNe(c);
    return !t ? p || null : !p || p === t ? t : `${t} · ${p}`;
  };
  const PROC_TIP = "Read from the judgement's opening paragraph or its case-number code, not nkp.gov.np's own label";
  const unclear = (why) => ` <span class="cmark unc" title="${why}">uncertain</span>`;
  // the bench type in nkp.gov.np's own words ("संयुक्त इजलास"); bench_type is "site words / English gloss"
  const benchNe = (c) => (c.bench_type ? c.bench_type.split(" / ")[0] : c.bench_en || "");
  const benchUnc = (c) => ((c.bench_unc || (c.flags || {}).bench)
    ? unclear(`nkp.gov.np lists this under ${benchNe(c)}, but the judgement itself says ${c.bench || "something else"}${c.judges && c.judges.length ? ` and names ${c.judges.length} judge(s)` : ""}`) : "");
  const dateUnc = (c) => {
    const d = (c.flags || {}).date;
    return !d ? "" : unclear(d === "impossible" ? "As written on nkp.gov.np, but this is not a possible date"
      : "As written on nkp.gov.np, but it is later than the year this decision was published");
  };
  const volUnc = (c) => ((c.flags || {}).volume ? unclear("As recorded from nkp.gov.np, but this is not a possible volume number") : "");
  // a section that says what a case is about: not a generic act's, nor the procedure rules of अदालती बन्दोबस्त (अ.बं.)
  const tellingLaw = (p) => p.includes("महल") ? !p.includes("अदालती बन्दोबस्तको महल") : !GENERIC_ACTS.some((g) => p.startsWith(g));
  const GENERIC_ACTS = ["न्याय प्रशासन ऐन", "सर्वोच्च अदालत नियमावली", "प्रमाण ऐन", "मुलुकी ऐन", "सरकारी मुद्दासम्बन्धी ऐन",
                        "पुनरावेदन अदालत नियमावली", "मुलुकी फौजदारी कार्यविधि संहिता", "मुलुकी देवानी कार्यविधि संहिता",
                        "केही नेपाल कानूनलाई", "नेपाल कानून व्याख्यासम्बन्धी ऐन"];

  let CASES = [], byId = new Map(), byDec = new Map(), citedBy = new Map(), citeAll = new Map(), extRef = new Map();
  let maxPub = 0;
  let searchIds = null, searchTerms = [], searchLabel = "", colorMap = new Map(), selected = null, hoverNode = null;
  let highlight = new Set(), pendingFit = true, focusCases = 0;
  let mode = "top";               // "top" | "all" | "focus"
  let focus = null;               // {type, key}
  const history = [];
  let BUL = {};                   // summaries from the Supreme Court Bulletin (static/bulletins.js)
  let TOOLS = {};                 // the same, from a second add-on script (window.najirKoshTools)
  let EXT = {};                   // hooks an add-on script provides (see "add-ons" near the end of this file)
  let LAWS = {};                  // the same for the official statute text (static/statutes.js)
  let landing = false;            // the page is opening on a search handed over in its address (?q=, ?pick=)
  let restoring = location.hash.length > 1, panelPage = null;                  // the address keeps your place
                                                                               // (not rewritten until it is restored)

  // ------------------------------------------------------------------ filters
  const FILTERS = {
    type: { el: "f-type", label: "Case type", get: (c) => [c.site_case_type, kindOf(c)] },
    cat: { el: "f-cat", label: "Category", get: (c) => c.categories },
    bench: { el: "f-bench", label: "Bench", get: (c) => c.bench_type || c.bench_en },
    out: { el: "f-out", label: "Outcome", get: (c) => c.site_outcome },
    judge: { el: "f-judge", label: "Judge", get: (c) => c.judges },
    act: { el: "f-act", label: "Act", get: (c) => c.acts },
    inst: { el: "f-inst", label: "Institution", get: instNames },
    prin: { el: "f-prin", label: "Principle", get: (c) => c.principle_tags },
    tag: { el: "f-tag", label: "About", get: (c) => (c.about || []).filter((t) => t.f === "tag").map((t) => t.v) },
  };

  // ------------------------------------------------------------------ gravity factors
  // grouping by principle: the doctrine tags (only ~25 % of cases have one) plus the legal-issue tags of the
  // case-tag row (निजी आर्जन, अंश चलन ...), so most cases on a topic have something to group by
  const prinIssues = (c) => [...new Set(c.principle_tags.concat((c.about || []).filter((t) => t.t === "issue").map((t) => t.v)))];
  const GFACTORS = [
    // Category and Principle first; grouping by citations was dropped (2026-12-07): the red arrows already show them
    ["cat", "Category · विषय", (c) => c.categories],
    ["prin", "Principle/Issue · सिद्धान्त/मुद्दा", prinIssues],
    ["type", "Case type · किसिम", kindOf],
    ["bench", "Bench · इजलास", (c) => c.bench_type || c.bench_en],
    ["out", "Outcome · फैसला", (c) => c.site_outcome],
    ["judge", "Judge · न्यायाधीश", (c) => c.judges],
    ["act", "Act · ऐन", (c) => c.acts],
    ["prov", "Section · दफा", (c) => c.provisions],
    ["inst", "Institution · संस्था", instNames],
    ["year", "Decision year · साल", (c) => (c.decision_date_bs ? c.decision_date_bs.slice(0, 4) : null)],
  ];
  const GF = Object.fromEntries(GFACTORS.map(([k, label, get]) => [k, { label, get }]));
  const G = { picked: new Set(), weight: 1, pull: 1, centres: [], maxW: 1, calm: 0, ease: 1, fading: [], fadeT: 0 };
  try {
    const saved = JSON.parse(localStorage.getItem("nkp-gravity") || "{}");
    // the picked factors are not brought back: every visit starts ungrouped (a ?g= link still groups);
    // the strength sliders are kept
    if (saved.weight != null) G.weight = +saved.weight;
    if (saved.pull != null) G.pull = +saved.pull;
  } catch (e) { /* ignore */ }
  const qs = new URLSearchParams(location.search);
  // arriving from the welcome page (/?…from=home): a short hint instead of the full tour; the marker leaves the address
  const fromHome = qs.get("from") === "home";
  if (qs.has("from")) { const u = new URL(location.href); u.searchParams.delete("from"); window.history.replaceState(window.history.state, "", u.pathname + u.search + u.hash); }
  if (qs.has("g")) G.picked = new Set(qs.get("g").split(",").filter((k) => GF[k]));
  if (qs.has("w")) G.weight = +qs.get("w");
  if (qs.has("p")) G.pull = +qs.get("p");
  const saveGravity = () => localStorage.setItem("nkp-gravity", JSON.stringify({ picked: [...G.picked], weight: G.weight, pull: G.pull }));

  // ------------------------------------------------------------------ load
  // 1) the first screen only: counts, starter topics, key precedents and the small graph
  let fullReady = false, resolveFull;
  const FULL = new Promise((r) => { resolveFull = r; });
  const needsFull = qs.has("q") || qs.has("view") || qs.has("g") || qs.has("pick");
  // the server may still be starting (or rebuilding its caches) when the page loads: keep trying instead of
  // leaving a half-empty page that only a refresh fixes
  const getJSON = (url, tries = 40) => fetch(url).then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .catch((e) => { if (tries <= 0) throw e; return new Promise((res) => setTimeout(res, 1500)).then(() => getJSON(url, tries - 1)); });
  // arriving with a search (html.arriving, set in index.html before the first frame): the start screen is never
  // drawn, so nothing flashes before the results; arrived() fades the results in once they are on the map
  // (data-arrive: "q" a search, "hash" a saved place, "plain" the start map)
  const ARRIVE = document.documentElement.dataset.arrive || "", ARRIVING = ARRIVE === "q" || ARRIVE === "hash";
  function arrived() {
    if (!document.documentElement.classList.contains("arriving")) return;
    // two frames: the graph has drawn its first frame before it fades in
    requestAnimationFrame(() => requestAnimationFrame(() => {
      document.documentElement.classList.remove("arriving");
      $("searching").querySelector("span").textContent = "खोज्दै …";   // the label later searches use
    }));
  }
  getJSON("/api/bootstrap").then((boot) => {
    if (fullReady) return;                  // the full index won the race
    if (ARRIVING) {                          // only the counts: the search's own results come next
      $("count").textContent = Number(boot.count).toLocaleString("en-IN");
      renderStarters(boot.starters.cats, boot.starters.acts);
      return;
    }
    if (location.hash.length > 1) $("searchinfo").textContent = "returning to where you were…";
    setCases(boot.cases);
    for (const [dn, n] of Object.entries(boot.cite_all)) citeAll.set(+dn, n);
    maxPub = boot.max_pub;
    $("count").textContent = Number(boot.count).toLocaleString("en-IN");
    renderStarters(boot.starters.cats, boot.starters.acts);
    const ranked = boot.ranked.map((x) => ({ ...x, c: x.case_id ? byId.get(x.case_id) : null, key: x.case_id || "x:" + x.dn }));
    renderKeyList(ranked, 15);
    buildColors(CASES);
    const data = dataTop([], ranked, 15);
    computeGravity(data.nodes);
    Graph.graphData(data); computeConn(); applyForces();
    commonSubjects = sameTitles(data.nodes);
    fitSince = Date.now(); setTimeout(autoFit, 1100); setTimeout(autoFit, 2600);
    $("viewtitle").innerHTML = `Showing the <b>top 15 precedents</b> across all ${NE(boot.count)} downloaded judgements`;
    $("legend").innerHTML = legendHTML();
    arrived();   // the start map is drawn: fade it in
  }).catch(() => {});
  // a search handed over from the welcome page (/search?q=...) is sent at once, alongside the case index, instead
  // of waiting ~2 s for the index first
  const PREFETCH = qs.has("q") && location.hash.length <= 1 && !/^\s*$/.test(qs.get("q")) ? { q: qs.get("q").trim(), p: null } : null;
  if (PREFETCH) PREFETCH.p = fetch("/api/search?q=" + encodeURIComponent(PREFETCH.q)).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  // phones only: a quick answer while the whole index (~4 MB) is still on its way. Grey placeholder rows at once,
  // then the search's first matches (a few rows from /api/quick); the usual ranked list replaces them once the
  // index is in. A row tapped meanwhile opens as soon as it can. (Desktop never gets any of this.)
  const PHONE0 = matchMedia("(max-width: 760px), (max-height: 500px) and (max-width: 1000px)").matches;
  let quickPending = null;
  const quickOn = () => !fullReady && $("keylist").dataset.quick === "1";
  if (PHONE0 && ARRIVING) {
    $("keylist").dataset.quick = "1";
    $("keytitle").textContent = "Loading…";
    $("keylist").innerHTML = Array.from({ length: 6 }, () => `<li class="skel" aria-hidden="true"><i></i><i></i><i></i></li>`).join("");
    if (PREFETCH) PREFETCH.p.then(async (r) => {
      if (!r || !r.ids || !r.ids.length || !quickOn()) return;
      // the matches most often cited by other judgements first (the full list then ranks them as usual)
      const pool = (r.results && r.results.length ? r.results.map((x) => x.id) : r.ids).slice(0, 300);
      const rows = await fetch("/api/quick?top=10&ids=" + pool.join(",")).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      if (!rows || !rows.length || !quickOn()) return;
      const one = r.number && rows.length === 1 ? rows[0] : null;
      $("keytitle").textContent = one ? (r.casenum ? trunc(PREFETCH.q, 40) : `नि.नं. ${NE(one.decision_no)}`) : `Leading matches for “${trunc(PREFETCH.q, 40)}”`;
      $("keylist").innerHTML = rows.map((c) => `
        <li class="quick${one ? " one" : ""}" data-key="${c.id}" tabindex="0">
          <div class="kt">${pageLinked(c, `${nn(c.decision_no)} ${esc(one ? c.subject : trunc(c.subject, 60))}`)}</div>
          <div class="kr">${nkpRef(c)}${c.decision_date_bs && !c.sc ? ` · ${NE(c.decision_date_bs.slice(0, 4))}` : ""}</div>
          ${c.party_line ? `<div class="kparty">${esc(c.party_line)}</div>` : ""}
          ${c.key_principle ? `<div class="kp${one ? " open" : ""}">${esc(c.key_principle)}</div>` : ""}
          ${one && c.decision_no ? `<a class="btn small qread" href="/case/${c.decision_no}">Read the full judgement ↗</a>` : ""}
        </li>`).join("") +
        `<li class="qnote" aria-live="polite">${one ? "Opening the case with its judges, laws and citations…" : "Ranking them by how often they are cited…"}</li>`;
      for (const li of $("keylist").querySelectorAll("li.quick")) {
        li.onclick = (e) => {
          if (e.target.closest(".qread") || toNewTab(e, li)) return;
          quickPending = +li.dataset.key;
          li.classList.add("opening");
          $("keylist").querySelector(".qnote").textContent = "Opening it as soon as the case index is in…";
        };
        li.onkeydown = (e) => { if (e.key === "Enter") li.click(); };
      }
    });
  }
  function quickOpen() {   // the index is in: no placeholder may stay behind, and a quick row tapped meanwhile opens now
    if (PHONE0 && $("keylist").querySelector(".skel, .quick, .qnote")) refresh();
    delete $("keylist").dataset.quick;
    const id = quickPending; quickPending = null;
    if (id && byId.has(id) && !(selected && selected === id)) focusCase(id);
  }
  // 2) the lean index of every case, for search, filters, gravity and entity pages
  // (the index is large: let the page paint its first frame before working through it)
  const painted = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
  getJSON("/api/cases").then((data) => painted().then(() => data)).then((data) => {
    fullReady = true;
    setCases(data);
    buildControls();
    if (qs.has("view")) { $("topn").value = qs.get("view"); mode = qs.get("view") === "all" ? "all" : "top"; }
    resolveFull();
    restoring = location.hash.length > 1;       // (Back meanwhile may have left the address without one)
    if (restoring) Promise.resolve(restoreHash()).finally(() => { arrived(); quickOpen(); });   // a bookmarked or refreshed page: back to that place
    else if (qs.has("q")) { $("q").value = qs.get("q"); landing = true;   // a search that drew nothing (no results, or no answer) still leaves the usual start map, not an empty one
      doSearch().then(() => { if (ARRIVING && !Graph.graphData().nodes.length) refresh(); }).finally(() => { landing = false; arrived(); quickOpen(); }); }
    else if (qs.has("pick") && qs.get("v")) {         // a suggestion picked on the welcome page: the same as a click here
      const u = new URL(location.href); u.searchParams.delete("pick"); u.searchParams.delete("v");
      window.history.replaceState(window.history.state, "", u.pathname + u.search + u.hash);
      landing = true; refresh(); Promise.resolve(pickChip(qs.get("pick"), qs.get("v"))).finally(() => { landing = false; arrived(); quickOpen(); });
    } else { refresh(); arrived(); quickOpen(); }
  }).catch(arrived);

  function setCases(data) {
    CASES = data; byId = new Map(); byDec = new Map(); citedBy = new Map(); citeAll = new Map(); extRef = new Map();
    for (const c of CASES) { byId.set(c.id, c); if (c.decision_no) byDec.set(c.decision_no, c); }
    maxPub = Math.max(...CASES.map((c) => c.pub_order || 0));
    for (const c of CASES) for (const k of c.cited) {
      citeAll.set(k.decision_no, (citeAll.get(k.decision_no) || 0) + 1);
      if (!extRef.has(k.decision_no) || (!extRef.get(k.decision_no).year && k.year)) extRef.set(k.decision_no, k);
      const t = byDec.get(k.decision_no);
      if (t) { if (!citedBy.has(t.id)) citedBy.set(t.id, []); citedBy.get(t.id).push(c.id); }
    }
    $("count").textContent = CASES.length.toLocaleString("en-IN");
    $("count").title = `${CASES.length} judgements downloaded`;
  }

  function counts(getter, list = CASES) {
    const m = new Map();
    for (const c of list) for (const v of [].concat(getter(c) || [])) if (v) m.set(v, (m.get(v) || 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }

  function buildControls() {
    for (const f of Object.values(FILTERS)) {
      const sel = $(f.el);
      sel.innerHTML = `<option value="">— सबै / all —</option>` +
        counts(f.get).map(([v, n]) => `<option value="${esc(v)}">${esc(v)} (${n})</option>`).join("");
      sel.onchange = goTop;
    }
    // case type: nkp.gov.np's types, each with the routes to court (read from the judgements) nested under it
    {
      const kinds = counts(kindOf), opt = (v, n, txt) => `<option value="${esc(v)}">${txt} (${n})</option>`;
      $("f-type").innerHTML = `<option value="">— सबै / all —</option>` + counts((c) => c.site_case_type).map(([t, n]) =>
        opt(t, n, esc(t)) + kinds.filter(([k]) => k.startsWith(t + " · ")).map(([k, m]) => opt(k, m, `&nbsp;&nbsp;&nbsp;↳ ${esc(k.slice(t.length + 3))}`)).join("")).join("") +
        kinds.filter(([k]) => !CASES.some((c) => c.site_case_type && (k === c.site_case_type || k.startsWith(c.site_case_type + " · ")))).map(([k, m]) => opt(k, m, esc(k))).join("");
    }
    $("provlist").innerHTML = counts((c) => c.provisions).slice(0, 3000).map(([v, n]) => `<option value="${esc(v)}">${n} cases</option>`).join("");
    for (const x of ["f-prov", "f-from", "f-to"]) $(x).onchange = goTop;
    initYearSlider();
    for (const x of ["e-cite", "e-ext", "e-judge", "e-prov", "e-act", "e-inst", "e-prin", "hide", "colorby", "recentN"]) $(x).onchange = () => refresh();   // (not refresh itself: the change event would be taken for a saved view to restore)
    $("topn").onchange = () => { mode = $("topn").value === "all" ? "all" : "top"; focus = null; history.length = 0; refresh(); };
    // slider: the label follows while dragging, the graph redraws once the hand pauses (or lets go)
    let topnTimer = null;
    const applyTopn = () => { clearTimeout(topnTimer); if ($("topn").value === $("topn-range").value) return; $("topn").value = $("topn-range").value; $("topn").onchange(); };
    $("topn-range").oninput = () => {
      $("topn-all").checked = false; $("topn-val").textContent = `top ${$("topn-range").value}`;
      clearTimeout(topnTimer); topnTimer = setTimeout(applyTopn, 250);
    };
    $("topn-range").onchange = applyTopn;
    $("topn-all").onchange = () => { $("topn").value = $("topn-all").checked ? "all" : $("topn-range").value; $("topn").onchange(); };
    $("reset").onclick = () => { closeMore(); newSearch(); };
    // starters
    renderStarters(counts((c) => c.categories).slice(0, 14), counts((c) => c.acts).filter(([v]) => !GENERIC_ACTS.some((g) => v.startsWith(g))).slice(0, 8));
    $("moretopics").onclick = () => {
      const open = $("morestarters").classList.toggle("hidden") === false;
      $("moretopics").textContent = open ? "Fewer topics −" : "More topics +";
    };
    // theme: paper is the default; ink is a remembered manual choice
    const setThemeIcon = () => { $("themetoggle").textContent = document.documentElement.dataset.theme === "ink" ? "◑" : "◐"; };
    setThemeIcon();
    $("themetoggle").onclick = () => {
      const ink = document.documentElement.dataset.theme !== "ink";
      document.documentElement.dataset.theme = ink ? "ink" : "paper";
      localStorage.setItem("nkp-theme", ink ? "ink" : "paper");
      setThemeIcon(); readTheme(); glowCache.clear(); buildColors(CASES.filter(matches)); $("legend").innerHTML = legendHTML();
    };
    // gravity overlay
    $("g-factors").innerHTML = GFACTORS.map(([k, label]) =>
      `<label title="${esc(label)}"><input type="checkbox" value="${k}" ${G.picked.has(k) ? "checked" : ""}><span><b>${esc(label.split(" · ")[0])}</b><small lang="ne">${esc(label.split(" · ")[1] || "")}</small></span></label>`).join("");
    for (const box of $("g-factors").querySelectorAll("input")) box.onchange = () => {
      // inside a focused cluster, one factor at a time: ticking one unticks the others (and the choice isn't saved,
      // so leaving the cluster brings back the factors you had)
      if (box.checked && clFocus) { G.picked = new Set([box.value]); syncFactorBoxes(); }
      else if (box.checked) G.picked.add(box.value); else G.picked.delete(box.value);
      autoBalance(true); if (!clFocus) saveGravity(); regravity(); autoBalance(false);
    };
    $("g-explore").onclick = () => openExplorer();
    $("g-collapse").onclick = () => { CL.state = CL.k > 0.5 || CL.state === "on" ? "off" : "on"; setTimeout(updateCollapseBtn, 600); };
    $("g-motion").checked = MOTION.on;
    $("g-motion").onchange = () => { MOTION.on = $("g-motion").checked; localStorage.setItem("nkp-motion", MOTION.on ? "1" : "0"); };
    $("g-clear").onclick = () => {
      G.picked.clear(); for (const b of $("g-factors").querySelectorAll("input")) b.checked = false; saveGravity(); regravity();
    };
    // sliders run 0–100 and map quadratically to 0–3: fine control at the low end, a strong effect at the top
    const MAXG = 3, toVal = (raw) => +(MAXG * (raw / 100) ** 2).toFixed(2), toRaw = (v) => Math.round(100 * Math.sqrt(Math.min(MAXG, v) / MAXG));
    const slider = (sid, key, out) => {
      const show = () => { $(out).textContent = "×" + G[key].toFixed(2); };
      $(sid).value = toRaw(G[key]); show();
      $(sid).oninput = () => {      // live while dragging: no easing, nodes respond at once
        G[key] = toVal(+$(sid).value); show();
        G.calm = 0; G.ease = 1; G.fadeT = 0;
        applyForces(); Graph.d3ReheatSimulation();
      };
      $(sid).onchange = saveGravity;
    };
    slider("g-weight", "weight", "ws-val"); slider("g-pull", "pull", "cp-val");
    showSliders = () => { for (const [sid, key, out] of [["g-weight", "weight", "ws-val"], ["g-pull", "pull", "cp-val"]]) { $(sid).value = toRaw(G[key]); $(out).textContent = "×" + G[key].toFixed(2); } };
    // the Group by panel folds away when you click anywhere outside it
    document.addEventListener("pointerdown", (e) => {
      if ($("gravbody").classList.contains("hidden") || $("gravbox").contains(e.target)) return;
      $("gravbody").classList.add("hidden"); $("gravbox").classList.remove("open"); $("gravtoggle").setAttribute("aria-expanded", false);
    }, true);
    $("gravtoggle").onclick = () => {
      const open = $("gravbody").classList.toggle("hidden") === false;
      $("gravbox").classList.toggle("open", open); $("gravtoggle").setAttribute("aria-expanded", open);
      groupSeen();
    };
    // legend starts open on the first visit, then remembers whether it was closed
    // the key (legend) is folded away by default
    $("legend").onclick = (e) => {   // colour key rows: highlight every case of that colour; click again to clear
      const b = e.target.closest(".ckrow"); if (!b) return;
      keyPick = keyPick === b.dataset.ck ? null : b.dataset.ck;
      $("legend").innerHTML = legendHTML(); setHighlight(hoverNode || selNode());
    };
    $("legendtoggle").onclick = () => {
      const open = $("legend").classList.toggle("hidden") === false;
      $("legendbox").classList.toggle("open", open); $("legendtoggle").setAttribute("aria-expanded", open);
    };
    $("back").onclick = () => requestBack();
    $("fullbtn").onclick = toggleFull;
    $("recentrebtn").onclick = () => recentre(true);

  }

  function renderStarters(cats, acts) {
    const chip = (f, v, n, short) => `<span class="chip" data-f="${f}" data-v="${esc(v)}" title="${esc(v)}">${esc(short)} <small>${n}</small></span>`;
    $("starter-cats").innerHTML = cats.slice(0, 6).map(([v, n]) => chip("cat", v, n, v.split(" / ")[0])).join("");
    $("starter-acts").innerHTML = acts.map(([v, n]) => chip("act", v, n, v)).join("");
    const more = $("starter-more");
    if (more) more.remove();
    $("morestarters").insertAdjacentHTML("afterbegin", `<div id="starter-more" class="chips" style="margin:8px 0 6px">${cats.slice(6, 14).map(([v, n]) => chip("cat", v, n, v.split(" / ")[0])).join("")}</div>`);
    for (const ch of document.querySelectorAll("#starters .chip[data-f]")) {   // (not the recent-search chips: they have their own handler)
      ch.tabIndex = 0;
      ch.onclick = async () => { await FULL; setFilter(ch.dataset.f, ch.dataset.v); };
      ch.onkeydown = (e) => { if (e.key === "Enter") ch.click(); };
    }
  }

  function setFilter(k, v) {
    const sel = k === "prov" ? $("f-prov") : $(FILTERS[k].el);
    sel.value = v;
    if (k !== "prov" && sel.value !== v) { sel.insertAdjacentHTML("beforeend", `<option value="${esc(v)}">${esc(v)}</option>`); sel.value = v; }
    goTop();
  }
  function goTop() {
    if (guardFilters()) { refresh(); return; }   // a filter that leaves nothing: keep the level and view as they are
    endNothing();
    // another search: the page open from the last one closes (Back opens it again); left through a link on that page,
    // its node stays in sight on the map, marked as where you came from
    const viaPage = pageLink; pageLink = false;
    if (!restoring && !landing && searchPart(stateHash()) !== drawnSearch && !$("panel").classList.contains("hidden")) closePanel(false, viaPage);
    leaveTrail();   // switching topic from a node's page: keep that node in sight
    if (clFocus && clFocus.rootPicked) { G.picked = new Set(clFocus.rootPicked); syncFactorBoxes(); saveGravity(); }
    DRILL.length = 0; clFocus = null;
    if (mode === "focus") { mode = $("topn").value === "all" ? "all" : "top"; focus = null; }
    history.length = 0;
    refresh();
  }
  function clearTopic() {
    for (const f of Object.values(FILTERS)) $(f.el).value = "";
    $("f-prov").value = $("f-from").value = $("f-to").value = $("q").value = "";
    searchIds = null; searchTerms = []; searchLabel = ""; $("searchinfo").textContent = ""; $("suggest").innerHTML = "";
    goTop();
  }

  // ------------------------------------------------------------------ search
  // English and romanized ways of naming a law or a section, in the words the judgements use
  // laws by their English names (each "... act" unless it ends otherwise); the procedure codes come before the codes
  const EN_ACTS = [
    ["evidence", "प्रमाण ऐन"], ["labou?r", "श्रम ऐन"], ["negotiable\\s+instruments?", "विनिमेय अधिकारपत्र ऐन"], ["contracts?", "करार ऐन"],
    ["compan(?:y|ies)", "कम्पनी ऐन"], ["lands?", "भूमिसम्बन्धी ऐन"], ["land\\s+revenue", "मालपोत ऐन"], ["land\\s+acquisition", "जग्गा प्राप्ति ऐन"],
    ["land\\s+(?:survey|measurement|survey\\s+and\\s+measurement)", "जग्गा नाप जाँच ऐन"],
    ["(?:prevention\\s+of\\s+corruption|corruption\\s+prevention|anti-?\\s*corruption)", "भ्रष्टाचार निवारण ऐन"],
    ["civil\\s+service", "निजामती सेवा ऐन"], ["(?:administration\\s+of\\s+justice|judicial\\s+administration|justice\\s+administration)", "न्याय प्रशासन ऐन"],
    ["income\\s+tax", "आयकर ऐन"], ["(?:value\\s+added\\s+tax|vat)", "मूल्य अभिवृद्धि कर ऐन"], ["customs", "भन्सार ऐन"],
    ["(?:narcotic\\s+)?drugs?(?:\\s+control)?", "लागू औषध नियन्त्रण ऐन"], ["narcotics?(?:\\s+control)?", "लागू औषध नियन्त्रण ऐन"],
    ["human\\s+trafficking(?:\\s+and\\s+transportation)?(?:\\s*\\(?control\\)?)?", "मानव बेचबिखन तथा ओसारपसार नियन्त्रण ऐन"],
    ["(?:children(?:['’]?s)?|child)", "बालबालिका ऐन"], ["education", "शिक्षा ऐन"], ["forests?", "वन ऐन"], ["(?:nepal\\s+)?citizenship", "नागरिकता ऐन"],
    ["banking\\s+offen[cs]es?(?:\\s+and\\s+punishment)?", "बैङ्किङ कसुर तथा सजाय ऐन"], ["environment(?:al)?\\s+protection", "वातावरण संरक्षण ऐन"],
    ["police", "प्रहरी ऐन"], ["arbitration", "मध्यस्थता ऐन"], ["special\\s+court", "विशेष अदालत ऐन"], ["guthi\\s+(?:corporation|sansthan)", "गुठी संस्थान ऐन"],
    ["(?:state|government)\\s+cases?", "सरकारी मुद्दासम्बन्धी ऐन"], ["public\\s+procurement", "सार्वजनिक खरिद ऐन"], ["consumer\\s+protection", "उपभोक्ता संरक्षण ऐन"],
    ["copyrights?", "प्रतिलिपि अधिकार ऐन"], ["patent,?\\s+designs?,?\\s+(?:and|&)\\s+trade\\s*marks?", "पेटेन्ट डिजाइन र ट्रेडमार्क ऐन"],
    ["(?:electronic|e)\\s*-?transactions?", "विद्युतीय (इलेक्ट्रोनिक) कारोबार ऐन"], ["local\\s+administration", "स्थानीय प्रशासन ऐन"],
    ["local\\s+self[\\s-]+governance", "स्थानीय स्वायत्त शासन ऐन"], ["(?:interpretation\\s+of\\s+(?:nepal\\s+)?laws?|nepal\\s+laws?\\s+interpretation)", "नेपाल कानून व्याख्यासम्बन्धी ऐन"],
    ["(?:asset|money)\\s*-?(?:\\s*\\(money\\))?\\s*laundering(?:\\s+prevention)?", "सम्पत्ति शुद्धीकरण निवारण ऐन"], ["immigration", "अध्यागमन ऐन"], ["passports?", "राहदानी ऐन"],
    ["domestic\\s+violence(?:\\s*\\(?(?:offen[cs]e|crime)\\s+and\\s+punishment\\)?)?", "घरेलु हिंसा ऐन"], ["right\\s+to\\s+information", "सूचनाको हकसम्बन्धी ऐन"], ["treaty", "सन्धि ऐन"],
    ["(?:motor\\s+)?vehicles?\\s+(?:and|&)\\s+transport(?:ation)?(?:\\s+management)?", "सवारी तथा यातायात व्यवस्था ऐन"],
  ].map(([re, v]) => [new RegExp(`\\b${re}\\s+act\\b`, "gi"), v]).sort((a, b) => b[0].source.length - a[0].source.length);
  const EN_LAW = [
    [/\b(?:(?:muluki|national)\s+)?(?:criminal|fau?jdari|phau?jdari|fau?jadari)\s+(?:procedures?|karya?[vb]idhi)\s+(?:code|act|sanhita|samhita)\b|\bcode\s+of\s+criminal\s+procedure\b/gi, "मुलुकी फौजदारी कार्यविधि संहिता"],
    [/\b(?:(?:muluki|national)\s+)?(?:civil|dewani|devani)\s+(?:procedures?|karya?[vb]idhi)\s+(?:code|act|sanhita|samhita)\b|\bcode\s+of\s+civil\s+procedure\b/gi, "मुलुकी देवानी कार्यविधि संहिता"],
    [/\b(?:muluki\s+)?(?:criminal|aparadh|apradh)\s+(?:code|sanhita|samhita)\b/gi, "मुलुकी अपराध संहिता"],
    [/\b(?:muluki\s+)?(?:civil|dewani|devani)\s+(?:code|sanhita|samhita)\b/gi, "मुलुकी देवानी संहिता"],
    ...EN_ACTS, [/\bsupreme\s+court\s+(?:rules?|regulations?)\b/gi, "सर्वोच्च अदालत नियमावली"], [/\bcivil\s+service\s+(?:rules|regulations?)\b/gi, "निजामती सेवा नियमावली"],
    [/\b(?:muluki\s+)?ain\b/gi, "मुलुकी ऐन"],
    // which constitution: AD or BS year, "interim", "kingdom" (the act names carry the BS year)
    [/\b(?:constitution|sambidhan|samvidhan)\s*(?:of\s+(?:nepal\s*)?)?,?\s*(?:2015|2072)\b|\b(?:2015|2072)\s+constitution\b/gi, "संविधान, 2072"],
    [/\binterim\s+(?:constitution|sambidhan|samvidhan)(?:\s*(?:of\s+(?:nepal\s*)?)?,?\s*(?:2007|2063))?\b/gi, "अन्तरिम संविधान"],
    [/\b(?:kingdom\s+)?(?:constitution|sambidhan|samvidhan)\s*(?:of\s+(?:the\s+)?(?:kingdom\s+of\s+)?(?:nepal\s*)?)?,?\s*(?:1990|2047)\b|\b(?:1990|2047)\s+constitution\b/gi, "अधिराज्यको संविधान, 2047"],
    [/\b(?:constitution|sambidhan|samvidhan)\s*(?:of\s+(?:nepal\s*)?)?,?\s*(?:1962|2019)\b|\b(?:1962|2019)\s+constitution\b/gi, "संविधान, 2019"],
    [/\b(?:interim\s+)?constitution\b|\bsambidhan\b|\bsamvidhan\b/gi, "संविधान"],
    [/\b(?:article|art\.|dhara)\s*/gi, "धारा "], [/\b(?:section|sec\.|s\.|dafa|daphaa?)\s*/gi, "दफा "], [/\b(?:rule|niyam)\s+/gi, "नियम "],
  ];
  const lawQuery = (q) => EN_LAW.reduce((s, [re, v]) => s.replace(re, v), q);
  // Is an act (as the cases name it) the law these words name? Every word starts a word of its name ("वन ऐन" is not
  // जीवन ..., "श्रम ऐन" is not पारिश्रमिक ...), and a word that makes it another law must have been typed: the Civil Code
  // (मुलुकी देवानी संहिता) is not the Civil Procedure Code (मुलुकी देवानी कार्यविधि संहिता).
  const OTHER_LAW = ["कार्यविधि", "सुधार", "विविध", "चिह्न", "चिन्ह"];
  const lawWords = (t) => t.replace(/[,।()]/g, " ").split(/\s+/).filter((w) => w.length > 1 && !/^(?:को|का|की)$/.test(w));
  let _laws = null;
  function lawNames() {      // every law named in the cases' sections
    if (!_laws || _laws.src !== CASES) {
      const set = new Set();
      for (const c of CASES) for (const p of c.provisions) set.add(p.split(" — ")[0]);
      _laws = { src: CASES, v: [...set].map(ASCII) };
    }
    return _laws.v;
  }
  function lawTest(words) {
    const memo = new Map();
    const strict = (act) => {
      const ws = act.replace(/[,।()]/g, " ").split(/\s+/);
      return words.every((w) => ws.some((x) => x.startsWith(w)) || (/^स(?:म्|ं)बन्ध/.test(w) && act.includes(w))) &&
        (!words.length || !OTHER_LAW.some((o) => ws.some((x) => x.startsWith(o)) && !words.some((w) => w.startsWith(o))));
    };
    // no law has just these words ("संवैधानिक परिषद् ऐन", whose name ends "... कार्यविधि सम्बन्धी ऐन"): any law with them all
    const loose = words.length && !lawNames().some(strict);
    return (act) => {
      let ok = memo.get(act);
      if (ok === undefined) memo.set(act, ok = loose ? words.every((w) => act.includes(w)) : strict(act));
      return ok;
    };
  }
  function provisionMatch(q) {
    let s = ASCII(lawQuery(q)).replace(/^(?:नेपालको\s+)?संविधान\s+(\d{1,3}[क-ह]?)\s*$/, "संविधान धारा $1");
    // "मुलुकी अपराध संहिता 219": a bare section number after a law name
    s = s.replace(/^(.*(?:ऐन|संहिता))\s*,?\s+(\d{1,3}[क-ह]?(?:\s*\([^)]*\))?)\s*$/, "$1 दफा $2");
    s = s.replace(/^(.*नियमावली)\s*,?\s+(\d{1,3}(?:\.\d{1,2})*[क-ह]?(?:\s*\([^)]*\))?)\s*$/, "$1 नियम $2");
    const m = s.match(/(दफा|धारा|नियम)\s*([0-9]+(?:\.[0-9]+)*[क-ह]?(?:\s*\([^)]*\))?)/);
    if (!m) return null;
    const kind = m[1], num = m[2].replace(/\s+/g, "");
    // words after the section are a topic ("evidence act section 18 forgery"), but not "को" or more numbers ("र 13")
    const after = s.slice(m.index + m[0].length).trim(), tail = !/\d/.test(after) && /(?:^|\s)[^\s]{3,}/.test(after) ? after : "";
    const actWords = lawWords(s.slice(0, m.index));   // (ऐन kept: "मुलुकी ऐन" is not every मुलुकी code)
    const sameLaw = lawTest(actWords);
    let prov = null;      // the first matching provision, as the cases show it (for the official-text hint)
    const hits = CASES.filter((c) => c.provisions.some((p) => {
      const [act, sec] = ASCII(p).split(" — ");
      if (!sec) return false;
      const secOk = sec === `${kind} ${num}` || sec.startsWith(`${kind} ${num}(`);
      const ok = secOk && sameLaw(act);
      if (ok && !prov) prov = p;
      return ok;
    }));
    return hits.length ? { ids: hits.map((c) => c.id), label: `${actWords.join(" ")} ${kind} ${num}`.trim(), prov, tail } : null;
  }
  // every way of writing a decision number or an NKP reference (same rules as nkp/roman.py):
  // 10007 · १०००७ · नि.नं. १०००७ · नि.नं.१०००७ · ni.no. 10007 · ni no 10007 · #10007 ·
  // ने.का.प. २०७५ अंक ५ नि.नं. १०००७ · nkp 2075 anka 5
  // also full citations: "N.K.P. 2063, Vol 5, D.N. 7694", "NKP 2063 nirnaya 7694", "nkp 2063/5", "2063 ank 5"
  // (a decision number written anywhere wins)
  const REF_PRE = String.raw`(?:ने\s*\.?\s*का\s*\.?\s*प\s*\.?|(?<![a-z])n\s*\.?\s*k\s*\.?\s*p(?![a-z])\s*\.?|(?<![a-z])ne\s*\.?\s*ka\s*\.?\s*pa(?![a-z])\s*\.?)`;
  const ISSUE_KW = String.raw`(?:अङ्क|अंक|(?<![a-z])(?:anka?|ank|issue|no|vol(?:ume)?|v)(?![a-z])\s*\.?)`;
  const REF_RX = new RegExp(REF_PRE + String.raw`\s*,?\s*((?:19|20)\d\d)(?!\d)(?:\s*(?:,|/|-)?\s*(?:` + ISSUE_KW + String.raw`\s*:?\s*)?(\d{1,2})(?!\d))?`, "i");
  const YEAR_ISSUE_RX = /(?<!\d)((?:19|20)\d\d)\s*,?\s*(?:अङ्क|अंक|(?<![a-z])(?:anka?|ank|issue)(?![a-z])\s*\.?)\s*(\d{1,2})(?!\d)/i;
  const DN_RX = new RegExp(String.raw`(?:नि\s*\.?\s*नं\s*\.?|नि\s*\.\s*न\s*\.|निर्णय\s*(?:नं|नम्बर)?\s*\.?|(?<![a-z])(?:nirn?aya?(?:\s*(?:no|number|n)\.?)?|ni\s*\.?\s*n(?:o|um|am)?\s*\.?|d\s*\.?\s*n(?:o)?\s*\.?|dec(?:ision)?\s*(?:no|number)?\s*\.?)|#)\s*[:.]?\s*(\d{2,6})(?!\d)`, "i");
  const DN_AFTER_RX = /^\s*[,;.]?\s*(?:(?<![a-z])d(?![a-z])\s*\.?\s*)?(\d{3,6})\s*\.?\s*$/i;
  function parseNum(q) {
    const s = ASCII(q).replace(/।/g, ".").trim();
    const ref = s.match(REF_RX) || s.match(YEAR_ISSUE_RX);
    let d = s.match(DN_RX);
    if (ref) {
      const o = { year: +ref[1] };
      if (ref[2] && +ref[2] >= 1 && +ref[2] <= 12) o.issue = +ref[2];
      if (!d) d = s.slice(ref.index + ref[0].length).match(DN_AFTER_RX);
      if (d) o.dn = +d[1];
      return o;
    }
    if (d && !(s.slice(0, d.index) + s.slice(d.index + d[0].length)).replace(/[\s.,:;#]/g, "")) return { dn: +d[1] };
    const t = s.replace(/^\s*(?:#|नि\s*\.?\s*नं\s*\.?|नि\s*\.?\s*न\s*\.|निर्णय\s*(?:नं|नम्बर)\s*\.?|n\s*i\s*\.?\s*n\s*(?:o|um|am)?\s*\.?|ni\s*\.?\s*no\s*\.?|dec(?:ision)?\s*(?:no|number)?\s*\.?|no\s*\.)\s*(?=\d)/i, "").replace(/^[\s.,]+|[\s.,]+$/g, "");
    return /^\d{2,6}$/.test(t) ? { dn: +t } : null;
  }
  window.NKPParseNum = parseNum;
  // ---- decision-year filter (BS): "2079", "२०७९", "2060-2070", "२०६०–२०७०", "2060 to 2070", "२०६० देखि २०७० सम्म",
  // "since 2075", "before 2070", "year 2079 बलात्कार". It sets the फैसला मिति from/to fields, so it combines with
  // the topic pills, shows as a chip, lives in the URL, and the slider under the search box follows it.
  // A bare 4-digit number inside the data's year range is read as a year (a link offers the नि.नं. instead).
  // (the parsing itself is shared with the welcome page: static/suggest.js)
  function parseYears(q) { return NKSuggest.parseYears(q, yearBounds()); }
  window.NKPParseYears = parseYears;
  // a case's decision year: the फैसला मिति year, or (for the few with a blank or impossible date) the edition year
  function decYear(c) {
    const y = +(c.decision_date_bs || "").slice(0, 4);
    return !c.date_unc && y >= 1990 && (!c.nkp_year || y <= c.nkp_year + 1) ? y : (c.nkp_year || null);
  }
  function decDate(c) {
    const d = c.decision_date_bs || "", y = +d.slice(0, 4);
    return !c.date_unc && y >= 1990 && (!c.nkp_year || y <= c.nkp_year + 1) ? d : (c.nkp_year ? `${c.nkp_year}/00/00` : "");
  }
  let _yb = { src: null, v: null };
  function yearBounds() {
    if (!fullReady || !CASES.length) return null;
    if (_yb.src === CASES) return _yb.v;
    let min = Infinity, max = -Infinity;
    for (const c of CASES) { const y = decYear(c); if (y) { if (y < min) min = y; if (y > max) max = y; } }
    max = Math.max(max, NKSuggest.thisYear());      // always up to the running year, also before its first judgement is in
    _yb = { src: CASES, v: { min, max } };
    return _yb.v;
  }
  const isYearOnly = (v) => /^\d{4}$/.test(ASCII(v).trim());
  const yearFilterLabel = () => yrLabel(ASCII($("f-from").value).trim(), ASCII($("f-to").value).trim());
  function yrLabel(f, t) { return NKSuggest.yrLabel(f, t); }
  function setYearFilter(from, to) {
    $("f-from").value = from ? String(from) : "";
    $("f-to").value = to ? String(to) : "";
  }
  // the two-thumb slider under the search box
  function syncYearSlider() {
    const b = yearBounds(), box = $("yrbox");
    if (!box) return;
    box.classList.toggle("hidden", !b);
    if (!b) return;
    const lo = $("yr-lo"), hi = $("yr-hi");
    for (const el of [lo, hi]) { el.min = b.min; el.max = b.max; }
    const f = +ASCII($("f-from").value).slice(0, 4) || b.min, t = +ASCII($("f-to").value).slice(0, 4) || b.max;
    lo.value = Math.max(b.min, Math.min(f, b.max)); hi.value = Math.min(b.max, Math.max(t, b.min));
    paintYearSlider();
  }
  function paintYearSlider() {
    const b = yearBounds(); if (!b) return;
    const lo = +$("yr-lo").value, hi = +$("yr-hi").value, span = Math.max(1, b.max - b.min);
    $("yr-fill").style.left = ((lo - b.min) / span * 100) + "%";
    $("yr-fill").style.right = ((b.max - hi) / span * 100) + "%";
    $("yr-lo").style.zIndex = lo > b.max - span / 10 ? 3 : "";   // both thumbs at the right end: the left one stays grabbable
    const all = lo === b.min && hi === b.max;
    $("yr-val").textContent = all ? `all years · ${NE(b.min)}–${NE(b.max)}` : lo === hi ? NE(lo) : `${NE(lo)}–${NE(hi)}`;
    $("yrchip-val").textContent = all ? "" : " · " + (lo === hi ? NE(lo) : `${NE(lo)}–${NE(hi)}`);
    $("yrchip").classList.toggle("on", !all);
    $("yrbox").classList.toggle("on", !all);
    $("yr-clear").classList.toggle("hidden", all);
  }
  function initYearSlider() {
    let t = null;
    $("f-to").placeholder = `${NKSuggest.thisYear()}/12/30`;
    const apply = () => {
      clearTimeout(t);
      const b = yearBounds(); if (!b) return;
      const lo = +$("yr-lo").value, hi = +$("yr-hi").value;
      setYearFilter(lo === b.min ? null : lo, hi === b.max ? null : hi);
      goTop();
    };
    for (const id of ["yr-lo", "yr-hi"]) {
      $(id).oninput = () => {
        const lo = $("yr-lo"), hi = $("yr-hi");
        if (+lo.value > +hi.value) { if (id === "yr-lo") hi.value = lo.value; else lo.value = hi.value; }
        paintYearSlider(); clearTimeout(t); t = setTimeout(apply, 300);
      };
      $(id).onchange = apply;
    }
    $("yr-clear").onclick = () => { setYearFilter(null, null); goTop(); };
    // a click on the line (not on a handle) picks the year at that point and moves the nearer handle there
    $("yrbox").querySelector(".yrtrack").addEventListener("pointerdown", e => {
      if (e.target.tagName === "INPUT") return;            // a handle: the slider drags it itself
      const b = yearBounds(); if (!b) return;
      const r = e.currentTarget.getBoundingClientRect();
      const y = Math.round(b.min + Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (b.max - b.min));
      const lo = $("yr-lo"), hi = $("yr-hi"), dl = Math.abs(y - +lo.value), dh = Math.abs(y - +hi.value);
      const el = dl < dh || (dl === dh && y < +lo.value) ? lo : hi;
      el.value = y;
      paintYearSlider(); el.focus({ preventScroll: true }); apply();
    });
  }
  function openNumber(dn) {
    const c = byDec.get(dn);
    if (c) { $("searchinfo").textContent = `Opened नि.नं. ${NE(dn)}`; focusCase(c.id); return; }
    $("searchinfo").textContent = citeAll.has(dn) ? `नि.नं. ${NE(dn)} is cited but not downloaded yet` : `नि.नं. ${NE(dn)} is not in the database yet${EXT.fetchButton ? " — you can fetch it from NKP" : ""}`;
    openExt(dn);
  }
  // ------------------------------------------------------------------ one search = a set of parts
  // The topics typed (STACK pills) and the filters (the drawer's values, the years) are the parts of one search,
  // shown together in the "Your search" row (renderTopicChips). A new search is first worked out as a state
  // (the parts now + what the box adds), counted, and only then put in place: a search that would leave nothing
  // never empties the map, and says which part to drop.
  const FV_KEYS = () => [...Object.keys(FILTERS), "prov", "from", "to"];
  const fvEl = (k) => (k === "prov" ? $("f-prov") : k === "from" ? $("f-from") : k === "to" ? $("f-to") : $(FILTERS[k].el));
  function stateNow() { syncStack(); return { pills: STACK.slice(), fv: Object.fromEntries(FV_KEYS().map((k) => [k, fvEl(k).value])) }; }
  const cloneState = (s) => ({ pills: s.pills.slice(), fv: { ...s.fv } });
  const emptyState = () => ({ pills: [], fv: Object.fromEntries(FV_KEYS().map((k) => [k, ""])) });
  function setState(s) {
    STACK = s.pills.slice();
    for (const k of FV_KEYS()) { if (FILTERS[k] && s.fv[k]) setSelect(fvEl(k), s.fv[k]); else fvEl(k).value = s.fv[k] || ""; }
    combineStack();
  }
  function idsOf(pills) {
    let ids = null;
    for (const p of pills) ids = ids ? new Set([...ids].filter((i) => p.ids.has(i))) : new Set(p.ids);
    return ids;
  }
  function matchWith(c, ids, fv) {
    if (ids && !ids.has(c.id)) return false;
    for (const [k, f] of Object.entries(FILTERS)) { const v = fv[k]; if (v && ![].concat(f.get(c) || []).includes(v)) return false; }
    const pv = (fv.prov || "").trim();
    if (pv && !c.provisions.some((p) => p.includes(pv))) return false;
    const from = (fv.from || "").trim(), to = (fv.to || "").trim(), d = (from || to) ? decDate(c) : "";
    if (from && (!d || d < padBS(from))) return false;
    if (to && (!d || d > padBS(to, true))) return false;
    return true;
  }
  function countState(s) { const ids = idsOf(s.pills); let n = 0; for (const c of CASES) if (matchWith(c, ids, s.fv)) n++; return n; }
  const isTopic = (p) => p.kind === "x" || (p.kind === "q" && (p.role || "topic") === "topic");
  const PILL_KIND = { topic: "Topic", issue: "ने.का.प.", section: "Section", party: "Parties" };
  // the parts of a state, each with a kind ("Judge"), a label and how to take it away
  function partsOf(s) {
    const out = [];
    for (const p of s.pills) {
      out.push({ key: "p:" + p.key, pill: p, kind: p.kind === "f" ? FILTERS[p.k].label : p.kind === "x" ? "Set" : p.alts ? "Topics" : PILL_KIND[p.role || "topic"],
        label: p.kind === "f" ? p.v.split(" / ")[0] : p.label, drop: (t) => { t.pills = t.pills.filter((x) => x !== p); } });
    }
    for (const [k, f] of Object.entries(FILTERS)) if (s.fv[k]) out.push({ key: k, kind: f.label, label: s.fv[k].split(" / ")[0], drop: (t) => { t.fv[k] = ""; } });
    if (s.fv.prov) out.push({ key: "prov", kind: "Section", label: s.fv.prov, drop: (t) => { t.fv.prov = ""; } });
    if (s.fv.from || s.fv.to) {
      const l = yrLabel(ASCII(s.fv.from || "").trim(), ASCII(s.fv.to || "").trim());
      out.push({ key: "date", kind: l.startsWith("Date") ? "Date" : "Decided", label: l.replace(/^(?:Decided|Date:)\s*/, ""), drop: (t) => { t.fv.from = t.fv.to = ""; } });
    }
    return out;
  }
  const without = (s, part) => { const t = cloneState(s); part.drop(t); return t; };
  // a topic joins the search: "new" replaces the topics (judge, years and other filters stay), "and" narrows,
  // "or" joins the last topic as another way of saying it, "same" refreshes the same words in place
  function addPill(s, p, how) {
    p.key = p.kind === "q" ? `q:${p.role || "topic"}:${p.q}` : `${p.kind}:${p.k || ""}:${p.v || ""}`;
    if (how === "or" && isTopic(p)) {
      const i = s.pills.map((x) => x.kind === "q" && isTopic(x)).lastIndexOf(true);
      const last = s.pills[i];
      if (last) {
        const one = (x) => ({ q: x.q, label: x.label, ids: x.ids, terms: x.terms || [], asTyped: x.asTyped });
        const alts = (last.alts || [one(last)]).filter((a) => a.q !== p.q).concat(one(p));
        s.pills = s.pills.slice();
        s.pills[i] = { ...last, alts, label: alts.map((a) => a.label).join(" or "), ids: new Set(alts.flatMap((a) => [...a.ids])), terms: [...new Set(alts.flatMap((a) => a.terms))] };
        return s;
      }
    }
    if (how === "same") {
      const i = s.pills.findIndex((x) => x.key === p.key);
      if (i >= 0) { s.pills = s.pills.slice(); s.pills[i] = p; return s; }
    }
    if (how === "new" && isTopic(p)) s.pills = s.pills.filter((x) => !isTopic(x));
    if (p.role && p.role !== "topic") s.pills = s.pills.filter((x) => x.kind !== "q" || (x.role || "topic") !== p.role);   // one section, one issue, one pair of parties
    s.pills = s.pills.filter((x) => x.key !== p.key).concat(p);
    return s;
  }
  // a judge, act, bench … read from the box: the filter, or (when it already holds another value) a second part
  function addFilter(s, k, v) {
    if (!s.fv[k] || s.fv[k] === v) { s.fv[k] = v; return; }
    if (s.pills.some((p) => p.kind === "f" && p.k === k && p.v === v)) return;
    const f = FILTERS[k];
    const ids = new Set(CASES.filter((c) => [].concat(f.get(c) || []).includes(v)).map((c) => c.id));
    addPill(s, { kind: "f", k, v, label: `${f.label}: ${trunc(v.split(" / ")[0], 30)}`, ids, terms: [] }, "and");
  }

  // ---- "Read as": the parts of one typed line. Years, acts, sections, benches and outcomes are read here;
  // judges and "X v. Y" parties by /api/parse (it has the name lists). What is left is the topic.
  const parseCache = new Map();
  const SHORT_LAW = /(?:^|\s)[\u0900-\u0963\u0971-\u097f]{1,5}\s*[.।]\s*[\u0900-\u097f]/;
  const BENCH_WORDS = [
    [/\b(?:extended|larger)\s+full\s+bench\b|वृहद\s*पूर्ण\s*इजलास/i, "वृहद पूर्ण इजलास"], [/\bfull\s+bench\b|पूर्ण\s*इजलास/i, "पूर्ण इजलास"],
    [/\bspecial\s+bench\b|विशेष\s*इजलास/i, "विशेष इजलास"], [/\bjoint\s+bench\b|संयुक्त\s*इजलास/i, "संयुक्त इजलास"],
    [/\bdivision\s+bench\b|डिभिजन\s*(?:बेञ्च|वेन्च|बेन्च|वेञ्च)/i, "डिभिजन"], [/\bsingle\s+bench\b|एकल\s*इजलास/i, "एकल इजलास"]];
  const optValues = (id) => [...$(id).options].map((o) => o.value).filter(Boolean);
  let _acts = null;
  function actBases() {      // [base name, act] longest first: "मुलुकी अपराध संहिता" -> "मुलुकी अपराध संहिता, २०७४"
    if (_acts && _acts.src === CASES) return _acts.v;
    const m = new Map();
    for (const v of optValues("f-act")) {
      const b = ASCII(v).split(/,|\(/)[0].replace(/\s*\d{4}\s*$/, "").trim();
      if (b.length >= 6 && /(?:ऐन|संहिता|संविधान|नियमावली)$/.test(b) && !m.has(b)) m.set(b, v);   // options come commonest first
    }
    _acts = { src: CASES, v: [...m].sort((a, b) => b[0].length - a[0].length) };
    return _acts.v;
  }
  const cutText = (s, t) => { const i = s.indexOf(t); return i < 0 ? s : (s.slice(0, i) + " " + s.slice(i + t.length)).replace(/\s+/g, " ").trim(); };
  async function readAs(raw) {
    const key = raw + "\u0001" + CASES.length;
    if (parseCache.has(key)) return parseCache.get(key);
    const parts = [];
    let s = ASCII(raw).replace(/\s+/g, " ").trim();
    if (SHORT_LAW.test(s)) {      // "नि.से.नि. नियम 7.1": the law's name written out by the server
      const r = await fetch("/api/lawname?q=" + encodeURIComponent(s)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      if (r && r.q) s = ASCII(r.q);
    }
    const yr = parseYears(s);
    if (yr) { parts.push({ id: "date", k: "date", from: yr.from, to: yr.to, bare: yr.bare, kind: "Decided", label: yrLabel(yr.from, yr.to).replace(/^Decided\s*/, ""), sure: true }); s = yr.rest; }
    // a section: the whole line ("मुलुकी अपराध संहिता 219"), or inside it ("rape दफा 219 of मुलुकी अपराध संहिता")
    const pmAll = s && provisionMatch(s);
    const wholeLine = () => { parts.push({ id: "section", k: "section", text: s, pm: pmAll, kind: "Section", label: ASCII(lawQuery(s)).replace(/\s+/g, " ").trim(), sure: true }); s = ""; };
    if (pmAll && !pmAll.tail) wholeLine();
    else if (s) {
      const s2 = ASCII(lawQuery(s)).replace(/\s+/g, " ").trim();
      let sec = s2.match(/(दफा|धारा|नियम)\s*([0-9]+(?:\.[0-9]+)*[क-ह]?(?:\s*\([^)]*\))?)/);
      const act = actBases().find(([b]) => (" " + s2).includes(" " + b));      // (whole words: "वन ऐन" is not in "भवन ऐन")
      if (!sec && act) {      // a bare number right after the law's name: "criminal code 219 murder"
        const at = s2.indexOf(act[0]) + act[0].length, m = s2.slice(at).match(/^\s*,?\s*([0-9]{1,3}[क-ह]?(?:\s*\([^)]*\))?)(?=\s|$)/);
        if (m) { sec = [m[0], /संविधान$/.test(act[0]) ? "धारा" : "दफा", m[1].replace(/\s+/g, "")]; sec.index = at; }
      }
      if (sec) {
        let actText = act ? act[0] : "";
        if (!actText) { const m = s2.slice(0, sec.index).match(/((?:\S+\s+){0,4}?\S*(?:ऐन|संहिता|संविधान|नियमावली))\s*,?\s*(?:को\s+)?$/); if (m) actText = m[1]; }
        const pm = actText ? provisionMatch(`${actText} ${sec[1]} ${sec[2]}`) : null;
        if (pm) { parts.push({ id: "section", k: "section", text: `${actText} ${sec[1]} ${sec[2]}`, pm, kind: "Section", label: `${actText} ${sec[1]} ${sec[2]}`, sure: true }); s = cutText(cutText(s2, sec[0].trim()), actText).replace(/(?:^|\s)(?:of|को|in)(?=\s|$)/gi, " ").trim(); }
      } else if (act) {
        // the year typed with it, or else the act most cited under that name. An English name can stand for several
        // acts (company act: २०२१, २०५३, २०६३): with no year and none of them clearly meant, its Nepali name is searched as words
        const ym = s2.slice(s2.indexOf(act[0]) + act[0].length).match(/^\s*,?\s*(?:of\s+)?(\d{4})(?=\s|$)/);
        const named = lawTest(lawWords(act[0])), typed = s.includes(act[0]) || /संविधान/.test(act[0]);
        const same = typed && !ym ? [] : counts((c) => c.acts).filter(([a]) => named(ASCII(a)));
        const byYear = ym && !/संविधान/.test(act[0]) && same.find(([a]) => ASCII(a).includes(ym[1]));
        const clear = typed || !same.length || same[0][1] >= same.reduce((t, [, n]) => t + n, 0) * 0.75;
        if (byYear || clear) {
          const v = byYear ? byYear[0] : typed || !same.length ? act[1] : same[0][0];
          parts.push({ id: "act", k: "act", v, kind: "Act", label: v, sure: true }); s = cutText(s2, act[0] + (byYear ? ym[0] : ""));
        } else s = s2;
      }
      if (pmAll && !parts.some((p) => p.k === "section")) wholeLine();
    }
    for (const [re, name] of BENCH_WORDS) {
      const m = s.match(re); if (!m) continue;
      const v = optValues("f-bench").find((x) => x.startsWith(name));
      if (v) { parts.push({ id: "bench", k: "bench", v, kind: "Bench", label: v.split(" / ")[0], sure: true }); s = cutText(s, m[0]); }
      break;
    }
    // the site's own outcome words (सदर, उल्टी, खारेज …) only as a suggestion: they are also ordinary words
    const words = s.split(" ");
    if (words.length > 1) {
      const outs = new Set(optValues("f-out"));
      const w = words.find((x) => outs.has(x));
      if (w) parts.push({ id: "out", k: "out", v: w, kind: "Outcome", label: w, sure: false });
    }
    // judges and parties need the name lists
    if (s.length >= 4 && (s.split(" ").length >= 2 || LATIN.test(s) || s.length >= 8)) {      // (a long single word may be a name written together)
      const r = await fetch("/api/parse?q=" + encodeURIComponent(s)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      if (r) {
        r.judges.forEach((j, i) => parts.push({ id: "judge" + i, k: "judge", v: j.v, kind: "Judge", label: j.v, words: j.words, sure: j.sure }));
        if (r.parties.length) {
          let ids = null;
          for (const p of r.parties) ids = ids ? ids.filter((i) => p.ids.includes(i)) : p.ids.slice();
          if (ids.length) parts.push({ id: "party", k: "party", text: r.parties.map((p) => p.v).join(" v. "), ids, kind: "Parties", label: r.parties.map((p) => p.v).join(" v. "), sure: true });
          else r.rest = s;     // no case has both: search the words instead
        }
        if (r.judges.some((j) => !j.sure)) r.rest = s;      // an unsure name stays in the words until it is picked
        s = r.rest;
      }
    }
    if (parts.length) s = s.replace(/(?:^|\s)(?:by|of|in|the|cases?|judge?ments?|decided|justice|judge|न्यायाधीश|न्या\.?|ले|द्वारा|मुद्दा)(?=\s|$)/gi, " ").replace(/\s+/g, " ").trim();
    const out = { raw, parts, rest: s.replace(/^[\s,;:]+|[\s,;:]+$/g, "") };
    parseCache.set(key, out);
    if (parseCache.size > 200) parseCache.delete(parseCache.keys().next().value);
    return out;
  }
  const LATIN = /[a-z]/i;
  // the parts in use: sure ones unless switched off, unsure ones only when switched on (a click in "Read as")
  let readFlip = { raw: "", ids: new Set() };
  function activeParts(parsed) {
    const flip = readFlip.raw === parsed.raw ? readFlip.ids : new Set();
    return parsed.parts.filter((p) => p.sure !== flip.has(p.id));
  }
  // the topic left over: an unsure name stays in it until it is picked ("babbar singh" -> Judge बब्बरप्रसाद सिंह ?)
  function restOf(parsed, act) {
    let rest = parsed.rest;
    for (const p of act) if (!p.sure && p.words && rest.includes(p.words)) rest = cutText(rest, p.words).trim();
    return rest;
  }
  function applyParts(s, parts) {
    for (const p of parts) {
      if (p.k === "date") { s.fv.from = p.from ? String(p.from) : ""; s.fv.to = p.to ? String(p.to) : ""; }
      else if (p.k === "section") addPill(s, { kind: "q", role: "section", q: p.text, label: p.label, ids: new Set(p.pm.ids), terms: [] }, "and");
      else if (p.k === "party") addPill(s, { kind: "q", role: "party", q: p.text, label: p.label, ids: new Set(p.ids), terms: [] }, "and");
      else addFilter(s, p.k, p.v);
    }
    return s;
  }
  // the topic's words, searched by the server (kept, so the preview's counts and Enter share one request)
  const topicCache = new Map();
  function topicFetch(q, onlyP, drop, exact) {
    const url = "/api/search?q=" + encodeURIComponent(q) + (onlyP ? "&scope=principles" : "") + (drop ? "&drop=" + encodeURIComponent(drop) : "") + (exact ? "&exact=1" : "");
    if (!topicCache.has(url)) {
      let p;
      if (PREFETCH && PREFETCH.p && PREFETCH.q === q && !onlyP && !drop) { p = PREFETCH.p; PREFETCH.p = null; }
      else p = fetch(url).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      topicCache.set(url, p.then((r) => { if (!r) topicCache.delete(url); return r; }));
      if (topicCache.size > 60) topicCache.delete(topicCache.keys().next().value);
    }
    return topicCache.get(url);
  }

  async function doSearch(opts = {}) {
    if (!fullReady) { $("searchinfo").textContent = "loading the case index…"; busy(1); await FULL; busy(-1); }
    let raw = $("q").value.trim(), asTyped = !!opts.asTyped;
    $("suggest").innerHTML = ""; hideReadAs();
    if (raw.startsWith("=")) { asTyped = true; raw = raw.slice(1).trim(); $("q").value = raw; }   // (an address's "as typed" topic)
    if (!raw) { goTop(); return; }        // an empty box keeps the search as it is (New search clears it)
    if (!nothing) infoWas = [[...$("searchinfo").childNodes], [...belowHints.childNodes]];      // what stood under the box, for a way back from a search that finds nothing
    const how = opts.how || (restoring ? "and" : "new");
    const pn = parseNum(raw);
    if (pn && pn.dn) { openNumber(pn.dn); return; }
    const seq = ++searchSeq;
    const before = stateNow();
    let s = how === "only" ? emptyState() : cloneState(before), q = raw, parsed = null, parts = [], info = "";
    const cn = asTyped || pn ? null : await caseNo(raw);
    if (seq !== searchSeq) return;
    if (cn) {
      // दर्ता नं. / रिट नं. / र.नं.: the judgements with that number. One alone opens, like a नि.नं.
      if (!cn.ids.length || (cn.ids.length === 1 && cn.casenum.own === 1 && !restoring)) {
        caseNoInfo(cn);
        if (cn.ids.length) { endNothing(); focusCase(cn.ids[0]); return; }
        if (BUL.alone) BUL.alone(raw, true);           // no full judgement: the court's bulletin may have a summary
        showNothing(raw);
        return;
      }
      addPill(s, { kind: "q", q: raw, label: raw, ids: new Set(cn.ids), terms: (cn.terms || []).flat(), exact: true }, how);
      const n = countState(s);
      caseNoInfo(cn);
      if (!n) { zeroNote(s); showNothing(raw, s); return; }
      setState(s); rememberSearch(); goTop();
      return;
    }
    if (pn && pn.year) {
      const ids = CASES.filter((c) => c.nkp_year === pn.year && (!pn.issue || +c.nkp_issue === pn.issue)).map((c) => c.id);
      const lab = `ने.का.प. ${NE(pn.year)}${pn.issue ? ", अङ्क " + NE(pn.issue) : ""}`;
      addPill(s, { kind: "q", role: "issue", q: raw, label: lab, ids: new Set(ids), terms: [] }, "and");
      info = `${NE(ids.length)} judgement(s) published in ${esc(lab)}`; q = "";
    } else if (!asTyped) {
      busy(1);
      try { parsed = await readAs(raw); } finally { busy(-1); }
      if (seq !== searchSeq) return;
      parts = activeParts(parsed);
      applyParts(s, parts);
      lastSearch = { before, raw, how };
      q = restOf(parsed, parts);
    }
    const prov = (parts.find((p) => p.k === "section") || {}).pm?.prov || null;
    const actPart = (parts.find((p) => p.k === "act") || {}).v || null;
    let r = null;
    const onlyP = $("q-principles").checked;
    if (q) {
      $("searchinfo").textContent = "searching…";
      if (BUL.clear) BUL.clear();
      if (searchDrop.q !== q) searchDrop = { q, set: new Set() };
      const drop = [...searchDrop.set].join("|");
      const slow = setTimeout(() => { if (seq === searchSeq) $("searchinfo").textContent = "still searching… the first search after the app starts takes up to half a minute while its word index loads"; }, 3500);
      busy(1);
      try {
        // the server can be briefly busy (another task writing the database): say so and try again a few times
        for (let k = 0; !r && k < 4; k++) {
          if (k) { $("searchinfo").textContent = "The app is busy for a moment, trying again…"; await new Promise((res) => setTimeout(res, 1500 * k)); }
          if (seq !== searchSeq) return;
          r = await topicFetch(q, onlyP, drop, asTyped);
        }
      } finally { busy(-1); clearTimeout(slow); }
      if (seq !== searchSeq) return;
      if (!r) { $("searchinfo").textContent = "The search didn't go through. Is the app still running? Try again."; return; }
      addPill(s, { kind: "q", q, label: onlyP ? `${q} (principles)` : q, ids: new Set(r.ids), terms: (r.terms || []).flat(), exact: onlyP, asTyped }, how);
    }
    const n = countState(s);
    if (r) renderSearchInfo(q, r, onlyP, prov);
    else {
      $("searchinfo").innerHTML = "";
      if (!info) searched(raw, null, prov, actPart);
    }
    const ra = parts.length ? readAsLine(parts) : "";
    if (ra) $("searchinfo").insertAdjacentHTML("afterbegin", ra);
    wireReadAsLine();
    if (!n && r && !r.ids.length && BUL.alone) BUL.alone(q);      // the court's bulletin may still have it
    if (!n) {
      // nothing left: keep the map and the search as they were, and say which part to drop
      const none = r && !r.ids.length;
      if (!none) zeroNote(s);
      showNothing(raw, none ? null : s);
      return;
    }
    setState(s);
    if (!restoring && searchPart(stateHash()) === drawnSearch) {     // the same search again: back to its results
      if (navKinds[navKinds.length - 1] === "z") rewind(1);
      else if (!$("panel").classList.contains("hidden")) closePanel(true);
    }
    if (!r && !info) {
      const yr = parts.find((p) => p.k === "date" && p.bare);
      $("searchinfo").innerHTML = (ra || "") + (yr ? `<button class="linkbtn inline" id="yr-asdn">Open नि.नं. ${NE(yr.from)} instead</button>` : "");
      wireReadAsLine();
      if (yr) $("yr-asdn").onclick = () => { setYearFilter(null, null); refresh(); openNumber(yr.from); };
      searched(raw, null, prov, actPart);
    }
    rememberSearch();
    goTop();
  }
  // is the typed line a case number? (the server reads it: nkp/casenum.py) null when not
  const caseNoCache = new Map();
  async function caseNo(raw) {
    if (!NKSuggest.looksCaseNo(raw)) return null;
    if (!caseNoCache.has(raw)) {
      const r = await fetch("/api/casenum?q=" + encodeURIComponent(raw)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      if (!r) return null;
      if (caseNoCache.size > 60) caseNoCache.clear();
      caseNoCache.set(raw, r.casenum ? r : null);
    }
    return caseNoCache.get(raw);
  }
  // under the box: which judgements have the number as their own, and which only mention it, as their pages write it
  function caseNoInfo(r) {
    const c = r.casenum, own = c.rows.filter((x) => x.own), men = c.rows.filter((x) => !x.own);
    const row = (x) => `<button class="cnrow" data-case="${x.id}" title="Open this judgement"><span class="cnas">${esc(x.before)}<mark>${esc(x.as)}</mark>${esc(x.after)}</span>` +
      `<span class="cnof">${x.decision_no ? nn(x.decision_no) + " " : ""}${esc(trunc(x.subject, 60))}</span></button>`;
    const part = (title, rows, n) => (rows.length ? `<div class="cnhead">${title} · ${NE(n)}</div>${rows.map(row).join("")}${n > rows.length ? `<div class="cnmore">${NE(n - rows.length)} more in the list below</div>` : ""}` : "");
    const unsure = own.some((x) => !x.sure) ? `<div class="cnmore">A page that names the register in words (रिट नं., दे.पु.नं., फौ.पु.नं.) instead of the code is matched by its year and number: check it is the one you mean.</div>` : "";
    $("searchinfo").innerHTML = !r.ids.length
      ? `<div class="searchtip"><b>No judgement here has the number “${esc(c.q)}”.</b> NajirKosh has the judgements published in नेपाल कानून पत्रिका and some from the Supreme Court's website, not every case. Try without the year, or <button class="linkbtn inline" data-words="1">search it as words</button>.</div>`
      : `<div class="cnlist">${part("Its own number", own, c.own)}${part("Mentioned in the text", men, c.men)}${unsure}</div>`;
    for (const b of $("searchinfo").querySelectorAll("[data-case]")) b.onclick = () => focusCase(+b.dataset.case);
    const w = $("searchinfo").querySelector("[data-words]");
    if (w) w.onclick = () => { $("q").value = c.q; doSearch({ asTyped: true }); };
  }
  // "Read as: Judge सपना प्रधान मल्ल · Decided 2076 onward · search the words as typed" over the result line
  function readAsLine(parts) {
    return `<div class="readline">Read as ${parts.map((p) => `<b>${esc(p.kind)}</b> ${esc(NE(trunc(p.label, 36)))}`).join(" · ")} · <button class="linkbtn inline" data-astyped="1" title="Search every word as you typed it">search the words as typed</button></div>`;
  }
  function wireReadAsLine() {
    for (const b of $("searchinfo").querySelectorAll("[data-astyped]")) b.onclick = () => {
      // put back the search as it was before, then search the whole line as plain words
      const l = lastSearch; if (!l) return;
      setState(l.before); $("q").value = l.raw; doSearch({ asTyped: true, how: l.how });
    };
  }
  let lastSearch = null;

  // ---- a search that finds nothing looks like one: its words stand where the results were, with a way back to the
  // search before. The map stays as it was. On screen it is a step of the browser's Back like any search ("z").
  let nothing = null, infoWas = [[], []];
  function showNothing(words, s) {
    if (!restoring && !$("panel").classList.contains("hidden")) closePanel();      // a new search: the open case closes
    const had = hasParts(), label = had ? topicLabel() : "", lastQ = [...STACK].reverse().find((p) => p.kind === "q");
    if (!nothing) {
      nothing = { info: infoWas, q: lastQ ? lastQ.q : "" };
      if (!landing && !restoring) navPush("z");
    }
    $("nothing")?.remove();
    $("keylist").insertAdjacentHTML("beforebegin", `<div id="nothing" role="status"><b>${s && partsOf(s).length > 1 ? "No judgement matches all of it" : `Nothing found for “${esc(trunc(words, 60))}”`}</b>` +
      `<button type="button" class="btn">${had ? `← Back to ${esc(NE(trunc(label, 44)))} (${NE(CASES.filter(matches).length)})` : "Show the most cited precedents"}</button>` +
      (had ? `<p class="hint">The map still shows ${esc(NE(trunc(label, 44)))}.</p>` : "") + `</div>`);
    $("nothing").after(below);
    document.body.classList.add("nothing");
    $("nothing").querySelector("button").onclick = () => {
      endNothing(true);
      const at = navKinds.length - 1;
      if (navKinds[at] !== "z") { if (new URLSearchParams(location.search).has("q")) window.history.replaceState(navState(), "", location.pathname + location.hash); }
      else if (navKinds[at - 1] === "s") navKinds[at] = "s";     // (a case was open before it: the next Back opens that again)
      else rewind(1);
    };
  }
  // back: the search before is on show again, with its words in the box
  function endNothing(back) {
    if (!nothing) return;
    if (back) { $("q").value = nothing.q; $("searchinfo").replaceChildren(...nothing.info[0]); belowHints.replaceChildren(...nothing.info[1]); syncClear(); if (BUL.again) BUL.again(); }
    nothing = null; $("nothing")?.remove(); document.body.classList.remove("nothing"); placeBelow();
  }

  // ---- nothing matches every part: name what ruled it all out, and offer to drop one part (with what it gives)
  function zeroNote(s) {
    const parts = partsOf(s);
    const drops = parts.map((p) => ({ p, n: countState(without(s, p)) })).filter((d) => d.n > 0).sort((a, b) => b.n - a.n).slice(0, 4);
    let cause = "";
    const judge = s.fv.judge || (s.pills.find((p) => p.kind === "f" && p.k === "judge") || {}).v;
    if (judge && (s.fv.from || s.fv.to)) {
      const ys = CASES.filter((c) => (c.judges || []).includes(judge)).map(decYear).filter(Boolean);
      if (ys.length) cause = ` ${esc(judge)}'s judgements in the data were decided ${NE(Math.min(...ys))}–${NE(Math.max(...ys))}.`;
    }
    $("searchinfo").querySelector(".nores")?.remove();
    $("searchinfo").insertAdjacentHTML("beforeend", `<div class="searchtip nores"><b>No judgements match all ${NE(parts.length)} parts.</b>${cause}` +
      (drops.length ? `<div class="drops">${drops.map((d, i) => `<button class="chip ysdrop" data-i="${i}" title="Search without this part"><i>Drop</i>${esc(d.p.kind)}${d.p.label ? " " + esc(NE(trunc(d.p.label, 24))) : ""} <small>→ ${NE(d.n)}</small></button>`).join("")}</div>` : "") + `</div>`);
    for (const b of $("searchinfo").querySelectorAll(".ysdrop")) b.onclick = () => {
      const t = without(s, drops[+b.dataset.i].p);
      setState(t); $("searchinfo").querySelector(".nores")?.remove();
      rememberSearch(); goTop();
    };
  }
  // the result line, with each extra spelling we searched shown as a chip you can remove, and a hint when an
  // English word had no Nepali equivalent (it was searched only as typed, so it usually finds very little)
  let searchDrop = { q: "", set: new Set() }, searchSeq = 0;
  function renderSearchInfo(q, r, onlyP, prov) {
    const n = r.ids.length, cv = r.converted;
    // a romanized word searched as its Devanagari word: that word is named in the note below, not as an "also" chip
    const cvTo = new Set(cv ? [cv.to, ...cv.words.map((w) => w.to)] : []);
    const all = (r.terms || []).filter((t) => t.length > 1).flatMap((t) => t.slice(1)).filter((a) => !cvTo.has(a));
    // an English topic searched in Nepali ("heinous crime" -> जघन्य अपराध): those words get their own line, each
    // saying where the pairing came from; a pairing that could be wrong is marked uncertain
    const en = r.english || {};
    const enWords = all.filter((a) => en[a]);
    const extra = all.filter((a) => !en[a]);
    // (how many judgements match is said once, over the list: renderTopicChips)
    let html = [r.judges && r.judges.length ? `${r.judges.slice(0, 3).map((j) => `${NE(j.n)} heard by ${esc(j.v)}`).join(", ")}${r.judges.length > 3 ? ` and ${NE(r.judges.length - 3)} more judges` : ""} (on the bench)` : "",
      r.party_ids && r.party_ids.length ? `${NE(r.party_ids.length)} with it as a party name` : ""].filter(Boolean).join(" · ");
    if (r.rescued) {
      // nothing had every word as typed: the server searched it by sound, without filler words or with fewer words
      const rs = r.rescued, bits = [];
      if (rs.changes.length) bits.push(rs.changes.map((c) => `<b>${esc(c.to)}</b> for “${esc(c.from)}”`).join(", ") + " (the judgements' spelling)");
      if (rs.left_out.length) bits.push(`left out ${rs.left_out.map((w) => `“${esc(w)}”`).join(", ")}`);
      html = `<div class="searchtip rescued"><b>No judgement has “${esc(rs.from)}” as typed.</b> Showing ${bits.length ? bits.join("; ") : `“${esc(rs.q)}”`}. ` +
        `<button class="linkbtn" data-exact="${esc(rs.from)}" title="Search the words exactly as you typed them">Search as typed</button></div>` + html;
    }
    if (cv) {
      // "jagga" was searched as जग्गा: say so, and offer the other Nepali spellings it could have meant
      const oth = cv.words.filter((w) => w.others && w.others.length);
      html += `<div class="searchtip conv">Searched <b>${esc(cv.to)}</b> for “${esc(cv.from)}” (romanized Nepali)${onlyP ? ", only in the headnotes / ratio" : ""}.` +
        (oth.length ? ` Or did you mean: ${oth.map((w) => w.others.map((o) => `<button class="linkbtn" data-retry="${esc(cv.to.split(w.to).join(o))}" title="Search this instead">${esc(o)}</button>`).join(", ")).join(", ")}` : "") + `</div>`;
    }
    if (enWords.length) {
      const unsure = enWords.some((a) => !en[a].sure);
      const chip = (a) => `<span class="xterm${en[a].sure ? "" : " unsure"}" data-drop="${esc(a)}" title="For “${esc(en[a].en)}”: ${esc(en[a].src)}. Remove it from the search">${esc(NE(a))}${en[a].sure ? "" : `<sup>?</sup>`} <b>×</b></span>`;
      html += `<div class="alsos ensearch"><span>Searched in Nepali:</span>${enWords.map(chip).join("")}` +
        (unsure ? `<span class="enkey"><sup>?</sup> uncertain: may not be the same idea</span>` : "") + `</div>`;
    }
    if (extra.length || searchDrop.set.size) {
      // several spellings fold into one line ("also searched 3 other spellings ▾"); one is shown as it is
      // a spelling found in the judgements (रजिस्ट्रेसन for रजिष्ट्रेशन) shows how many more judgements it adds
      const sp = r.spellings || {};
      const more = (a) => (sp[a] && !onlyP ? ` <span class="m" title="judgements found only under this spelling">+${NE(sp[a])}</span>` : "");
      const chips = extra.map((a) => `<span class="xterm" data-drop="${esc(a)}" title="${sp[a] ? "Another spelling used in the judgements. Remove it from the search" : "Remove this word from the search"}">${esc(NE(a))}${more(a)} <b>×</b></span>`).join("");
      const allSp = extra.length && extra.every((a) => sp[a]);
      const plus = extra.reduce((t, a) => t + (sp[a] || 0), 0);
      html += `<div class="alsos">${extra.length > 3 ? `<button class="linkbtn alsotog" title="Show the other spellings searched; remove any with ×">${allSp ? `also found under ${NE(extra.length)} other spellings${onlyP ? "" : ` (+${NE(plus)} judgements)`}` : `also searched ${NE(extra.length)} other spellings`} ▾</button><span class="alsolist hidden">${chips}</span>`
        : extra.length ? `<span>${allSp ? "Also found as:" : "Also searched:"}</span>${chips}` : ""}` +
        (searchDrop.set.size ? `<button class="linkbtn" data-undrop="1" title="Put back the words you removed">restore ${NE(searchDrop.set.size)}</button>` : "") + `</div>`;
    }
    const um = r.unmatched || [];
    if (um.length && n < 25) {
      const words = q.split(/\s+/);
      const without = um.length < words.length ? words.filter((w) => !um.includes(w.toLowerCase())).join(" ") : "";
      html += `<div class="searchtip">${n ? "<b>Few results?</b> " : ""}${um.map((w) => `“${esc(w)}”`).join(", ")} ${um.length > 1 ? "aren't" : "isn't"} in the English–Nepali word list, so ${um.length > 1 ? "they were" : "it was"} searched only in English, and most judgements are in Nepali. Try the Nepali word (or romanized Nepali, like <i>jagga</i>, <i>mohi</i>).` +
        (without ? ` <button class="linkbtn" data-retry="${esc(without)}">Search “${esc(without)}” instead</button>` : "") + `</div>`;
    }
    if (r.maybe_judges) {
      // the line is a judge's name without its middle part: offered, not taken for granted
      html = `<div class="searchtip maybejudge">Did you mean the judge ${r.maybe_judges.map((j) => `<button class="linkbtn" data-judge="${esc(j.v)}" title="Show the judgements this judge heard">${esc(j.v)}</button> (${NE(j.n)} judgements)`).join(" or ")}?</div>` + html;
    }
    if (r.didyoumean) {
      const d = r.didyoumean;
      html += `<div class="searchtip">Did you mean <button class="linkbtn" data-retry="${esc(d.q)}" title="Search this instead">${esc(d.q)}</button>? (“${esc(d.word)}” is in ${NE(d.n)} judgements)</div>`;
    } else if (!n && !(um.length && n < 25)) {
      html += `<div class="searchtip">Check the spelling or use fewer words${onlyP ? ", or untick “principles only”" : ""}. A suggestion chip above the list is often more precise.</div>`;
    }
    $("searchinfo").innerHTML = html;
    searched(q, r, prov);
    for (const x of $("searchinfo").querySelectorAll("[data-drop]")) x.onclick = () => { searchDrop.set.add(x.dataset.drop); doSearch({ how: "same" }); };
    const tog = $("searchinfo").querySelector(".alsotog");
    if (tog) tog.onclick = () => { const l = tog.nextElementSibling; l.classList.toggle("hidden"); tog.textContent = tog.textContent.replace(/[▾▴]$/, l.classList.contains("hidden") ? "▾" : "▴"); };
    const u = $("searchinfo").querySelector("[data-undrop]");
    if (u) u.onclick = () => { searchDrop.set.clear(); doSearch({ how: "same" }); };
    for (const rt of $("searchinfo").querySelectorAll("[data-retry]")) rt.onclick = () => { $("q").value = rt.dataset.retry; doSearch(); };
    for (const b of $("searchinfo").querySelectorAll("[data-judge]")) b.onclick = () => {
      // the judge in place of the words just searched (they would leave almost nothing together); the rest stays
      const t = cloneState(stateNow());
      t.pills = t.pills.filter((x) => !(isTopic(x) && x.q === q));
      setState(t); $("q").value = b.dataset.judge; doSearch({ how: "and" });
    };
    const ex = $("searchinfo").querySelector("[data-exact]");
    if (ex) ex.onclick = () => { $("q").value = ex.dataset.exact; doSearch({ how: "same", asTyped: true }); };
  }
  // after a search has filled the line under the box: the law texts (statutes.js, dictionary.js) may add a hint there,
  // such as the official text of the act searched for, or the word's meaning in the legal dictionary
  let searchedSeq = 0;
  function searched(q, r, prov, act) {
    belowHints.innerHTML = "";
    document.dispatchEvent(new CustomEvent("najirkosh:searched", { detail: { q, r, prov, act, seq: ++searchedSeq, box: $("searchinfo"), below: belowHints, current: () => searchedSeq } }));
  }
  // what goes along with the results stands under the first five of them, not before them: the word's meaning in the
  // dictionary, and the summaries of the court's bulletin
  const BELOW_AT = 5, below = document.createElement("div"), belowHints = document.createElement("div");
  if ($("bulbox")) $("bulbox").before(below);
  below.append(belowHints, ...[$("bulbox")].filter(Boolean));
  // ---- recent searches (this browser only), shown on the start screen
  const RECENT_KEY = "nkp-recent";
  // each entry is the whole search (every part, as the address writes it) with its label; older entries are words
  const SEARCH_KEYS = () => new Set(["q", "or", "t", "scope", "drop", "prov", "from", "to", ...Object.keys(FILTERS)]);
  const searchPart = (h) => { const ks = SEARCH_KEYS(); return new URLSearchParams([...new URLSearchParams(h)].filter(([k]) => ks.has(k))).toString(); };
  function rememberSearch() {
    if (restoring) return;
    const h = searchPart(stateHash()), label = topicLabel().replace(/[“”]/g, "");
    if (!h || !label) return;
    let list = [];
    try { list = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]"); } catch (e) { /* ignore */ }
    list = [{ h, label }].concat(list.filter((x) => (typeof x === "string" ? x !== label : x.h !== h))).slice(0, 8);
    localStorage.setItem(RECENT_KEY, JSON.stringify(list));
    renderRecent();
  }
  function renderRecent() {
    let list = [];
    try { list = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]"); } catch (e) { /* ignore */ }
    $("recent").classList.toggle("hidden", !list.length);
    $("recent-chips").innerHTML = list.map((x, i) => `<span class="chip" tabindex="0" data-i="${i}" title="${esc(typeof x === "string" ? x : x.label)}">${esc(trunc(NE(typeof x === "string" ? x : x.label), 40))}</span>`).join("") +
      (list.length ? `<button class="linkbtn" id="recent-clear" title="Forget these searches">clear</button>` : "");
    for (const ch of $("recent-chips").querySelectorAll("[data-i]")) {
      const x = list[+ch.dataset.i];
      ch.onclick = () => { if (typeof x === "string") { $("q").value = x; doSearch({ how: "only" }); } else location.hash = x.h; };
      ch.onkeydown = (e) => { if (e.key === "Enter") ch.click(); };
    }
    const cl = $("recent-clear");
    if (cl) cl.onclick = () => { localStorage.removeItem(RECENT_KEY); renderRecent(); };
  }
  renderRecent();
  // ---- the thin bar under the search box while a search is running (a count, so overlapping searches share it)
  let busyN = 0;
  function busy(d) { busyN = Math.max(0, busyN + d); $("qbar").classList.toggle("hidden", !busyN); $("searching").classList.toggle("hidden", !busyN); document.body.classList.toggle("is-searching", !!busyN); }
  // ---- × in the search box: empties the box when it has words in it; with an empty box it is New search
  function anyTopic() { return !!($("q").value.trim() || STACK.length || searchIds || Object.values(FILTERS).some((f) => $(f.el).value) ||
    $("f-prov").value || $("f-from").value || $("f-to").value); }
  function syncClear() { $("qclear").classList.toggle("hidden", !anyTopic()); }
  const hasParts = () => !!(STACK.length || searchIds || Object.values(FILTERS).some((f) => $(f.el).value) || $("f-prov").value || $("f-from").value || $("f-to").value);
  $("qclear").onclick = () => {
    if ($("q").value.trim() && hasParts()) { $("q").value = ""; $("suggest").innerHTML = ""; hideReadAs(); syncClear(); $("q").focus(); return; }
    newSearch();
  };
  // New search: every part goes (topics, filters, years); Undo (or the browser's Back) brings them back
  function newSearch() {
    const had = hasParts();
    searchSeq++; busyN = 0; busy(0);              // a search still on its way is dropped
    searchDrop = { q: "", set: new Set() }; STACK = []; stackIds = null;
    hideReadAs(); $("byrecent").checked = false; if (TOOLS.setOrder) TOOLS.setOrder("");
    clearTopic();
    syncClear(); $("q").focus();
    if (had) toast("Search cleared", "Undo", () => window.history.back());
  }
  $("q").addEventListener("input", syncClear);

  // ---- "Read as" under the box while typing: how the line was understood, with counts; when the search already
  // has a topic, the four ways the new words can join it (Enter = a new topic, the judge, years … stay)
  let raTimer = null, raSeq = 0;
  // with "Read as" showing the parts, the suggestion chips that read the whole line another way (as a year
  // filter + words, or as romanized words) would only confuse: they go
  function pruneSuggest() {
    if ($("readas").classList.contains("hidden") || !+$("readas").dataset.parts) return;
    for (const ch of [...$("suggest").querySelectorAll('[data-t="year"], [data-t="dev"]')]) ch.remove();
  }
  function hideReadAs() { clearTimeout(raTimer); raSeq++; $("readas").classList.add("hidden"); $("readas").innerHTML = ""; }
  $("q").addEventListener("input", () => { clearTimeout(raTimer); raSeq++; raTimer = setTimeout(previewReadAs, 380); });
  $("q").addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("readas").classList.contains("hidden")) { e.stopPropagation(); hideReadAs(); } });
  document.addEventListener("pointerdown", (e) => { if (!e.target.closest("#readas, #q, .searchbox")) hideReadAs(); }, true);
  async function previewReadAs() {
    const seq = ++raSeq, raw = $("q").value.trim();
    if (!fullReady || raw.length < 3 || raw.startsWith("=")) { hideReadAs(); return; }
    const pn = parseNum(raw);
    if (pn && (pn.dn || pn.year)) { hideReadAs(); return; }
    if (await caseNo(raw)) { if (seq === raSeq) hideReadAs(); return; }
    if (seq !== raSeq) return;
    const before = stateNow(), topics = before.pills.filter(isTopic);
    const parsed = await readAs(raw);
    if (seq !== raSeq) return;
    if (readFlip.raw !== raw) readFlip = { raw, ids: new Set() };
    const act = activeParts(parsed), rest = restOf(parsed, act);
    const sameTopic = topics.some((p) => p.q === rest || (p.alts || []).some((a) => a.q === rest));
    const join = topics.length && rest && !sameTopic;
    if (!parsed.parts.length && !join) { hideReadAs(); return; }
    let ids = null;
    if (rest) {
      const r = await topicFetch(rest, $("q-principles").checked, "");
      if (seq !== raSeq) return;
      ids = r ? new Set(r.ids) : null;
      if (!ids) { hideReadAs(); return; }
    }
    const count = (how) => {
      const s = how === "only" ? emptyState() : cloneState(before);
      applyParts(s, act);
      if (rest) addPill(s, { kind: "q", q: rest, label: rest, ids, terms: [] }, how);
      return countState(s);
    };
    const chips = parsed.parts.map((p) => {
      const on = act.includes(p);
      return `<button class="chip rapart${on ? " on" : ""}${p.sure ? "" : " unsure"}" data-id="${esc(p.id)}" title="${on ? "Click to leave this out" : "Click to use this"}"><i>${esc(p.kind)}</i>${esc(NE(trunc(p.label, 40)))}${p.sure ? "" : "<sup>?</sup>"}</button>`;
    });
    if (rest && parsed.parts.length) chips.push(`<span class="chip rapart on"><i>Topic</i>${esc(trunc(rest, 40))}</span>`);
    const kept = partsOf(before).filter((p) => !(p.pill && isTopic(p.pill))).map((p) => p.kind);
    const lastTopic = topics[topics.length - 1];
    const row = (how, key, text) => { const n = count(how); return `<button class="rajoin${n ? "" : " none"}" data-how="${how}"><span class="k">${key}</span><span class="t">${text}</span><b class="n">${NE(n)}</b></button>`; };
    let html = parsed.parts.length ? `<div class="label">Read as · यसरी बुझियो</div><div class="rarow">${chips.join("")}</div>` : "";
    if (join) {
      html += `<div class="rajoins">` +
        row("new", "Enter", `<b>New topic: ${esc(trunc(rest, 30))}</b>${kept.length ? ` · keeps ${esc([...new Set(kept)].join(", "))}` : ""}`) +
        row("and", "+ and", `Narrow: “${esc(trunc(lastTopic.label, 22))}” that also mention ${esc(trunc(rest, 22))}`) +
        (lastTopic.kind === "q" ? row("or", "+ or", `Widen: ${esc(trunc(lastTopic.label, 22))} <i>or</i> ${esc(trunc(rest, 22))}`) : "") +
        row("only", "only", `Start over with only this`) + `</div>`;
    } else {
      const n = count("new");
      html += `<div class="rafoot"><b>${NE(n)}</b> judgement(s) · <span class="k">Enter</span> to search` +
        (n ? "" : ` · <span class="none">nothing matches every part; click a part to leave it out</span>`) + `</div>`;
    }
    if (parsed.parts.length) html += `<div class="rafoot"><button class="linkbtn inline" data-astyped="1" title="Search every word as you typed it">search the words as typed instead</button></div>`;
    const box = $("readas");
    box.innerHTML = html; box.classList.remove("hidden"); box.dataset.parts = parsed.parts.length;
    pruneSuggest();
    for (const b of box.querySelectorAll("button.rapart")) b.onclick = () => {
      const f = readFlip.ids; f.has(b.dataset.id) ? f.delete(b.dataset.id) : f.add(b.dataset.id);
      previewReadAs(); $("q").focus();
    };
    for (const b of box.querySelectorAll("[data-how]")) b.onclick = () => doSearch({ how: b.dataset.how });
    const t = box.querySelector("[data-astyped]");
    if (t) t.onclick = () => doSearch({ asTyped: true });
  }
  // ---- text size (Aa button in the masthead): scales the sidebar, case panel, graph overlays, tooltip and graph labels; remembered in this browser
  const FZ = [0.85, 0.92, 1, 1.08, 1.16, 1.25, 1.35, 1.5];
  const rootEl = document.documentElement;
  const DEF_FZ = 1.08;   // default: a little larger than the old 100%, for readers who want bigger text
  const wantFz = () => +localStorage.getItem("nkp-fontscale") || DEF_FZ;
  localStorage.removeItem("nkp-fz-labels");   // the old "also enlarge graph labels" switch: labels now always follow the text size
  function applyFz() {
    const v = wantFz(), cap = window.innerWidth < 1100 ? 1.25 : 1.5, e = Math.min(v, cap);   // narrow windows never go past 125%
    rootEl.style.setProperty("--fz", e);
    rootEl.style.setProperty("--fzo", window.innerWidth < 1100 ? 1 : Math.min(e, 1.25));                  // overlays on the graph
    rootEl.style.setProperty("--fzw", e > 1 ? 1 + (e - 1) * 0.3 : 1);      // panels widen a little to keep lines readable
    LZ = Math.min(e, 1.3);
    $("fz-val").textContent = Math.round(v * 100) + "%" + (v === DEF_FZ ? " (default)" : "") + (e < v ? " (max here " + Math.round(e * 100) + "%)" : "");
    $("fz-dn").disabled = v <= FZ[0]; $("fz-up").disabled = v >= FZ[FZ.length - 1];
    try { Graph.refresh(); } catch (_) {}
  }
  function setFz(v) { if (v === DEF_FZ) localStorage.removeItem("nkp-fontscale"); else localStorage.setItem("nkp-fontscale", v); applyFz(); }
  const stepFz = (d) => { const c = wantFz(); let i = FZ.findIndex((x) => x >= c - 0.001); if (i < 0) i = FZ.length - 1; setFz(FZ[Math.max(0, Math.min(FZ.length - 1, i + d))]); };
  $("fz-dn").onclick = () => stepFz(-1);
  $("fz-up").onclick = () => stepFz(1);
  $("fz-reset").onclick = () => setFz(DEF_FZ);
  $("fz-btn").onclick = () => { const p = $("fzpop"); p.classList.toggle("hidden"); $("fz-btn").setAttribute("aria-expanded", !p.classList.contains("hidden")); };
  document.addEventListener("keydown", (e) => {   // Ctrl + / Ctrl − / Ctrl 0 step the app's text size instead of the browser page zoom
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    if (e.key === "+" || e.key === "=") stepFz(1); else if (e.key === "-" || e.key === "_") stepFz(-1); else if (e.key === "0") setFz(DEF_FZ); else return;
    e.preventDefault();
  });
  window.addEventListener("resize", applyFz);
  applyFz();

  // ---- the ⋯ menu in the masthead (manual, tour, reset, data; the premium add-on puts the NKP update here too)
  function closeMore() { $("morepop").classList.add("hidden"); $("morebtn").setAttribute("aria-expanded", false); }
  $("morebtn").onclick = () => { const open = $("morepop").classList.toggle("hidden") === false; $("morebtn").setAttribute("aria-expanded", open); };
  // ---- the filters drawer under the search box (opened by the Filters and साल chips)
  function setFilters(open) {
    $("filters").classList.toggle("hidden", !open);
    for (const b of ["fbtn", "yrchip"]) $(b).setAttribute("aria-expanded", open);
  }
  $("fbtn").onclick = () => setFilters($("filters").classList.contains("hidden"));
  $("yrchip").onclick = () => {          // a second click closes the drawer, like the Filters chip
    const open = $("filters").classList.contains("hidden");
    setFilters(open);
    if (open) $("yr-lo").focus({ preventScroll: true });
  };
  $("fclose").onclick = () => setFilters(false);
  $("fclear").onclick = () => {
    for (const f of Object.values(FILTERS)) $(f.el).value = "";
    $("f-prov").value = $("f-from").value = $("f-to").value = "";
    goTop();
  };
  // ---- Graph options (bottom left, next to Key): extra links, colours, "recently published"
  $("gotoggle").onclick = () => {
    const open = $("gobody").classList.toggle("hidden") === false;
    $("gobox").classList.toggle("open", open); $("gotoggle").setAttribute("aria-expanded", open);
  };
  // the ⋯ menu, Graph options and Key fold away on a click elsewhere; the ⋯ menu on Esc too
  document.addEventListener("pointerdown", (e) => {
    if (!$("morepop").classList.contains("hidden") && !e.target.closest("#morepop, #morebtn")) closeMore();
    if (!$("gobody").classList.contains("hidden") && !e.target.closest("#gobox")) $("gotoggle").click();
    if (!$("legend").classList.contains("hidden") && !e.target.closest("#legendbox")) $("legendtoggle").click();
  }, true);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("morepop").classList.contains("hidden")) { closeMore(); $("morebtn").focus(); } });
  // ---- key precedents: compact (a line or two each; where the page starts) or detailed (tags, parties, headnote).
  // The reader's own choice is remembered; "detailed" stored without one is only the old starting view
  function setKeyView(v, chosen) {
    $("keylist").classList.toggle("compact", v === "compact");
    $("kv-compact").classList.toggle("on", v === "compact"); $("kv-detailed").classList.toggle("on", v !== "compact");
    if (chosen) localStorage.setItem("nkp-keyview", v === "compact" ? "compact" : "own detailed");
  }
  $("kv-compact").onclick = () => setKeyView("compact", true);
  $("kv-detailed").onclick = () => setKeyView("detailed", true);
  setKeyView({ compact: "compact", "own detailed": "detailed" }[localStorage.getItem("nkp-keyview")] || $("keybox").dataset.view || "detailed");

  $("go").onclick = () => doSearch();
  $("q").addEventListener("input", suggest);
  $("byrecent").onchange = async () => { if (!fullReady) await FULL; goTop(); };
  $("q-principles").onchange = () => { if ($("q").value.trim()) doSearch({ how: "same" }); };
  $("q").addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(); });

  let ENTITIES = null, sugTimer = null, sugSeq = 0;
  // the chips are built by static/suggest.js, the same code the welcome page uses
  function suggest() {
    clearTimeout(sugTimer);
    const raw = $("q").value.trim(), q = NKSuggest.suggestQuery(raw);
    if (!q) { $("suggest").innerHTML = ""; return; }
    sugTimer = setTimeout(async () => {
      const seq = ++sugSeq;
      const r = await fetch("/api/suggest?q=" + encodeURIComponent(q)).then((x) => x.json()).catch(() => null);
      if (!r || seq !== sugSeq) return;     // a newer keystroke already asked
      $("suggest").innerHTML = NKSuggest.chipsHTML(r, raw, { yr: parseYears(raw), fetchButton: EXT.fetchButton });
      for (const ch of $("suggest").children) ch.onclick = () => pickChip(ch.dataset.t, ch.dataset.v);
      pruneSuggest();
    }, 160);
  }
  // a suggestion picked here, or on the welcome page (it arrives as /search?pick=<type>&v=<value>)
  async function pickChip(t, v) {
    if (t === "partyall" || t === "year" || t === "dev") { $("q").value = v; doSearch(); return; }
    $("q").value = ""; $("suggest").innerHTML = ""; hideReadAs();
    await FULL;
    if (t === "case") { focusCase(+v); return; }
    if (t === "ext") { openNumber(+v); return; }
    if (t === "issue") { const [y, i] = v.split("|"); $("q").value = `nkp ${y}${i ? " anka " + i : ""}`; doSearch(); return; }
    // a judge, act, office … joins Your search as a filter (judges, acts, offices also open their page)
    if (FILTERS[t]) { pushEntityPill(t, v); goTop(); }
    if (!["cat", "tag"].includes(t)) openEntity(t, v);
  }

  // ------------------------------------------------------------------ topic + precedent score
  function matches(c) {
    if (searchIds && !searchIds.has(c.id)) return false;
    for (const f of Object.values(FILTERS)) {
      const v = $(f.el).value;
      if (v && ![].concat(f.get(c) || []).includes(v)) return false;
    }
    const pv = $("f-prov").value.trim();
    if (pv && !c.provisions.some((p) => p.includes(pv))) return false;
    const from = $("f-from").value.trim(), to = $("f-to").value.trim(), d = (from || to) ? decDate(c) : "";
    if (from && (!d || d < padBS(from))) return false;
    if (to && (!d || d > padBS(to, true))) return false;
    return true;
  }
  function padBS(s, end) {
    const p = ASCII(s).split(/\D+/).filter(Boolean);
    return `${p[0] || "0000"}/${String(p[1] || (end ? 12 : 1)).padStart(2, "0")}/${String(p[2] || (end ? 32 : 1)).padStart(2, "0")}`;
  }
  // a "Ratio only" search counts as a filter too: only judgements whose own headnotes / ratio contain the word are
  // drawn and listed, not the precedents they cite (which may not mention it at all)
  const filterActive = () => !!(Object.values(FILTERS).some((f) => $(f.el).value) || $("f-prov").value.trim() || $("f-from").value || $("f-to").value ||
    STACK.some((p) => p.exact) || fewHits);
  // a search with only a handful of results shows just those: the map is not padded with other judgements they cite
  // (set by refresh())
  const FEW_HITS = 15;
  let fewHits = false;
  const topicActive = () => !!(searchIds || Object.values(FILTERS).some((f) => $(f.el).value) || $("f-prov").value || $("f-from").value || $("f-to").value);
  function topicLabel() {
    const parts = [];
    if (searchLabel) parts.push(`“${NE(searchLabel)}”`);
    for (const f of Object.values(FILTERS)) if ($(f.el).value) parts.push($(f.el).value.split(" / ")[0]);
    if ($("f-prov").value) parts.push($("f-prov").value);
    if ($("f-from").value || $("f-to").value) parts.push(yearFilterLabel());
    return parts.join(" + ");
  }
  // ---- the topics of the search: every typed search adds or replaces a pill (see addPill: new topic, and, or);
  // a topic, judge, act or institution picked from the suggestions fills its filter (or adds a pill when that filter
  // already holds another value). The cases shown match every pill; an "or" pill matches any of its words.
  // searchIds / searchLabel / searchTerms are the combination, so the rest of the app reads them as before. Code
  // that sets searchIds directly (cluster focus, a saved set, newly added) replaces the stack with that one set,
  // picked up in syncStack().
  let STACK = [], stackIds = null;
  function combineStack() {
    if (!STACK.length) { searchIds = null; searchTerms = []; searchLabel = ""; stackIds = null; return; }
    searchIds = stackIds = idsOf(STACK);
    searchLabel = STACK.map((p) => p.label).join(" + ");
    searchTerms = [...new Set(STACK.flatMap((p) => p.terms || []))];
  }
  function pushPill(p) {
    syncStack();
    STACK = addPill({ pills: STACK.filter((x) => x.kind !== "x"), fv: {} }, p, "and").pills;
    combineStack();
  }
  function syncStack() {
    if (searchIds === stackIds) return;
    STACK = searchIds ? [{ kind: "x", key: "x", label: searchLabel || "selection", ids: searchIds, terms: searchTerms }] : [];
    stackIds = searchIds;
  }
  // a topic / judge / act / institution / tag picked from the suggestions
  function pushEntityPill(k, v) {
    if (!FILTERS[k]) return;
    const s = stateNow();
    addFilter(s, k, v);
    setState(s);
  }
  // ---- "Your search": one row with every part (topics and filters), each with ×; a click on a part changes it
  // (a topic goes back into the box, a filter opens the drawer at it). The line under it counts the whole search.
  function renderTopicChips() {
    syncStack();
    const s = stateNow(), parts = partsOf(s);
    let html = "";
    if (parts.length) {
      const many = parts.length > 1;
      const chips = parts.map((p, i) => {
        const w = many ? countState(without(s, p)) : null;
        const how = p.pill && isTopic(p.pill) && p.pill.kind === "q" ? "Click to edit these words" : !p.pill ? "Click to change it" : "";
        return `<span class="chip on yschip" data-i="${i}" title="${how}${w != null ? `${how ? " · " : ""}without it: ${NE(w)} judgements` : ""}"><i>${esc(p.kind)}</i>${esc(NE(trunc(p.label, 40)))}<b class="x" data-x="${i}" role="button" tabindex="0" title="Remove" aria-label="Remove ${esc(p.kind)} ${esc(p.label)}">×</b></span>`;
      });
      const vis = CASES.filter(matches);
      let outs = "";
      if (!s.fv.out && vis.length > 1) {
        const t = new Map();
        for (const c of vis) if (c.site_outcome) t.set(c.site_outcome, (t.get(c.site_outcome) || 0) + 1);
        const top = [...t].sort((a, b) => b[1] - a[1]);
        if (top.length > 1) {
          const other = top.slice(3).reduce((a, x) => a + x[1], 0);
          outs = ` · ${top.slice(0, 3).map(([v, n]) => `<button class="linkbtn inline" data-out="${esc(v)}" title="Only judgements with this outcome">${esc(v)} ${NE(n)}</button>`).join(" · ")}${other ? ` · other ${NE(other)}` : ""}`;
        }
      }
      html = `<div class="ysrow" role="group" aria-label="Your search · तपाईंको खोजी">${chips.join("")}<button class="chip ysadd" title="Add a judge, act, section, year, bench, outcome …">+ Add</button>` +
        `<button class="linkbtn ysnew" title="Clear every part and start again (Undo brings it back)">New search</button></div>` +
        `<div class="yscount"><b>${NE(vis.length)}</b> judgement${vis.length === 1 ? "" : "s"}${many ? ` match${vis.length === 1 ? "es" : ""} all ${NE(parts.length)} parts` : ""}${outs}</div>`;
    }
    $("topic").innerHTML = html;
    syncYearSlider();
    const nf = Object.values(FILTERS).filter((f) => $(f.el).value).length + ($("f-prov").value ? 1 : 0);
    $("fcount").textContent = nf ? ` · ${nf}` : "";
    $("fbtn").classList.toggle("on", nf > 0);
    const box = $("topic");
    for (const x of box.querySelectorAll(".x")) {
      const go = (e) => {
        e.stopPropagation();
        const p = parts[+x.dataset.x];
        const t = without(s, p);
        if (p.pill && p.pill.q && $("q").value.trim() === p.pill.q) $("q").value = "";
        setState(t);
        if (!t.pills.length) $("searchinfo").textContent = "";
        goTop();
        toast(`Removed ${p.kind}`, "Undo", () => window.history.back());
      };
      x.onclick = go;
      x.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") go(e); };
    }
    for (const ch of box.querySelectorAll(".yschip")) ch.onclick = () => {
      const p = parts[+ch.dataset.i];
      if (p.pill) {
        if (p.pill.kind === "q") { $("q").value = p.pill.alts ? p.pill.alts[p.pill.alts.length - 1].q : p.pill.q; $("q").focus(); $("q").select(); }
        return;
      }
      setFilters(true);
      const el = p.key === "date" ? $("yr-lo") : fvEl(p.key);
      if (p.key !== "prov" && p.key !== "date" && FILTERS[p.key] && FILTERS[p.key].el.match(/f-(cat|out|inst|prin|tag)/)) $("morefilters").open = true;
      el.focus({ preventScroll: false });
    };
    const nw = box.querySelector(".ysnew"); if (nw) nw.onclick = newSearch;
    const ad = box.querySelector(".ysadd"); if (ad) ad.onclick = () => setFilters(true);
    for (const b of box.querySelectorAll("[data-out]")) b.onclick = () => { setSelect($("f-out"), b.dataset.out); goTop(); };
    $("starters").classList.toggle("hidden", parts.length > 0);
    syncClear();
    $("welcome").classList.toggle("hidden", parts.length > 0);
  }

  const MATCH_BONUS = 12;   // = 3 citations inside the topic
  const BENCH_BONUS = { "full bench": 1, "special bench": 1.5, "extended full bench": 1.5 };
  /** Rank precedents for a set of cases: [{key, dn, c (case or null), ref, topic, all, citers, score}] */
  function rankPrecedents(topicCases) {
    const cand = new Map();
    const get = (dn) => {
      if (!cand.has(dn)) cand.set(dn, { dn, c: byDec.get(dn) || null, ref: extRef.get(dn) || { decision_no: dn }, topic: 0, citers: [] });
      return cand.get(dn);
    };
    for (const c of topicCases) for (const k of c.cited) { const x = get(k.decision_no); x.topic++; x.citers.push(c.id); }
    for (const c of topicCases) {   // the topic's own cases compete too; one without a नि.नं. (the Supreme Court's website) stands by its id
      if (c.decision_no) get(c.decision_no);
      else cand.set("c:" + c.id, { dn: null, c, ref: {}, topic: 0, citers: [] });
    }
    // a searched topic's own precedents come first: citations inside the topic count most, a case whose subject,
    // case type or headnote itself names the searched words gets a boost, and fame across the whole database
    // only breaks ties (it used to let a habeas corpus landmark lead a बहुविवाह search)
    const terms = (searchTerms || []).map((t) => String(t).toLowerCase()).filter((t) => t.length > 1);
    const about = (c) => [c.subject, c.key_principle, ...(c.categories || []), ...(c.principle_tags || [])].join(" ").toLowerCase();
    const out = [];
    for (const x of cand.values()) {
      x.all = citeAll.get(x.dn) || 0;
      const bench = x.c ? BENCH_BONUS[x.c.bench_en] || 0 : 0;
      const year = x.c ? x.c.nkp_year || decYear(x.c) : x.ref.year;
      const rec = year ? Math.max(0, Math.min(1, (year - 2030) / 55)) * 0.5 : 0;
      x.own = !!(terms.length && x.c && (() => { const a = about(x.c); return terms.some((t) => a.includes(t)); })());
      // a judgement that itself contains the searched words outweighs one that is only cited by them
      x.match = !!(searchIds && terms.length && x.c && searchIds.has(x.c.id));
      x.score = 4 * x.topic + (x.own ? 6 : 0) + (x.match ? MATCH_BONUS : 0) + 2 * Math.log2(1 + x.all) + bench + rec;
      x.key = x.c ? x.c.id : "x:" + x.dn;
      out.push(x);
    }
    out.sort((a, b) => b.score - a.score || (b.dn - a.dn) || (a.c && b.c ? newerFirst(a.c, b.c) : 0));
    return out;
  }
  // "Most recent" under the search box: the list and the map take the newest decisions of the search, not the most cited
  const recentOn = () => $("byrecent").checked;
  const newerFirst = (a, b) => { const x = decDate(a), y = decDate(b); return x < y ? 1 : x > y ? -1 : b.id - a.id; };
  const precTitle = (x) => (x.c ? x.c.subject : `Precedent नि.नं. ${NE(x.dn)}`);
  // a judgement from the Supreme Court's website: not in NKP, so its case number and date stand for it
  const scRef = (c) => [(c.case_numbers || []).length ? `मुद्दा नं. ${NE(c.case_numbers.join(", "))}` : "", c.decision_date_bs ? `मिति ${NE(c.decision_date_bs)}` : ""].filter(Boolean).join(", ") || "सर्वोच्च अदालत";
  const scMark = (c) => (c && c.sc ? `<span class="scmark" title="From the Supreme Court's website (supremecourt.gov.np), not Nepal Kanoon Patrika: scanned pages, no नि.नं.">Supreme Court website</span>` : "");
  function nkpRef(c, ref) {
    if (c && c.sc) return scRef(c);
    if (c) return `ने.का.प. ${NE(c.nkp_year || "")}, अङ्क ${NE(c.nkp_issue || "")}, नि.नं. ${NE(c.decision_no || "")}`;
    return `${ref.year ? `ने.का.प. ${NE(ref.year)}, ${ref.issue ? `अङ्क ${NE(ref.issue)}, ` : ""}` : ""}नि.नं. ${NE(ref.decision_no)}`;
  }
  // the compact list's one line under the title: year · bench · ने.का.प. year/issue (the नि.नं. is already in the title)
  function keyMeta(x) {
    if (!x.c) return `${x.ref.year ? `ने.का.प. ${NE(x.ref.year)}${x.ref.issue ? "/" + NE(x.ref.issue) : ""} · ` : ""}not downloaded yet`;
    const c = x.c;
    if (c.sc) return `${scMark(c)} ${NE(scRef(c))}`;
    return [c.decision_date_bs ? NE(c.decision_date_bs.slice(0, 4)) : "", esc(benchNe(c) || ""), c.nkp_year ? `ने.का.प. ${NE(c.nkp_year)}${c.nkp_issue ? "/" + NE(c.nkp_issue) : ""}` : ""].filter(Boolean).join(" · ");
  }
  const firstPrinciple = (c) => (c && c.key_principle ? trunc(c.key_principle, 150) : "");

  // the list shows the current view's key precedents; while a cluster is being browsed it shows that cluster's
  let viewKeys = { ranked: [], n: 15 }, keyCluster = null;
  function showClusterKeys(cl) {
    if (!cl && !keyCluster) return;
    if (!cl) { renderKeyList(viewKeys.ranked, viewKeys.n); return; }
    renderKeyList(rankPrecedents(cl.members.filter((m) => m.c).map((m) => m.c)).filter((x) => x.topic > 0), 15, cl);
  }
  // a writ's subject is just the writ's name ("उत्प्रेषण ।", "परमादेश"): such cases look alike in the compact list,
  // so their party line is shown there too (as the page writes it)
  const GENERIC_SUBJ = /उत्प्रेषण|परमादेश|प्रतिषेध|बन्दी\s*प्रत्यक्षीकरण|अधिकार\s*पृच्छा|निषेधाज्ञा|आज्ञा\s*आदेश|^\s*रिट\s*[।.]?\s*$/;
  const genericSubject = (s) => GENERIC_SUBJ.test(s || "");
  function renderKeyList(ranked, n, cl) {
    keyCluster = cl || null;
    if (!cl) viewKeys = { ranked, n };
    $("keytitle").textContent = cl ? `Key precedents in cluster “${trunc(cl.label, 40)}”`
      : recentOn() ? "Most recent judgements" : TOOLS.sortTitle && TOOLS.sortTitle() ? TOOLS.sortTitle()
      : topicActive() ? "Key precedents" : "Most-cited precedents overall";      // (what was searched stands just above it)
    $("keyreset").classList.toggle("hidden", !cl);
    const where = cl ? "cluster" : "topic";
    // several with the same title (five times "चेक अनादर"): the compact list shows their parties too, to tell them apart
    const titles = new Map();
    for (const x of ranked.slice(0, n)) if (x.c) titles.set(x.c.subject, (titles.get(x.c.subject) || 0) + 1);
    const items = ranked.slice(0, n).map((x) => `
      <li class="${x.c ? "" : "ext"}" data-key="${x.key}" tabindex="0" title="Cited by ${x.topic} case(s) in this ${where}, ${x.all} in the whole database. Click to read.">
        <div class="kt">${pageLinked(x.c, `${nn(x.dn)} ${x.c ? esc(trunc(x.c.subject, 60)) : ""}`)}</div>
        ${x.c ? aboutLine(x.c) : ""}
        <div class="kr">${nkpRef(x.c, x.ref)}${x.c && x.c.decision_date_bs && !x.c.sc ? ` · ${NE(x.c.decision_date_bs.slice(0, 4))}` : ""}${x.c && benchNe(x.c) ? ` · ${esc(benchNe(x.c))}` : ""}</div>
        <div class="km"><i class="fam" style="background:${x.c ? catColour(x.c.categories[0] || "") : "transparent"}"></i>${keyMeta(x)}</div>
        <div class="kc${!cl && recentOn() && x.c ? " kdate" : ""}">${!cl && recentOn() && x.c ? `<span>decided</span><span class="dots"></span><b>${NE(decDate(x.c).replace("/00/00", "")) || "?"}</b>` : `<span>cited in ${where}</span><span class="dots"></span><b>${NE(x.topic)}</b>`}</div>
        ${x.c && x.c.party_line ? `<div class="kparty${genericSubject(x.c.subject) || titles.get(x.c.subject) > 1 ? " kgen" : ""}">${esc(x.c.party_line)}</div>` : ""}
        ${x.c ? (x.c.key_principle ? `<div class="kp" title="Click to expand">${esc(x.c.key_principle)}${x.c.kp_unmatched ? " (not matched word for word to the page)" : ""}</div>` : "") : `<div class="kr">not downloaded yet — click to ${EXT.fetchButton ? "fetch it" : "see who cites it"}</div>`}
      </li>`);
    if (items.length) items.splice(BELOW_AT, 0, `<li class="inlist"></li>`);
    if (ranked.length > n) items.push(`<li class="more" data-more="1" tabindex="0"><span>Show more ${!cl && recentOn() ? "judgements" : "precedents"}</span></li>`);
    $("keylist").innerHTML = items.join("") || `<li class="more">${cl ? "The cases in this cluster cite no precedents we could detect." : "No cases match this topic."}</li>`;
    if (!nothing) placeBelow();
    listed = { ranked, label: cl ? cl.label : topicActive() ? topicLabel().replace(/[“”]/g, "") : "", title: $("keytitle").textContent };
    for (const li of $("keylist").children) li.onkeydown = rowKey;
    for (const kp of $("keylist").querySelectorAll(".kp")) kp.onclick = (e) => { e.stopPropagation(); kp.classList.toggle("open"); };
    for (const li of $("keylist").children) li.onclick = (e) => {
      if (li.dataset.key && toNewTab(e, li)) return;
      if (li.dataset.more) { if (cl) { renderKeyList(ranked, n + 15, cl); return; } const t = $("topn"); if (t.value !== "all") { t.value = String(Math.min(100, +t.value + 15)); t.onchange(); } return; }
      const k = li.dataset.key; if (!k) return;
      clearTrail();   // picked from the list: a fresh start, not a step on from the open page
      if (k.startsWith("x:")) openExt(+k.slice(2)); else focusCase(+k);
    };
    markKeyList();
  }

  // ---- a result's title is a link to the judgement's own page. A plain click opens the case beside the map; Ctrl/⌘ click,
  // the middle button or a long press opens the page in a tab of its own, as links do
  function pageHref(c) { return `/c/${c.id}`; }
  function pageLinked(c, html) { return c ? `<a data-page="${c.id}" href="${pageHref(c)}" tabindex="-1">${html}</a>` : html; }
  function toNewTab(e, li) {
    const a = li.querySelector("a[data-page]"), on = e.target.closest("a[data-page]");
    if (!(e.ctrlKey || e.metaKey || e.shiftKey)) { if (on) e.preventDefault(); return false; }
    if (!on && a) { withResults(a); window.open(a.href, "_blank", "noopener"); }     // beside the title: the same
    return !!a;
  }
  function rowKey(e) {
    const li = e.currentTarget;
    if (e.key !== "Enter" || e.target !== li) return;       // (a link or a button inside does its own)
    if ((e.ctrlKey || e.metaKey) && li.querySelector("a[data-page]")) toNewTab(e, li); else li.click();
  }
  // the link takes along which list it stands in, so the page can lead to the result before and after and back to the
  // search (viewer.js). The last eight lists are kept, in this browser only
  let listed = null;
  function withResults(a) {
    const id = +a.dataset.page, at = listed ? listed.ranked.findIndex((x) => x.c && x.c.id === id) : -1;
    a.href = a.getAttribute("href").split("#")[0];
    if (at < 0 || at >= 1000) return;
    const ids = listed.ranked.slice(0, 1000).map((x) => (x.c ? x.c.id : 0)), h = searchPart(stateHash()), q = listed.label, sig = [q, h, ids.length, ids.slice(0, 30)].join();
    let all = [];
    try { all = JSON.parse(localStorage.getItem("nkp-lists") || "[]"); } catch (e) { /* start again */ }
    let x = all.find((y) => y.sig === sig);
    if (!x) x = { k: Date.now().toString(36), q, title: listed.title, h, ids, sig };
    try { localStorage.setItem("nkp-lists", JSON.stringify([x, ...all.filter((y) => y !== x)].slice(0, 8))); } catch (e) { return; }
    a.href += "#r=" + x.k;
  }
  for (const ev of ["pointerdown", "click", "keydown"]) document.addEventListener(ev, (e) => {
    const a = e.target.closest && e.target.closest("a[data-page]");
    if (a) withResults(a);
  }, true);
  function placeBelow() { const li = $("keylist").querySelector(".inlist"); if (li) li.append(below); }
  $("keyreset").onclick = () => showClusterKeys(null);
  // ------------------------------------------------------------------ graph data per mode
  const isRecent = (c) => { const n = +$("recentN").value || 0; return n > 0 && c.pub_order && c.pub_order > maxPub - n; };
  function colorKey(c) {
    const by = $("colorby").value;
    if (by === "category") return famOf(c.categories[0]);
    if (by === "kind") return kindOf(c) || "(none)";
    return c[by] != null ? String(c[by]) : "(none)";
  }
  function buildColors(list) {
    const keys = counts((c) => colorKey(c), list).map(([k]) => k);
    colorMap = new Map(keys.map((k, i) => [k, k === "(none)" ? T.ink3 : (i < PALETTE.length ? PALETTE[i] : T.ink3)]));
    if ($("colorby").value === "category") colorMap = new Map([...FAMILIES.map((f) => [f.k, T.fam[f.k]]), ["(none)", T.fam.none]]);
    if ($("colorby").value === "nkp_year") {
      const ys = keys.filter((k) => k !== "(none)").map(Number).sort((a, b) => a - b);
      // a hex blend from paper (old) to ink (new): the node glow re-tints the colour, so it must stay hex, not rgba()
      const hx = (h) => { h = h.replace("#", ""); if (h.length === 3) h = h.replace(/./g, "$&$&"); return [0, 2, 4].map((j) => parseInt(h.slice(j, j + 2), 16)); };
      const a = hx(T.paper), b = hx(T.ink);
      const mix = (t) => "#" + a.map((v, j) => Math.round(v + (b[j] - v) * t).toString(16).padStart(2, "0")).join("");
      ys.forEach((y, i) => colorMap.set(String(y), mix(0.25 + 0.75 * (i / Math.max(1, ys.length - 1)))));
    }
  }

  function dataTop(vis, ranked, n) {
    const top = ranked.slice(0, n);
    top.forEach((x, i) => { x.rank = i; });
    const nodes = [], links = [], have = new Set();
    const maxS = Math.max(1, ...top.map((x) => x.score));
    for (const x of top) {
      const node = x.c ? { id: x.c.id, kind: "case", c: x.c, key: true } : { id: "x:" + x.dn, kind: "ext", ref: x.ref, deg: x.all, key: true };
      node.prec = x; node.sz = 6 + 12 * Math.sqrt(x.score / maxS);
      nodes.push(node); have.add(node.id);
    }
    // a few of the topic cases that cite each key precedent, as small dots
    for (const x of top) {
      const tid = x.c ? x.c.id : "x:" + x.dn;
      const citers = x.citers.map((i) => byId.get(i)).sort((a, b) => (b.pub_order - a.pub_order)).slice(0, 6);
      for (const c of citers) {
        if (!have.has(c.id)) { nodes.push({ id: c.id, kind: "case", c, small: true }); have.add(c.id); }
        links.push({ source: c.id, target: tid, type: "cite" });
      }
    }
    // citations among the key precedents themselves (Graph options › Citations between cases)
    const seen = new Set(links.map((l) => l.source + ">" + l.target));
    if ($("e-cite").checked) for (const x of top) if (x.c) for (const k of x.c.cited) {
      const t = byDec.get(k.decision_no), tid = t ? t.id : "x:" + k.decision_no;
      if (have.has(tid) && !seen.has(x.c.id + ">" + tid)) { links.push({ source: x.c.id, target: tid, type: "cite" }); seen.add(x.c.id + ">" + tid); }
    }
    // Graph options › Link cases sharing a judge / section / act / institution / principle tag: between the key precedents
    addShared(nodes.filter((nd) => nd.kind === "case" && nd.key), nodes, links);
    return { nodes, links };
  }
  // one hub node per shared judge, section, act, institution or principle tag that two or more of the cases have
  function addShared(cases, nodes, links) {
    const hubKinds = [["judge", "e-judge", (c) => c.judges], ["prov", "e-prov", (c) => c.provisions], ["act", "e-act", (c) => c.acts],
                      ["inst", "e-inst", instNames], ["prin", "e-prin", (c) => c.principle_tags]];
    for (const [kind, box, get] of hubKinds) {
      if (!$(box).checked) continue;
      const groups = new Map();
      for (const n of cases) for (const v of get(n.c) || []) { if (!groups.has(v)) groups.set(v, []); groups.get(v).push(n.id); }
      for (const [v, ids] of groups) {
        if (ids.length < 2) continue;
        const hid = `e:${kind}:${v}`;
        nodes.push({ id: hid, kind: "ent", ent: kind, label: v, deg: ids.length });
        for (const i of ids) links.push({ source: i, target: hid, type: kind });
      }
    }
  }
  // Older precedents and Hide non-matching only change the "all cases" view: greyed out elsewhere
  function syncGraphOptions() {
    const all = mode === "all";
    for (const id of ["e-ext", "hide"]) { $(id).disabled = !all; $(id).closest("label").classList.toggle("off", !all); }
    $("go-allnote").classList.toggle("hidden", all);
  }

  const ALL_CAP = 3000;
  let allCapped = 0;
  function dataAll(vis) {
    // ~11k judgements are too many to draw one by one: keep the most-cited / most recent ALL_CAP and say so
    allCapped = 0;
    if (vis.length > ALL_CAP) {
      allCapped = vis.length;
      vis = vis.slice().sort((a, b) => recentOn() ? newerFirst(a, b) : ((citeAll.get(b.decision_no) || 0) - (citeAll.get(a.decision_no) || 0)) || (b.pub_order - a.pub_order)).slice(0, ALL_CAP);
    }
    const hide = $("hide").checked || filterActive();   // a filter always hides what doesn't match
    const visSet = new Set(vis.map((c) => c.id));
    const shown = hide ? vis : CASES;
    const nodes = shown.map((c) => ({ id: c.id, kind: "case", c, dim: !visSet.has(c.id) }));
    const links = [], nodeIds = new Set(nodes.map((n) => n.id)), ext = new Map();
    for (const n of nodes) for (const k of n.c.cited) {
      const t = byDec.get(k.decision_no);
      if (t && nodeIds.has(t.id)) { if ($("e-cite").checked) links.push({ source: n.id, target: t.id, type: "cite" }); }
      else if (!t && $("e-ext").checked && !n.dim && !filterActive()) {
        const xid = "x:" + k.decision_no;
        if (!ext.has(xid)) ext.set(xid, { id: xid, kind: "ext", ref: k, deg: 0 });
        ext.get(xid).deg++;
        links.push({ source: n.id, target: xid, type: "cite" });
      }
    }
    const minDeg = vis.length <= 40 ? 1 : 2;
    for (const [xid, x] of ext) if (x.deg < minDeg) ext.delete(xid);
    const keep = links.filter((l) => !(typeof l.target === "string" && !ext.has(l.target)));
    nodes.push(...ext.values());
    addShared(nodes.filter((n) => n.kind === "case" && !n.dim), nodes, keep);
    return { nodes, links: keep };
  }

  // ---- Focus view layout: each kind of neighbour gets its own wedge around the centre, always in the same direction
  // (a case: judges up, acts right, citations below, institutions left), the most important nearest the centre.
  // A wedge shows its top few; its "+N more" chip opens the rest (WOPEN), "Show fewer" closes it again.
  let WEDGES = [], WBOX = [], WOPEN = new Set(), WHOVER = null;
  const entCount = new Map();
  const entDeg = (type, v) => {
    const k = type + "|" + v + "|" + CASES.length;
    if (!entCount.has(k)) entCount.set(k, casesOfEntity(type, v).length);
    return entCount.get(k);
  };
  // neighbourhood graph around a case or an entity; every neighbour carries its wedge (wg) and importance (ws)
  function dataFocus(f) {
    const nodes = [], links = [], have = new Map(), tot = {};
    const addN = (n) => { if (!have.has(n.id)) { have.set(n.id, n); nodes.push(n); } return have.get(n.id); };
    const ent = (type, v, extra = {}) => addN({ id: `e:${type}:${v}`, kind: "ent", ent: type, label: v, deg: 1, ...extra });
    const caseN = (c, extra = {}) => addN({ id: c.id, kind: "case", c, ...extra });
    const link = (a, b, type) => links.push({ source: a, target: b, type });
    const nCited = (c) => (citedBy.get(c.id) || []).length;
    if (f.type === "case") {
      const c = byId.get(f.key);
      const ctr = caseN(c, { centre: true, sz: 16 });
      for (const j of c.judges) { const d = entDeg("judge", j); link(ctr.id, ent("judge", j, { deg: d, wg: "judge", ws: d }).id, "judge"); }
      const acts = new Map();
      for (const p of c.provisions.slice(0, 14)) { const a = actOf(p); if (!acts.has(a)) acts.set(a, []); acts.get(a).push(p); }
      for (const a of c.acts) if (!acts.has(a) && acts.size < 12) acts.set(a, []);
      for (const [a, ps] of acts) {
        const d = entDeg("act", a), an = ent("act", a, { deg: d, wg: "act", ws: ps.length * 1e5 + d });
        link(ctr.id, an.id, "act");
        for (const p of ps.slice(0, 4)) link(an.id, ent("prov", p, { sz: 4, wp: an.id }).id, "prov");
      }
      for (const i of c.institutions) { const d = entDeg("inst", i.name); link(ctr.id, ent("inst", i.name, { role: i.role, deg: d, wg: "inst", ws: d }).id, "inst"); }
      for (const k of c.cited) {
        const t = byDec.get(k.decision_no), w = citeAll.get(k.decision_no) || 0;
        const n = t ? caseN(t, { wg: "cite", ws: w }) : addN({ id: "x:" + k.decision_no, kind: "ext", ref: k, deg: w || 1, wg: "cite", ws: w });
        link(ctr.id, n.id, "cite");
      }
      for (const i of citedBy.get(c.id) || []) { const t = byId.get(i); link(caseN(t, { wg: "citedby", ws: nCited(t) * 1e5 + (t.pub_order || 0) }).id, ctr.id, "cite"); }
      for (const b of BUL.ofCase ? BUL.ofCase(c.id) : []) link(addN({ id: "b:" + b.id, kind: "bul", b, wg: "bul", ws: 1 }).id, ctr.id, "bul");
      return layoutWedges(f, { nodes, links }, tot);
    }
    if (f.type === "ext") {
      const ref = extRef.get(f.key) || { decision_no: f.key };
      const ctr = addN({ id: "x:" + f.key, kind: "ext", ref, deg: citeAll.get(f.key) || 1, centre: true, sz: 14 });
      const all = CASES.filter((c) => c.cited.some((k) => k.decision_no === f.key)).sort((a, b) => nCited(b) - nCited(a) || b.pub_order - a.pub_order);
      const citers = all.slice(0, 60);
      tot.citer = all.length;
      for (const c of citers) link(caseN(c, { wg: "citer", ws: nCited(c) * 1e5 + (c.pub_order || 0) }).id, ctr.id, "cite");
      const acts = notGeneric(counts((c) => c.acts, citers));
      tot.act = acts.length;
      for (const [a, k] of acts.slice(0, WOPEN.has("act") ? 20 : 8)) {
        const an = ent("act", a, { deg: k, wg: "act", ws: k }); link(ctr.id, an.id, "act");
        for (const c of citers) if (c.acts.includes(a)) link(c.id, an.id, "act-weak");
      }
      return layoutWedges(f, { nodes, links }, tot);
    }
    // entity focus
    const cases = casesOfEntity(f.type, f.key);
    const ctr = ent(f.type, f.key, { centre: true, sz: 16 });
    const ranked = rankPrecedents(cases);
    const keySet = new Set(ranked.slice(0, 40).map((x) => x.key));
    const shown = cases.slice().sort((a, b) => (keySet.has(b.id) - keySet.has(a.id)) || (b.pub_order - a.pub_order)).slice(0, 60);
    tot.case = cases.length;
    shown.forEach((c, i) => {
      const role = f.type === "inst" ? (c.institutions.find((x) => x.name === f.key) || {}).role : null;
      link(caseN(c, { role, wg: "case", ws: -i }).id, ctr.id, f.type);
    });
    const rel = relatedEntities(f.type, f.key, cases);
    for (const [type, list] of Object.entries(rel)) {
      tot[type] = list.length;
      for (const [v, n] of list.slice(0, WOPEN.has(type) ? 20 : 8)) {
        const en = ent(type, v, { deg: n, wg: type, ws: n });
        link(ctr.id, en.id, type);
        for (const c of shown) if (entityValues(type, c).includes(v)) link(c.id, en.id, type + "-weak");
      }
    }
    return layoutWedges(f, { nodes, links }, tot);
  }
  // cap each wedge, then give every neighbour its place (wx, wy) on rows of arcs inside its wedge
  function layoutWedges(f, data, tot) {
    const spec = f.type === "case" ? [["judge", "Judges"], ["act", "Acts & sections"], ["cite", "Cites"], ["citedby", "Cited by"], ["bul", "Court's summary"], ["inst", "Institutions"]]
      : f.type === "ext" ? [["citer", "Cases citing it"], ["act", "Acts they share"]]
      : [["case", "Cases"], ["judge", "Judges"], ["act", "Acts"], ["prov", "Sections"]];
    const homeAng = f.type === "case" ? -Math.PI / 2 : Math.PI / 2;   // the first wedge's direction: judges up, or cases down
    const ctr = data.nodes.find((n) => n.centre);
    const drop = new Set(), groups = [];
    for (const [g, title] of spec) {
      const ms = data.nodes.filter((n) => n.wg === g && !n.centre).sort((a, b) => b.ws - a.ws);
      if (!ms.length) continue;
      const big = g === "case" || g === "citer", cap = WOPEN.has(g) ? Infinity : big ? 15 : 6;
      for (const n of ms.slice(cap)) drop.add(n.id);
      groups.push({ g, title, ms: ms.slice(0, cap), total: Math.max(tot[g] || 0, ms.length) });
    }
    for (const n of data.nodes) if (n.wp && drop.has(n.wp)) drop.add(n.id);
    data.nodes = data.nodes.filter((n) => !drop.has(n.id));
    data.links = data.links.filter((l) => !drop.has(l.source) && !drop.has(l.target));
    // wedge widths follow how much each holds (a lone judge still gets room for its name)
    const gap = 0.1, weight = (gr) => Math.pow(Math.max(2, gr.ms.length), 0.75);
    const sum = groups.reduce((s, gr) => s + weight(gr), 0), avail = 2 * Math.PI - gap * groups.length;
    const R0 = (ctr ? radius(ctr) : 16) + 72;
    let a = homeAng - (groups.length ? (avail * weight(groups[0])) / sum / 2 : 0);
    WEDGES = [];
    for (const gr of groups) {
      const w = (avail * weight(gr)) / sum, a0 = a + 0.03, a1 = a + w - 0.03, mid = a + w / 2;
      a += w + gap;
      const sz = Math.max(...gr.ms.map((n) => radius(n)));
      const withProv = gr.g === "act" && f.type === "case";
      const step = Math.max(36, 2 * sz + 18), rowGap = withProv ? 74 : Math.max(42, 2 * sz + 16);
      let r = R0, i = 0, last = R0;
      while (i < gr.ms.length) {
        const fit = Math.max(1, Math.floor(((a1 - a0) * r) / step) + 1), row = gr.ms.slice(i, i + fit);
        const span = row.length > 1 ? Math.min(a1 - a0, ((row.length - 1) * step) / r) : 0;
        row.forEach((n, j) => {
          const t = row.length > 1 ? mid - span / 2 + (span * j) / (row.length - 1) : mid;
          n.wx = r * Math.cos(t); n.wy = r * Math.sin(t); n.wr = i + j; n.wa = t; n.wrad = r;
        });
        last = r; i += fit; r += rowGap;
      }
      if (withProv) {   // the top acts' sections sit just outside them, fanned along the same direction
        const off = new Set();
        for (const an of gr.ms) {
          const ps = data.nodes.filter((n) => n.wp === an.id);
          if (an.wr >= 3) { for (const p of ps) off.add(p.id); continue; }
          ps.forEach((p, j) => {
            const t = an.wa + (j - (ps.length - 1) / 2) * (30 / (an.wrad + 34));
            p.wx = (an.wrad + 34) * Math.cos(t); p.wy = (an.wrad + 34) * Math.sin(t); p.wr = an.wr + 0.5;
          });
        }
        data.nodes = data.nodes.filter((n) => !off.has(n.id));
        data.links = data.links.filter((l) => !off.has(l.source) && !off.has(l.target));
        last += 34;
      }
      WEDGES.push({ g: gr.g, title: gr.title, ang: mid, r: last + sz + 22, shown: gr.ms.length, total: gr.total, open: WOPEN.has(gr.g) });
    }
    return data;
  }
  // a wedge's chips: open it fully, close it, or (a judge's 1,000 cases) list them all in the panel
  function wedgeChips(w) {
    const out = [], hidden = w.total - w.shown;
    // opening or closing a wedge is the same view: the camera stays where the reader put it, if they moved it
    if (!w.open && hidden > 0) out.push({ t: `+${NE(hidden)} more`, go: () => { WOPEN.add(w.g); keepCamOnce = userPannedAt > fitSince; refresh(); } });
    if (w.open) out.push({ t: "Show fewer", go: () => { WOPEN.delete(w.g); keepCamOnce = userPannedAt > fitSince; refresh(); } });
    if (w.open && hidden > 0 && focus) {
      const list = focus.type === "ext" && w.g === "citer" ? () => openExt(focus.key) : ENT[focus.type] && w.g === "case" ? () => openEntity(focus.type, focus.key) : null;
      if (list) out.push({ t: `All ${NE(w.total)} in the list →`, go: list });
    }
    return out;
  }
  function drawWedges(ctx, scale) {
    WBOX = [];
    if (mode !== "focus" || !WEDGES.length) return;
    const fs = (LZ * 11.5) / scale, cs = (LZ * 10.5) / scale;
    ctx.textBaseline = "middle";
    for (const w of WEDGES) {
      const c = Math.cos(w.ang), s = Math.sin(w.ang), x = w.r * c, y = w.r * s;
      const align = Math.abs(c) < 0.35 ? "center" : c > 0 ? "left" : "right";
      const head = `${w.title} · ${NE(w.total)}`;
      ctx.textAlign = align;
      ctx.font = `700 ${fs}px ${DISPLAY}`;
      ctx.globalAlpha = highlight.size ? 0.55 : 1;
      ctx.lineJoin = "round"; ctx.lineWidth = fs * 0.35; ctx.strokeStyle = rgba(T.paper, 0.9); ctx.strokeText(head, x, y);
      ctx.fillStyle = T.ink2; ctx.fillText(head, x, y);
      // chips under the heading, side by side
      ctx.font = `600 ${cs}px ${DISPLAY}`;
      const chips = wedgeChips(w), padX = 7 / scale, h = cs + 8 / scale, gapX = 5 / scale;
      const ws = chips.map((ch) => ctx.measureText(ch.t).width + 2 * padX);
      const total = ws.reduce((p, q) => p + q, 0) + gapX * Math.max(0, chips.length - 1);
      let cx = align === "center" ? x - total / 2 : align === "left" ? x : x - total;
      const cy = y + fs * 0.6 + 4 / scale;
      ctx.textAlign = "center";
      chips.forEach((ch, i) => {
        const bx = { x0: cx, x1: cx + ws[i], y0: cy, y1: cy + h, go: ch.go, k: w.g + i };
        const hot = WHOVER === bx.k;
        ctx.globalAlpha = 1;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(bx.x0, bx.y0, ws[i], h, h / 2); else ctx.rect(bx.x0, bx.y0, ws[i], h);
        ctx.fillStyle = hot ? T.surface : T.paper; ctx.fill();
        ctx.lineWidth = 1 / scale; ctx.strokeStyle = hot ? T.ink2 : T.ruleStrong; ctx.stroke();
        ctx.fillStyle = T.ink; ctx.fillText(ch.t, cx + ws[i] / 2, cy + h / 2 + 0.5 / scale);
        WBOX.push(bx);
        cx += ws[i] + gapX;
      });
    }
    ctx.globalAlpha = 1;
  }
  const wedgeChipAt = (e) => {
    if (mode !== "focus" || !WBOX.length) return null;
    const r = el.getBoundingClientRect(), p = Graph.screen2GraphCoords(e.clientX - r.left, e.clientY - r.top);
    return WBOX.find((b) => p.x >= b.x0 && p.x <= b.x1 && p.y >= b.y0 && p.y <= b.y1) || null;
  };

  // ------------------------------------------------------------------ entities
  function entityValues(type, c) {
    if (type === "judge") return c.judges;
    if (type === "act") return c.acts;
    if (type === "prov") return c.provisions;
    if (type === "inst") return instNames(c);
    if (type === "prin") return c.principle_tags;
    return [];
  }
  const casesOfEntity = (type, v) => CASES.filter((c) => entityValues(type, c).includes(v));
  const notGeneric = (list) => list.filter(([a]) => !GENERIC_ACTS.some((g) => a.startsWith(g)));
  function relatedEntities(type, v, cases) {
    const without = (list) => list.filter(([x]) => x !== v);
    if (type === "judge") return { judge: without(counts((c) => c.judges, cases)), act: notGeneric(counts((c) => c.acts, cases)) };
    if (type === "act") return { prov: counts((c) => c.provisions.filter((p) => actOf(p) === v), cases), judge: counts((c) => c.judges, cases) };
    if (type === "prov") return { act: [[actOf(v), cases.length]], judge: counts((c) => c.judges, cases) };
    if (type === "inst") return { judge: counts((c) => c.judges, cases), act: notGeneric(counts((c) => c.acts, cases)) };
    return {};
  }

  // ------------------------------------------------------------------ gravity
  function computeGravity(nodes) {
    const cases = nodes.filter((n) => n.kind === "case" && !n.dim);
    for (const n of nodes) { n.w = 0; n.wn = 0; n.centres = null; }
    G.centres = [];
    if (!G.picked.size || mode === "focus") {
      G.maxW = 1; CL.list = []; CL.byNode = new Map();
      if (mode === "all" && cases.length > 1500 && !clFocus) computeClusters(nodes, ["cat"]);   // big views group by topic so they can collapse (not inside a focused cluster: spread out)
      gravNote(cases);
      return;
    }
    const visIds = new Set(cases.map((n) => n.c.id));
    for (const f of G.picked) {
      const get = GF[f].get, groups = new Map();
      for (const n of cases) for (const v of [].concat(get(n.c) || [])) { if (!v) continue; if (!groups.has(v)) groups.set(v, []); groups.get(v).push(n); }
      if (f === "cite") for (const n of cases) n.w += n.c.cited.length + (citedBy.get(n.c.id) || []).filter((x) => visIds.has(x)).length;
      else for (const n of cases) {
        const others = new Set();
        for (const v of [].concat(get(n.c) || [])) for (const m of groups.get(v) || []) if (m !== n) others.add(m.id);
        n.w += others.size;
      }
      // inside a focused cluster, the value every case shares (the cluster's own, usually) can't tell them apart:
      // leave it out, so the cases group by what else they have in common
      const shared = [...groups.entries()].filter(([, ms]) => ms.length >= 2 && !(clFocus && ms.length === cases.length)).sort((a, b) => b[1].length - a[1].length).slice(0, 150);
      for (const [v, members] of shared) {
        let lab = v;
        if (f === "cite") { const t = byDec.get(+v.slice(1)); lab = `नि.नं. ${NE(v.slice(1))}${t ? " " + t.subject : ""}`; }
        else if (f === "year") lab = `साल ${NE(v)}`;
        const ctr = { f, v, label: lab, members, x: 0, y: 0 };
        G.centres.push(ctr);
        for (const m of members) (m.centres || (m.centres = [])).push(ctr);
      }
    }
    const ws = cases.map((n) => n.w);
    G.maxW = Math.max(1, ...ws); const minW = Math.min(G.maxW, ...ws);
    for (const n of cases) n.wn = G.maxW > minW ? (n.w - minW) / (G.maxW - minW) : 0.5;
    // inside a focused cluster the groups get places of their own, biggest in the middle, spaced for their sizes:
    // the global places (one per value across all cases) left the few sub-groups shown here bunched together
    const anchors = clFocus ? localAnchors(G.centres) : anchorLayout();
    G.centres.forEach((c, i) => {
      const a = anchors.get(c.f + "|" + c.v) || { x: 0, y: 0 };
      c.ax = a.x; c.ay = a.y;
      if (mode === "focus") {  // in a focus view each value becomes a direction around the centre
        const th = a.x || a.y ? Math.atan2(a.y, a.x) : i * 2.399963;
        c.ax = 165 * Math.cos(th); c.ay = 165 * Math.sin(th);
      }
      c.x = c.ax; c.y = c.ay;
    });
    G.centres.sort((a, b) => b.members.length - a.members.length);
    computeClusters(nodes);
    gravNote(cases);
  }
  // a line under the Group by choices saying what the grouping did, so a choice never looks like it did nothing
  function gravNote(cases) {
    const el = $("g-note");
    if (!el) return;
    let msg = "";
    if (G.picked.size && mode === "focus") msg = "Grouping is paused in a focus view, which keeps its own fixed layout. Go Back to see the groups.";
    else if (!G.picked.size && clFocus) msg = "These cases are spread out, ungrouped. Pick a factor to group them, one at a time inside a cluster; Back brings your earlier grouping back.";
    else if (G.picked.size && clFocus && CL.list.length) msg = `${NE(CL.list.length)} group(s) inside this cluster. Inside a cluster you group by one factor at a time; Back brings your other factors back.`;
    else if (G.picked.size && clFocus) msg = "No groups of 3 or more inside this cluster by this factor. Try another one (one at a time inside a cluster).";
    else if (G.picked.size) {
      const fs = [...G.picked].filter((f) => f !== "cite");
      const has = cases.filter((n) => fs.some((f) => [].concat(GF[f].get(n.c) || []).some(Boolean))).length;
      const cover = fs.length ? ` ${NE(has)} of the ${NE(cases.length)} cases on the graph have a value to group by.` : "";
      msg = CL.list.length ? `${NE(CL.list.length)} group(s) of 3 or more cases.${has < cases.length / 2 ? cover : ""}`
        : `No groups: too few cases on the graph share a value.${cover} Try another factor, or show more cases.`;
    }
    el.textContent = msg; el.classList.toggle("hidden", !msg);
  }
  let anchorCache = { key: "", map: new Map() };
  function localAnchors(centres) {
    const order = centres.slice().sort((a, b) => b.members.length - a.members.length), map = new Map();
    const avg = order.reduce((t, c) => t + c.members.length, 0) / Math.max(1, order.length);
    const spacing = 3.4 * (40 + 16 * Math.sqrt(avg));
    order.forEach((c, i) => { const r = spacing * Math.sqrt(i + 0.5), th = i * 2.399963; map.set(c.f + "|" + c.v, { x: r * Math.cos(th), y: r * Math.sin(th) }); });
    G.looseR = spacing * (Math.sqrt(order.length + 0.5) + 1.2);   // cases in none of these groups wait on a ring outside them
    return map;
  }
  function anchorLayout() {
    const key = [...G.picked].sort().join(",") + "|" + CASES.length;
    if (anchorCache.key === key) return anchorCache.map;
    const all = [];
    for (const f of G.picked) {
      const cnt = new Map();
      for (const c of CASES) for (const v of [].concat(GF[f].get(c) || [])) if (v) cnt.set(v, (cnt.get(v) || 0) + 1);
      for (const [v, n] of cnt) if (n >= 2) all.push({ k: f + "|" + v, n });
    }
    all.sort((a, b) => b.n - a.n);
    const top = all.slice(0, 1500);
    const avg = top.reduce((s, a) => s + a.n, 0) / Math.max(1, top.length);
    const spacing = 1.4 * (40 + 16 * Math.sqrt(avg)), map = new Map();
    top.forEach((a, i) => { const r = spacing * Math.sqrt(i + 0.5), th = i * 2.399963; map.set(a.k, { x: r * Math.cos(th), y: r * Math.sin(th) }); });
    anchorCache = { key, map };
    return map;
  }
  const mass = (n) => 1 + 5 * (n.wn || 0) * G.weight;
  function clusterForce() {
    let ns = [];
    const f = (alpha) => {
      if (!G.centres.length || !G.pull) return;
      const e = G.ease * G.ease * (3 - 2 * G.ease);   // smoothstep: new centres slide in from where their cases are
      for (const c of G.centres) {
        let sx = 0, sy = 0, sw = 0;
        for (const m of c.members) { const w = 1 + 6 * (m.wn || 0) * G.weight; sx += m.x * w; sy += m.y * w; sw += w; }
        const cx = sx / sw, cy = sy / sw, a = Math.min(0.9, 0.3 + 0.2 * G.pull) * e;   // stronger pull = centres hold their places = well-separated clusters
        c.x = a * c.ax + (1 - a) * cx; c.y = a * c.ay + (1 - a) * cy;
      }
      const k = 0.22 * G.pull * alpha * (0.15 + 0.85 * e);
      for (const n of ns) {
        if (!n.centres) {
          // inside a focused cluster, the cases in none of its groups step out to a ring around them, so the groups
          // stand apart instead of drowning in one crowd
          if (clFocus && G.looseR && n.kind === "case" && n.x != null) {
            const d = Math.hypot(n.x, n.y) || 1, t = (G.looseR - d) * k * 0.5;
            n.vx += (n.x / d) * t; n.vy += (n.y / d) * t;
          }
          continue;
        }
        let tx = 0, ty = 0;
        for (const c of n.centres) { tx += c.x; ty += c.y; }
        tx /= n.centres.length; ty /= n.centres.length;
        const m = Math.sqrt(mass(n));
        n.vx += (tx - n.x) * k / m; n.vy += (ty - n.y) * k / m;
      }
      separateClusters(alpha, e);
    };
    f.initialize = (x) => { ns = x; };
    return f;
  }
  // keep clusters apart: two clusters whose discs overlap (plus a clear gap) push their cases away from each other,
  // the smaller one moving more, so each cluster ends up as its own island that is easy to point at
  function separateClusters(alpha, e) {
    if (CL.list.length < 2 || CL.implicit || mode === "focus" || CL.k > 0.5) return;
    const cs = [];
    for (const cl of CL.list) {
      let x = 0, y = 0, n = 0;
      for (const m of cl.members) if (m.x != null) { x += m.x; y += m.y; n++; }
      if (!n) continue;
      x /= n; y /= n;
      let r2 = 0; for (const m of cl.members) if (m.x != null) r2 += (m.x - x) ** 2 + (m.y - y) ** 2;
      cs.push({ cl, x, y, n, r: 1.25 * Math.sqrt(r2 / n) + 10, dx: 0, dy: 0 });
    }
    const gap = 48;
    for (let i = 0; i < cs.length; i++) for (let j = i + 1; j < cs.length; j++) {
      const a = cs[i], b = cs[j];
      let dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy);
      const min = a.r + b.r + gap;
      if (d >= min) continue;
      if (d < 1e-3) { dx = Math.cos(i + j); dy = Math.sin(i + j); d = 1; }
      const over = (min - d) / d, wa = b.n / (a.n + b.n), wb = 1 - wa;
      a.dx -= dx * over * wa; a.dy -= dy * over * wa; b.dx += dx * over * wb; b.dy += dy * over * wb;
    }
    const k = 0.12 * alpha * e * Math.min(1.5, 0.4 + G.pull);
    const ctrOf = new Map(G.centres.map((c) => [c.f === "cluster" ? c.v : c.f + "|" + c.v, c]));
    for (const c of cs) {
      if (!c.dx && !c.dy) continue;
      let vx = c.dx * k, vy = c.dy * k; const s = Math.hypot(vx, vy);
      if (s > 6) { vx *= 6 / s; vy *= 6 / s; }
      for (const m of c.cl.members) { m.vx += vx; m.vy += vy; }
      // move the cluster's gravity anchor too, so the cluster pull holds the new, separate place
      const ctr = ctrOf.get(c.cl.key);
      if (ctr && ctr.ax != null) {
        let ax = c.dx * 0.06 * e, ay = c.dy * 0.06 * e; const sa = Math.hypot(ax, ay);
        if (sa > 4) { ax *= 4 / sa; ay *= 4 / sa; }
        ctr.ax += ax; ctr.ay += ay;
      }
    }
  }
  function inertiaForce() {
    let ns = [];
    const keep = 0.6;
    const f = () => {
      const calm = G.calm > 0 ? 0.55 : 1;
      if (G.calm > 0) G.calm--;
      if (WARM.on) { WARM.t1 = performance.now(); if (++WARM.n === 1) WARM.t0 = WARM.t1; }
      if (G.ease < 1) G.ease = Math.min(1, G.ease + 1 / 70);
      if (G.fadeT > 0) G.fadeT = Math.max(0, G.fadeT - 1 / 40);
      for (const n of ns) {
        const m = mass(n), px = (n._pvx || 0) * keep, py = (n._pvy || 0) * keep;
        n.vx = (px + (n.vx - px) / m) * calm; n.vy = (py + (n.vy - py) / m) * calm;
        const sp = Math.hypot(n.vx, n.vy);   // speed limit keeps extreme slider settings stable
        if (sp > 24) { n.vx *= 24 / sp; n.vy *= 24 / sp; }
        if (!Number.isFinite(n.vx) || !Number.isFinite(n.vy)) { n.vx = 0; n.vy = 0; }
        n._pvx = n.vx; n._pvy = n.vy;
      }
    };
    f.initialize = (x) => { ns = x; };
    return f;
  }
  function gravity(k) {
    let ns = [];
    // a case held by a gravity centre feels only a little of the pull to the middle: otherwise the heaviest cases of
    // every cluster sink into one dense core and the clusters smear into each other
    const f = (alpha) => { for (const n of ns) { if (n.wx != null && mode === "focus") continue; const kk = k * (n.centres && G.pull ? 0.15 : 1 + 2 * (n.wn || 0) * G.weight) * alpha; n.vx -= n.x * kk; n.vy -= n.y * kk; } };
    f.initialize = (x) => { ns = x; };
    return f;
  }
  // focus mode: pin the centre and arrange each kind of neighbour on its own ring
  function ringForce() {
    let ns = [];
    const R = { case: 165, ext: 205, judge: 85, act: 110, prov: 175, inst: 125, prin: 125 };
    const f = (alpha) => {
      if (mode !== "focus") { for (const n of ns) if (n.fx != null) { n.fx = null; n.fy = null; } return; }
      for (const n of ns) {
        if (n.centre) { n.fx = 0; n.fy = 0; continue; }
        if (n.wx != null) { n.vx += (n.wx - n.x) * 0.3; n.vy += (n.wy - n.y) * 0.3; continue; }   // its place in its wedge
        const r = n.kind === "ent" ? R[n.ent] : R[n.kind] || 150;
        const d = Math.hypot(n.x, n.y) || 1, k = (r - d) / d * 0.2 * alpha;
        n.vx += n.x * k; n.vy += n.y * k;
      }
    };
    f.initialize = (x) => { ns = x; };
    return f;
  }
  // big circles must not sit on top of each other (the opening view used to be one overlapping blob):
  // push apart any two drawn circles that overlap. Small views only; the all-cases view has its own spacing.
  function collideForce() {
    let ns = [];
    const f = (alpha) => {
      if (mode === "all" || ns.length > 400) return;
      for (let i = 0; i < ns.length; i++) {
        const a = ns[i]; if (a.x == null) continue;
        const ra = (a._r || radius(a)) + 4;
        for (let j = i + 1; j < ns.length; j++) {
          const b = ns[j]; if (b.x == null) continue;
          const rb = (b._r || radius(b)) + 4, dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy, min = ra + rb;
          if (d2 >= min * min) continue;
          const d = Math.sqrt(d2) || 0.01, push = ((min - d) / d) * 0.5 * Math.min(1, alpha * 4 + 0.2);
          const ux = dx * push, uy = dy * push;
          if (a.fx == null) { a.x -= ux; a.y -= uy; }
          if (b.fx == null) { b.x += ux; b.y += uy; }
        }
      }
    };
    f.initialize = (nodes) => { ns = nodes.filter((n) => !n.small); };
    return f;
  }
  function applyForces() {
    const deg = new Map();
    for (const l of Graph.graphData().links) for (const e of [id(l.source), id(l.target)]) deg.set(e, (deg.get(e) || 0) + 1);
    const wn = (x) => (typeof x === "object" ? x.wn || 0 : 0);
    // in the all-cases view, cases held in a cluster repel each other less, so a cluster stays a compact island
    const sep = (n) => (mode === "all" && n.centres && G.pull ? 0.35 : 1);
    Graph.d3Force("charge").strength((n) => (mode === "focus" ? (n.wx != null ? -4 : -70) : mode === "top" ? (n.key ? -180 : -20) : -60) * sep(n) * (1 + 1.5 * (n.wn || 0) * Math.min(G.weight, 1.5)));
    // with gravity clusters on, a link that crosses from one cluster to another (or to a shared, unclustered precedent)
    // is only a weak tie: otherwise citations drag members out of their cluster and the clusters smear together
    const byId2 = new Map(Graph.graphData().nodes.map((n) => [n.id, n]));
    const clOf = (x) => CL.byNode.get(typeof x === "object" ? x : byId2.get(x));
    const cross = (l) => {
      if (mode !== "all" || !G.pull || CL.implicit || CL.list.length < 2) return 1;
      const a = clOf(l.source), b = clOf(l.target);
      return a && b ? (a === b ? 1 : 0.06) : a || b ? 0.1 : 1;
    };
    const placed = (x) => typeof x === "object" && (x.wx != null || x.centre);
    Graph.d3Force("link").strength((l) => (mode === "focus" && placed(l.source) && placed(l.target) ? 0 : l.type && l.type.endsWith("-weak") ? 0.01 : 1 / Math.min(deg.get(id(l.source)) || 1, deg.get(id(l.target)) || 1)) *
      (1 + Math.max(wn(l.source), wn(l.target)) * G.weight) * cross(l));
    Graph.d3Force("link").distance((l) => (mode === "top" ? 28 : l.type === "cite" ? 40 : 55));
  }

  // ------------------------------------------------------------------ render
  // colours come from the CSS theme (paper / ink); re-read when the theme changes
  let T = {};
  function readTheme() {
    const cs = getComputedStyle(document.documentElement);
    const v = (k) => cs.getPropertyValue(k).trim();
    T = { paper: v("--paper"), surface: v("--surface"), ink: v("--ink"), ink2: v("--ink-2"), ink3: v("--ink-3"), rule: v("--rule"),
          ruleStrong: v("--rule-strong"), grid: v("--grid"), red: v("--red"), olive: v("--olive"), oliveSoft: v("--olive-soft"),
          dark: document.documentElement.dataset.theme === "ink" };
    // One palette per theme, same colour code as the original (same hue order per topic, gold judges,
    // teal acts, blue sections, purple institutions, gold "recent" ring) but tuned to the theme:
    // paper = muted printed-ink tones of even lightness (~3:1 or better on the cream page),
    // ink = lifted, desaturated versions that glow gently on charcoal.
    const P = NODE_COLOURS[T.dark ? "ink" : "paper"];
    PALETTE.length = 0; PALETTE.push(...P.topics);
    for (const k of ["judge", "act", "prov", "inst", "prin"]) ENT[k].color = P[k];
    Object.assign(T, { gold: P.gold, extKey: P.extKey, ext: P.ext, citer: P.citer, fam: P.fam });
    // share them with the stylesheet (law highlights, institution markers, legend, badges)
    const root = document.documentElement.style;
    root.setProperty("--c-judge", P.judge); root.setProperty("--c-act", P.act); root.setProperty("--c-sec", P.prov);
    root.setProperty("--c-inst", P.inst); root.setProperty("--gold", P.gold);
    T.nnBg = T.dark ? "#6A5214" : "#F2D477";          // decision-number badge (marker highlight)
    T.nnInk = T.dark ? "#FFF1C9" : "#1C1B19";
  }
  const rgba = (hex, a) => {
    const h = hex.replace("#", "");
    if (h.length < 6) return hex;
    return `rgba(${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)},${a})`;
  };
  readTheme();
  const el = $("graph");
  const hl = (l) => highlight.size && highlight.has(id(l.source)) && highlight.has(id(l.target));
  const Graph = ForceGraph()(el)
    .backgroundColor("rgba(0,0,0,0)")
    .nodeId("id").nodeRelSize(1).autoPauseRedraw(false)
    .linkVisibility((l) => (CONN && CONN.links.has(l)) || (!(l.type && l.type.endsWith("-weak")) && !(isCollapsed(l.source) || isCollapsed(l.target))))
    // edges stay faint until a node is hovered or selected; citations are muted red
    .linkColor((l) => {
      if (CONN) return CONN.links.has(l) ? (l.type === "cite" ? rgba(T.red, 0.95) : T.gold) : rgba(T.ink, 0.025);
      const on = hl(l), quiet = (highlight.size && !on) || (!on && typeof l.source === "object" && (isLoose(l.source) || isLoose(l.target)));   // links to cases outside every cluster step back too
      if (l.type === "cite") return rgba(T.red, quiet ? 0.08 : on ? 0.85 : 0.32);
      return rgba(T.ink, quiet ? 0.04 : on ? 0.55 : 0.13);
    })
    .linkWidth((l) => (CONN && CONN.links.has(l) ? 2.8 : hl(l) ? 1.6 : l.type === "cite" ? 0.9 : 0.6))
    .linkDirectionalArrowLength((l) => (l.type === "cite" ? 3.5 : 0)).linkDirectionalArrowRelPos(1)
    .linkDirectionalArrowColor(() => rgba(T.red, 0.75))
    .nodeVal((n) => radius(n) ** 2)
    .nodeCanvasObject(drawNode)
    .nodePointerAreaPaint((n, color, ctx) => { if (isCollapsed(n)) return; ctx.fillStyle = color; ctx.beginPath(); ctx.arc(n.x, n.y, radius(n) + 2, 0, 2 * Math.PI); ctx.fill(); })
    .onNodeHover((n) => { if (n && smallInCluster(n) && clusterAt(n.x, n.y)) n = null; hoverNode = n || null; el.style.cursor = n ? "pointer" : null; setHighlight(n || selNode()); setConn(n); scheduleTip(n); })
    // node clicks are detected by our own pointerdown/pointerup below, not force-graph's onNodeClick: that one uses
    // the node hovered on the last animation frame (stale right after the camera moved, e.g. after a search pick)
    // and drops any click whose pointer moved even 1 px, so the first click often did nothing
    .onBackgroundClick(() => { if (Date.now() - nodeClickAt > 400) { if (keyPick != null) { keyPick = null; $("legend").innerHTML = legendHTML(); } setHighlight(null); } })
    .cooldownTime(5000);
  let lastClick = { id: null, t: 0 }, nodeClickAt = 0, press = null, clickedNode = null;
  // the node just clicked, while its page is opening: the one to keep in view (it may not be the one selected,
  // e.g. an Act in a case's Focus opens "how this case cites it", which selects the case)
  function recentClicked() { return clickedNode && Date.now() - nodeClickAt < 4000 && Graph.graphData().nodes.includes(clickedNode) ? clickedNode : null; }
  function nodeClicked(n) {
    clickedNode = n;
    if (TRAIL && n.id !== selected) clearTrail();
    // the single-click action runs at once (no wait to see whether a second click follows); a second click on
    // the same node within 350 ms is a double-click and then also enters its Focus view
    const now = Date.now();
    if (lastClick.id === n.id && now - lastClick.t < 350) { lastClick = { id: null, t: 0 }; focusNode(n); return; }
    lastClick = { id: n.id, t: now };
    singleClick(n);
  }
  // the node under a screen point, from the nodes' current positions (at least ~7 px wide, so small nodes are easy to hit)
  function nodeAtScreen(clientX, clientY) {
    const r = el.getBoundingClientRect(), p = Graph.screen2GraphCoords(clientX - r.left, clientY - r.top), z = Graph.zoom();
    let best = null, bd = Infinity;
    for (const n of Graph.graphData().nodes) {
      if (n.x == null || isCollapsed(n)) continue;
      const d = Math.hypot(n.x - p.x, n.y - p.y), reach = Math.max(radius(n) + 2, 7 / z);
      if (d <= reach && d - reach < bd) { bd = d - reach; best = n; }
    }
    return best;
  }
  // Zoomed out, a cluster's cases are dots too small to read: a tap (or double-tap) there means the cluster, not
  // whichever dot happened to be under the finger. A case still wins when it is big enough on screen to tell apart,
  // when its name is showing (selected, a labelled key precedent) or once zoomed in far enough for case names.
  const READ_PX = 9, READ_Z = 2.6;
  function smallInCluster(n) {
    if (!n || mode === "focus" || !CL.list.length || CL.k > 0.5) return false;
    if (n.kind !== "case" && n.kind !== "ext") return false;
    if (n.id === selected || n.centre || (n.key && n.prec && n.prec.rank < 6)) return false;
    const z = Graph.zoom();
    return z < READ_Z && (n._r || radius(n)) * z < READ_PX;
  }
  // the cluster under a screen point: its printed name first, then its outline (or its bubble when folded)
  function clusterAtScreen(clientX, clientY) {
    if (!CL.list.length) return null;
    const r = el.getBoundingClientRect(), pt = Graph.screen2GraphCoords(clientX - r.left, clientY - r.top);
    const lb = labelBoxes.find((x) => pt.x >= x.x0 && pt.x <= x.x1 && pt.y >= x.y0 && pt.y <= x.y1);
    return (lb && CL.list.find((c) => c.key === lb.c.v || c.key === lb.c.f + "|" + lb.c.v)) || clusterAt(pt.x, pt.y);
  }
  el.addEventListener("pointerdown", (e) => {
    camStop();   // the user takes over the camera: a glide still running would slide the pressed node away
    if (!(e.button === 0 && e.isPrimary !== false)) { press = null; return; }
    let n = nodeAtScreen(e.clientX, e.clientY), cl = null;
    if (!n || smallInCluster(n)) { cl = clusterAtScreen(e.clientX, e.clientY); if (cl) n = null; }
    press = { x: e.clientX, y: e.clientY, t: Date.now(), n, cl };
  }, true);
  el.addEventListener("wheel", () => { camStop(); userPannedAt = Date.now(); }, { passive: true, capture: true });
  // a real pan, zoom or node drag (not just a click): the camera is the user's now, so nothing reframes the view
  // on its own until the next view change (see fitSince)
  el.addEventListener("pointermove", (e) => {
    if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 6) userPannedAt = Date.now();
  }, { passive: true, capture: true });
  // desktop: dragging the background to look around closes the details panel (a node drag doesn't). Not in the
  // fullscreen split or a phone's map-above-case split, where the case is meant to stay open beside the map.
  function pannedAway() {
    if ($("panel").classList.contains("hidden") || isPhone() || document.body.classList.contains("fs")) return;
    $("close").click();
  }
  // a pan that ends with the pointer off the map (over the panel or the sidebar) still counts
  window.addEventListener("pointerup", (e) => {
    if (!press || el.contains(e.target)) return;
    const p = press; press = null;
    if (e.button === 0 && !p.dragged && Math.hypot(e.clientX - p.x, e.clientY - p.y) > 6) pannedAway();
  }, true);
  el.addEventListener("pointerup", (e) => {
    const p = press; press = null;
    if (p && !p.n && !p.cl && e.button === 0 && !p.dragged && Math.hypot(e.clientX - p.x, e.clientY - p.y) > 6) { pannedAway(); return; }
    if (!p || (!p.n && !p.cl) || e.button !== 0) return;
    const moved = Math.hypot(e.clientX - p.x, e.clientY - p.y) > 6;
    if (moved || Date.now() - p.t > 700) { if (moved && !p.dragged) pannedAway(); return; }   // a pan or a node drag
    if (!p.n) { clusterTapped(p.cl); return; }
    // the node pressed is the one meant, even if the layout nudged it a little before the button came up
    nodeClickAt = Date.now();
    nodeClicked(p.n);
  }, true);
  // ---- camera glides we can stop. force-graph's own centerAt/zoom tweens can't be cancelled, so a glide still
  // running after a topic switch moved nodes 50-150 px during a click and the click was lost.
  let camAnim = null;
  function camStop() { if (camAnim) { camAnim.stop = true; camAnim = null; } }
  function camTo(x, y, k, ms, ease) {
    camStop();
    const c0 = Graph.centerAt(), k0 = Graph.zoom();
    if (!c0) return;
    x = x == null ? c0.x : x; y = y == null ? c0.y : y; k = k == null ? k0 : k;
    if (!ms) { Graph.zoom(k, 0); Graph.centerAt(x, y, 0); return; }
    // the clock starts at the first frame drawn: a page that is still being built (a case page opening) can hold up
    // the first frame for most of a second, and a clock started earlier then skipped the whole glide in one jump
    const a = { stop: false };
    let t0 = null;
    camAnim = a;
    const step = (now) => {
      if (a.stop) return;
      if (t0 == null) t0 = now;
      const t = Math.min(1, (now - t0) / ms), e = ease ? ease(t) : t * (2 - t);   // default: quadratic ease-out, as force-graph's own
      Graph.zoom(k0 * Math.pow(k / k0, e), 0);
      Graph.centerAt(c0.x + (x - c0.x) * e, c0.y + (y - c0.y) * e, 0);
      if (t < 1) requestAnimationFrame(step); else if (camAnim === a) camAnim = null;
    };
    requestAnimationFrame(step);
  }
  // When the graph area changes width (the details panel opened or closed), force-graph keeps the camera's centre,
  // which slid the whole picture sideways by half the change: a jump right after a click. Instead keep every node
  // where it was on screen (the graph's left edge stays put), then, only if the node being read ended up under the
  // panel or at the edge, glide just far enough to bring it back into view.
  function camState() { const c = Graph.centerAt(); return c ? { x: c.x, y: c.y, z: Graph.zoom(), w: el.clientWidth, h: el.clientHeight } : null; }
  function holdView(c0) {
    if (!c0) return false;
    const w = el.clientWidth, h = el.clientHeight;
    if (!w || !h || !c0.w || !c0.h || (w === c0.w && h === c0.h)) return false;   // unchanged, or the graph is hidden (phones)
    const cx = c0.x + (w - c0.w) / (2 * c0.z), cy = c0.y + (h - c0.h) / (2 * c0.z);
    camStop(); Graph.zoom(c0.z, 0); Graph.centerAt(cx, cy, 0);
    requestAnimationFrame(() => Graph.centerAt(cx, cy, 0));   // again once force-graph has applied the new size
    return true;
  }
  function holdInPlace(n, c0) {
    holdView(c0);
    keepInView(n);
  }
  function keepInView(n) {
    if (!n || n.x == null) return;
    requestAnimationFrame(() => {
      const w = el.clientWidth, h = el.clientHeight;
      if (w < 80 || h < 80) return;   // the graph is hidden behind the case page (phones)
      const s = Graph.graph2ScreenCoords(n.x, n.y), m = Math.min(70, w / 5), top = m + 50;
      if (s.x > m && s.x < w - m && s.y > top && s.y < h - m) return;
      // the smallest move that brings it in, with a little room to spare, rather than centring it
      const z = Graph.zoom(), c = Graph.centerAt(), pad = Math.min(120, w / 4), padT = Math.min(170, h / 3);
      const dx = s.x < m ? s.x - pad : s.x > w - m ? s.x - (w - pad) : 0;
      const dy = s.y < top ? s.y - padT : s.y > h - m ? s.y - (h - pad) : 0;
      camTo(c.x + dx / z, c.y + dy / z, null, 500);
    });
  }
  function focusNode(n) {
    if (n.kind === "case") { if (!(mode === "focus" && focus.type === "case" && focus.key === n.c.id)) enterFocus("case", n.c.id, !pageOpen(n.id)); openCase(n.c.id); }
    else if (n.kind === "ext") { if (!(mode === "focus" && focus.type === "ext" && focus.key === n.ref.decision_no)) enterFocus("ext", n.ref.decision_no, !pageOpen(n.id)); openExt(n.ref.decision_no); }
    else if (n.kind === "bul") BUL.open(n.b.id);
    else if (n.kind === "ent") { if (!(mode === "focus" && focus.type === n.ent && focus.key === n.label)) enterFocus(n.ent, n.label, !pageOpen(n.id)); openEntity(n.ent, n.label); }
  }
  function singleClick(n) {
      if (n.kind === "case") openCase(n.c.id);
      else if (n.kind === "ext") openExt(n.ref.decision_no);
      else if (n.kind === "bul") BUL.open(n.b.id);
      else if (n.kind === "ent" && mode === "focus" && focus && focus.type === "case" && (n.ent === "act" || n.ent === "prov")) openMentions(focus.key, n.ent, n.label);
      else if (n.kind === "ent") openEntity(n.ent, n.label);
  }
  Graph
    .onEngineStop(() => { if (pendingFit) { pendingFit = false; autoFit(); } });
  Graph.width(el.clientWidth).height(el.clientHeight);
  Graph.onNodeDrag(() => { MOTION.dragging = true; if (press) press.dragged = true; }).onNodeDragEnd(() => { MOTION.dragging = false; });
  $("panel").addEventListener("mouseenter", () => { MOTION.overPanel = true; });
  $("panel").addEventListener("mouseleave", () => { MOTION.overPanel = false; });
  window.NKPGraph = Graph;
  Graph.d3Force("center", null);
  Graph.d3Force("gravity", gravity(0.025));
  Graph.d3Force("charge").strength(-60).distanceMax(400);
  Graph.d3Force("cluster", clusterForce());
  Graph.d3Force("ring", ringForce());
  Graph.d3Force("inertia", inertiaForce());
  Graph.d3Force("collide", collideForce());
  Graph.d3VelocityDecay(0.4);
  // graph-paper grid that pans and zooms with the graph
  Graph.onRenderFramePre((ctx, scale) => {
    stepMorph();
    stepMotion();
    const w = el.clientWidth, h = el.clientHeight;
    const a = Graph.screen2GraphCoords(0, 0), b = Graph.screen2GraphCoords(w, h);
    const pad = 40 / scale;
    VIEW = { x0: a.x - pad, x1: b.x + pad, y0: a.y - pad, y1: b.y + pad };
    let step = 40;
    while (step * scale < 14) step *= 5;
    const major = step * 5;
    for (const [s, alpha] of [[step, 1], [major, 2.2]]) {
      ctx.beginPath();
      for (let x = Math.floor(a.x / s) * s; x <= b.x; x += s) { ctx.moveTo(x, a.y); ctx.lineTo(x, b.y); }
      for (let y = Math.floor(a.y / s) * s; y <= b.y; y += s) { ctx.moveTo(a.x, y); ctx.lineTo(b.x, y); }
      ctx.strokeStyle = T.grid; ctx.globalAlpha = Math.min(1, alpha * 0.9); ctx.lineWidth = 1 / scale; ctx.stroke();
    }
    ctx.globalAlpha = 1;
    drawClusters(ctx, scale);   // soft hulls behind each cluster
  });
  // cluster labels: bold print on a paper halo, drawn above nodes and badges
  Graph.onRenderFramePost((ctx, scale) => {
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    labelBoxes = [];
    const drawLabels = (list, alpha) => {
      if (!list.length || !G.pull || alpha <= 0.01) return;
      const base = alpha * (highlight.size ? 0.55 : 1);
      const drawn = [], max = mode === "focus" ? 16 : scale < 1 ? 25 : scale < 2.5 ? 50 : 120;
      const colOf = new Map(CL.list.map((cl) => [cl.key, cl.color]));
      const bubOf = new Map(CL.bubbles.map((b) => [b.cl.key, b]));
      for (const c of list.slice(0, max)) {
        if (c.members.length < 3 && scale < 2) continue;
        // readable at any zoom: 13–24 px on screen, bold ink on a paper halo, the cluster's colour as a rule underneath
        const fs = LZ * (13 + Math.min(11, Math.sqrt(c.members.length) * 1.6)) / scale;
        ctx.font = `800 ${fs}px ${DISPLAY}`;
        const lab = trunc(/[A-Za-z]/.test(c.label) && !/[ऀ-ॿ]/.test(c.label) ? c.label.toUpperCase() : c.label, 34);
        const w = ctx.measureText(lab).width / 2, hh = fs * 0.62, sub = fs * 0.62;
        const boxH = hh + sub * 0.9;
        // sit the name in the middle of the cluster's cases (the gravity anchor can lag behind them)
        const bub = bubOf.get(c.f === "cluster" ? c.v : c.f + "|" + c.v), X = bub ? bub.x : c.x, Y = bub ? bub.y : c.y;
        if (drawn.some((d) => Math.abs(d.x - X) < d.w + w && Math.abs(d.y - Y) < d.h + boxH)) continue;
        drawn.push({ x: X, y: Y, w, h: boxH });
        labelBoxes.push({ x0: X - w, x1: X + w, y0: Y - hh, y1: Y + hh + sub * 1.4, c });
        const col = colOf.get(c.f === "cluster" ? c.v : c.f + "|" + c.v) || T.ink2;
        const hot = CL.hover && (CL.hover.key === c.v || CL.hover.key === c.f + "|" + c.v);
        ctx.globalAlpha = base;
        ctx.font = `800 ${fs}px ${DISPLAY}`;
        ctx.lineJoin = "round"; ctx.lineWidth = fs * 0.32; ctx.strokeStyle = rgba(T.paper, T.dark ? 0.85 : 0.9);
        ctx.strokeText(lab, X, Y);
        ctx.fillStyle = rgba(T.ink, hot ? 1 : T.dark ? 0.9 : 0.86); ctx.fillText(lab, X, Y);
        ctx.fillStyle = col; ctx.fillRect(X - Math.min(w, fs * 1.6), Y + hh * 0.95, 2 * Math.min(w, fs * 1.6), Math.max(1.5 / scale, fs * 0.09));
        // case count beneath
        ctx.font = `600 ${sub}px ${MONO}`;
        const cnt = `${NE(c.members.length)} cases`, cy = Y + hh + sub * 0.75;
        ctx.lineWidth = sub * 0.35; ctx.strokeText(cnt, X, cy);
        ctx.fillStyle = T.ink2; ctx.fillText(cnt, X, cy);
      }
      ctx.globalAlpha = 1;
    };
    if (CL.k < 0.5) { drawLabels(G.fading, G.fadeT); drawLabels(G.centres, Math.min(1, G.ease * 1.5)); }
    drawBubbles(ctx, scale);
  });
  // नि.नं. badges on case nodes: every node in top-N / focus views; in the all-cases view the most
  // connected first, skipping any that would overlap (more appear as you zoom in)
  Graph.onRenderFramePost(((prev) => (ctx, scale) => {
    drawBadges(ctx, scale);
    prev(ctx, scale);   // cluster labels and bubbles go on top of the badges so they stay readable
  })(Graph.onRenderFramePost()));
  function drawBadges(ctx, scale) {
    const nodes = Graph.graphData().nodes;
    const fs = LZ * 10 / scale, padX = 3 / scale, h = fs + 4 / scale;
    let list = nodes.filter((n) => (n.kind === "case" || n.kind === "ext") && !n.dim && n.x != null && (mode !== "top" || !n.small) && !isCollapsed(n) &&
      (!isLoose(n) || n === hoverNode || n.id === selected));
    const crowded = mode === "all";
    if (crowded) {
      if (badgeOrder.len !== list.length || badgeOrder.ver !== connVersion) {
        badgeOrder = { len: list.length, ver: connVersion, list: list.slice().sort((a, b) => (b.glow || 0) - (a.glow || 0) || (b.conn || 0) - (a.conn || 0)) };
      }
      const first = list.filter((n) => n === hoverNode || n.id === selected);
      list = first.concat(badgeOrder.list);
    }
    const cell = 60 / scale, grid = new Map(), placed = [];
    const hit = (bx) => {
      const x0 = Math.floor(bx.x0 / cell), x1 = Math.floor(bx.x1 / cell), y0 = Math.floor(bx.y0 / cell), y1 = Math.floor(bx.y1 / cell);
      for (let i = x0; i <= x1; i++) for (let j = y0; j <= y1; j++) for (const o of grid.get(i + "," + j) || [])
        if (bx.x0 < o.x1 && bx.x1 > o.x0 && bx.y0 < o.y1 && bx.y1 > o.y0) return true;
      for (let i = x0; i <= x1; i++) for (let j = y0; j <= y1; j++) { const k = i + "," + j; if (!grid.has(k)) grid.set(k, []); grid.get(k).push(bx); }
      return false;
    };
    ctx.font = `600 ${fs}px ${MONO}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    const a = Graph.screen2GraphCoords(0, 0), b = Graph.screen2GraphCoords(el.clientWidth, el.clientHeight);
    // a crowded view gets a readable handful of badges (the best-connected); zooming in reveals more
    let budget = crowded ? (scale < 0.6 ? 40 : scale < 1.2 ? 90 : scale < 2.5 ? 220 : 600) : Infinity;
    for (const n of list) {
      if (n.x < a.x || n.x > b.x || n.y < a.y || n.y > b.y) continue;
      if (budget <= 0 && !(n === hoverNode || n.id === selected)) continue;
      const dn = n.kind === "case" ? n.c.decision_no : n.ref.decision_no;
      if (!dn) continue;
      const txt = NE(dn), w = txt.length * fs * 0.64 + 2 * padX, r = n._r || radius(n);
      const cx = n.x, cy = n.y - r - h / 2 - 1.5 / scale;
      const bx = { x0: cx - w / 2, x1: cx + w / 2, y0: cy - h / 2, y1: cy + h / 2 };
      const must = n === hoverNode || n.id === selected || n.centre || (n.glow || 0) > 0.5;
      if (crowded && hit(bx) && !must) continue;
      const faded = highlight.size && !highlight.has(n.id);
      ctx.globalAlpha = (faded ? 0.25 : 1) * fadeIn(n);
      ctx.fillStyle = T.nnBg; ctx.fillRect(bx.x0, bx.y0, w, h);
      ctx.fillStyle = T.nnInk; ctx.fillText(txt, cx, cy + 0.5 / scale);
      if (laterOf(dn)) { ctx.strokeStyle = laterCol(dn); ctx.lineWidth = 1.4 / scale; ctx.strokeRect(bx.x0, bx.y0, w, h); }
      budget--;
    }
    ctx.globalAlpha = 1;
  }
  // relationship labels on the edges between the hovered node and the node in focus
  Graph.onRenderFramePost(((prev) => (ctx, scale) => {
    prev(ctx, scale);
    if (!CONN) return;
    const fs = LZ * 10.5 / scale;
    ctx.font = `600 ${fs}px ${MONO}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    for (const l of CONN.links) {
      const s = l.source, t = l.target;
      if (!s || !t || s.x == null || t.x == null) continue;
      const txt = linkLabel(l), x = (s.x + t.x) / 2, y = (s.y + t.y) / 2;
      const w = ctx.measureText(txt).width + 8 / scale, h = fs + 5 / scale;
      ctx.fillStyle = T.paper; ctx.fillRect(x - w / 2, y - h / 2, w, h);
      ctx.strokeStyle = l.type === "cite" ? T.red : T.gold; ctx.lineWidth = 1 / scale; ctx.strokeRect(x - w / 2, y - h / 2, w, h);
      ctx.fillStyle = l.type === "cite" ? T.red : T.ink; ctx.fillText(txt, x, y + 0.5 / scale);
    }
  })(Graph.onRenderFramePost()));
  Graph.onRenderFramePost(((prev) => (ctx, scale) => { prev(ctx, scale); drawTrail(ctx, scale); })(Graph.onRenderFramePost()));
  Graph.onRenderFramePost(((prev) => (ctx, scale) => { prev(ctx, scale); drawWedges(ctx, scale); })(Graph.onRenderFramePost()));
  // a wedge's chip ("+12 more", "Show fewer") takes the click before anything under it
  el.addEventListener("click", (e) => { const b = wedgeChipAt(e); if (b) { e.stopPropagation(); nodeClickAt = Date.now(); b.go(); } }, true);
  el.addEventListener("mousemove", (e) => {
    const b = wedgeChipAt(e), k = b ? b.k : null;
    if (k !== WHOVER) { WHOVER = k; if (!hoverNode) el.style.cursor = b ? "pointer" : null; }
  });
  window.addEventListener("resize", () => Graph.width(el.clientWidth).height(el.clientHeight));
  // a narrow graph area keeps the view title to one line (style.css #viewbar.narrow)
  if (window.ResizeObserver) new ResizeObserver(() => $("viewbar").classList.toggle("narrow", el.clientWidth < 880)).observe(el);
  let mouse = { x: 0, y: 0 }, labelBoxes = [];
  window.NKPLabels = () => labelBoxes.map((b) => ({ x: (b.x0 + b.x1) / 2, y: (b.y0 + b.y1) / 2 }));
  window.NKPWedges = () => ({ wedges: WEDGES, chips: WBOX.map((b) => ({ ...Graph.graph2ScreenCoords((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2), k: b.k })), open: [...WOPEN] });
  function placeTip() {
    const t = $("tooltip"); if (t.style.display !== "block") return;
    const r = t.getBoundingClientRect();
    const x = mouse.x + 18 + r.width > window.innerWidth ? mouse.x - r.width - 14 : mouse.x + 18;
    const y = Math.max(8, Math.min(mouse.y + 16, window.innerHeight - r.height - 8));
    t.style.left = Math.max(8, x) + "px"; t.style.top = y + "px";
  }
  document.addEventListener("mousemove", (e) => { mouse = { x: e.clientX, y: e.clientY }; placeTip(); });
  // a tap on a cluster (its outline, its name or its folded bubble), seen by the pointerup above so it works the
  // same with a mouse and a finger: one tap opens it (waits a moment: opening the panel first would move the graph),
  // a second tap within 400 ms focuses on it (a folded bubble just unfolds)
  let hullClickTimer = null, lastClTap = { cl: null, t: 0 };
  function clusterTapped(cl) {
    const now = Date.now();
    clearTimeout(hullClickTimer);
    // on a phone the cluster page covers the whole screen, so wait out a slower second tap before opening it
    const phone = document.body.classList.contains("phone");
    if (lastClTap.cl === cl && now - lastClTap.t < (phone ? 450 : 400) && CL.k <= 0.5) { lastClTap = { cl: null, t: 0 }; focusCluster(cl); return; }
    lastClTap = { cl, t: now };
    hullClickTimer = setTimeout(() => { if (CL.k > 0.5) expandCluster(cl); else { CL.pin = cl; CL.pinT = Date.now(); openCluster(cl); } }, phone ? 420 : 260);
  }
  el.addEventListener("dblclick", (e) => { if (lastClTap.cl || Date.now() - lastClTap.t < 500) e.preventDefault(); });
  // hovering a gravity cluster label (when no node is under the pointer)
  el.addEventListener("mousemove", (e) => {
    if (hoverNode) return;
    const r = el.getBoundingClientRect(), p = Graph.screen2GraphCoords(e.clientX - r.left, e.clientY - r.top);
    const b = labelBoxes.find((x) => p.x >= x.x0 && p.x <= x.x1 && p.y >= x.y0 && p.y <= x.y1);
    if (!b) {
      const cl = clusterAt(p.x, p.y); CL.hover = cl;
      el.style.cursor = cl ? "pointer" : null;
      if (cl) { if (!tipNode || tipNode.hullOf !== cl) scheduleTip({ hullOf: cl, id: "hull:" + cl.key }); return; }
      if (tipNode && tipNode.hullOf) { scheduleTip(null); return; }
    }
    if (b) {
      CL.hover = CL.list.find((c) => c.key === b.c.v || c.key === b.c.f + "|" + b.c.v) || null;
      el.style.cursor = CL.hover ? "pointer" : null;
      if (CL.hover) { if (!tipNode || tipNode.hullOf !== CL.hover) scheduleTip({ hullOf: CL.hover, id: "hull:" + CL.hover.key }); }
      else if (!tipNode || tipNode.c !== b.c) scheduleTip({ cluster: true, c: b.c, id: "cl:" + b.c.f + b.c.v });
    }
    else if (tipNode && tipNode.cluster) scheduleTip(null);
  });
  // leaving the graph ends any hover. force-graph only sees pointer moves over its own canvas, so a quick move
  // from a node straight onto the case panel (or a bar over the graph) left the node "hovered": its hover card
  // stayed up and followed the pointer across the details page. Moving force-graph's pointer far off the canvas
  // lets its next frame report "no node" itself (so hovering the same node again still shows the card).
  el.addEventListener("pointerleave", () => {
    const fg = el.querySelector(".force-graph-container") || el.firstElementChild;
    if (fg) fg.dispatchEvent(new PointerEvent("pointermove", { clientX: -1e5, clientY: -1e5, bubbles: false }));
    CL.hover = null; WHOVER = null; el.style.cursor = null;
    scheduleTip(null);
  });

  function radius(n) {
    // in the top-N view, gravity weight also scales the key precedents (weight 0 = all the same size)
    if (n.key && mode === "top" && G.picked.size) return 4 + 10 * Math.pow(n.wn || 0, 0.75) * G.weight + (n.sz - 6) * 0.35;
    if (n.sz) return n.sz;
    if (n.kind === "case") {
      if (n.small) return 2.4;
      if (G.picked.size && mode === "all") return 3 + 10 * Math.pow(n.wn || 0, 0.75) * G.weight;
      return 3.5 + Math.sqrt((citedBy.get(n.c.id) || []).length) * 2;
    }
    if (n.kind === "bul") return 4.5;
    if (n.kind === "ext") return 2.5 + Math.sqrt(n.deg || 1) * 1.4;
    return 4 + Math.min(8, Math.sqrt(n.deg || 1) * 1.5);
  }
  // ------------------------------------------------------------------ clusters (driven by the gravity chips)
  // one factor -> each node's strongest value of it; Citations or several factors -> communities found by
  // weighted label propagation over the shared values of only the picked factors. Clusters get a soft hull,
  // a label, a hover card, and (in the all-cases view, zoomed out) collapse into one bubble each.
  const CL = { list: [], byNode: new Map(), state: "auto", k: 0, hulls: [], hullFrame: 0, bubbles: [] };
  const FILTER_OF = { type: "type", cat: "cat", bench: "bench", out: "out", judge: "judge", act: "act", inst: "inst", prin: "prin" };
  function computeClusters(nodes, override) {
    CL.list = []; CL.byNode = new Map();
    const cases = nodes.filter((n) => n.kind === "case" && !n.dim);
    const picked = override || [...G.picked];
    CL.implicit = !!override;
    CL.scope = cases; CL.base = null; CL.ver = (CL.ver || 0) + 1;
    const ys = cases.map((n) => yearOf(n.c)).filter(Boolean);
    CL.yr0 = ys.length ? Math.min(...ys) : null; CL.yr1 = ys.length ? Math.max(...ys) : null;
    if (!picked.length || cases.length < 4) return;
    let groupsOf;   // node -> cluster key
    if (picked.length === 1 && picked[0] !== "cite") {
      const f = picked[0], get = GF[f].get, size = new Map();
      for (const n of cases) for (const v of [].concat(get(n.c) || [])) if (v) size.set(v, (size.get(v) || 0) + 1);
      groupsOf = new Map(cases.map((n) => {
        const vs = [].concat(get(n.c) || []).filter((v) => v && !(clFocus && size.get(v) === cases.length));   // see computeGravity
        const best = vs.sort((a, b) => (size.get(b) || 0) - (size.get(a) || 0))[0];
        return [n, best ? f + "|" + best : null];
      }));
    } else {
      // weighted label propagation: a node joins the community its values point to most strongly;
      // big shared values (e.g. a bench type) count less than specific ones (a section, a citation)
      const W = { cite: 3, prov: 1.6, act: 1.1, judge: 1, inst: 1, prin: 1.2, cat: 1.2, type: 0.6, bench: 0.4, out: 0.5, year: 0.5 };
      const memb = new Map();            // value key -> nodes
      const vals = new Map();            // node -> [value keys]
      for (const n of cases) {
        const ks = [];
        for (const f of picked) for (const v of [].concat(GF[f].get(n.c) || [])) if (v) ks.push(f + "|" + v);
        vals.set(n, ks);
        for (const k of ks) { if (!memb.has(k)) memb.set(k, []); memb.get(k).push(n); }
      }
      // Louvain (local-moving phase): build a weighted graph of cases joined by the values they share,
      // then move each case to the neighbouring community with the best modularity gain.
      const idx = new Map(cases.map((n, i) => [n, i])), N = cases.length;
      const adj = Array.from({ length: N }, () => new Map());
      for (const [k, ms] of memb) {
        if (ms.length < 2 || ms.length > Math.min(150, Math.max(12, N * 0.12))) continue;   // near-universal values say little
        if (clFocus && ms.length === N) continue;   // inside a focused cluster: the value they all share splits nothing
        const w = (W[k.split("|")[0]] || 1) / (ms.length - 1);
        for (let a = 0; a < ms.length; a++) for (let b2 = a + 1; b2 < ms.length; b2++) {
          const i = idx.get(ms[a]), j = idx.get(ms[b2]);
          adj[i].set(j, (adj[i].get(j) || 0) + w); adj[j].set(i, (adj[j].get(i) || 0) + w);
        }
      }
      const deg = adj.map((m) => { let t = 0; for (const v of m.values()) t += v; return t; });
      const m2 = deg.reduce((a, b2) => a + b2, 0) || 1;
      const comm = cases.map((_, i) => i), tot = deg.slice();
      const order = cases.map((_, i) => i).sort((a, b2) => hashOf(cases[a].id) - hashOf(cases[b2].id));
      for (let pass = 0; pass < 12; pass++) {
        let moved = 0;
        for (const i of order) {
          if (!deg[i]) continue;
          const ci = comm[i], kin = new Map();
          for (const [j, w] of adj[i]) kin.set(comm[j], (kin.get(comm[j]) || 0) + w);
          tot[ci] -= deg[i];
          let best = ci, bestGain = (kin.get(ci) || 0) - tot[ci] * deg[i] / m2;
          for (const [c, kc] of kin) { const g2 = kc - tot[c] * deg[i] / m2; if (g2 > bestGain + 1e-12) { best = c; bestGain = g2; } }
          tot[best] += deg[i];
          if (best !== ci) { comm[i] = best; moved++; }
        }
        if (!moved) break;
      }
      const label = new Map(cases.map((n, i) => [n, comm[i]]));
      groupsOf = new Map(cases.map((n) => [n, "c|" + label.get(n)]));
    }
    const groups = new Map();
    for (const [n, k] of groupsOf) if (k) { if (!groups.has(k)) groups.set(k, []); groups.get(k).push(n); }
    const big = [...groups.entries()].filter(([, ms]) => ms.length >= 3).sort((a, b) => b[1].length - a[1].length).slice(0, 40);
    big.forEach(([key, ms], i) => {
      const cl = { key, members: ms, color: PALETTE[i % PALETTE.length], i };
      cl.label = clusterLabel(key, ms.map((m) => m.c));
      if (key.startsWith("c|")) {   // several factors: name it after what is over-represented in it, not just most common
        const names = [...new Set(distinctive(cl, labelFields(), 4, 0.25).map((x) => shortVal(x.f, x.v)))].slice(0, 2);
        if (names.length) cl.label = names.join(" · ");
      }
      CL.list.push(cl);
      for (const m of ms) CL.byNode.set(m, cl);
    });
    // the groups themselves become the gravity centres. (With one factor, every shared value used to be a centre
    // and a case was pulled toward all of its values: values that won no group of their own kept a name out on
    // the edge of the map, with no cases around it, that could not be clicked. Now each case goes to its one group,
    // every printed name is a group you can click, and cases in no group step back.)
    if (!override) {
      for (const n of cases) n.centres = null;
      G.centres = CL.list.map((cl, i) => {
        const r = 105 * Math.sqrt(i + 0.5) * (1 + Math.sqrt(cases.length) / 25), th = i * 2.399963;   // roomy: clusters start apart
        const ctr = { f: "cluster", v: cl.key, label: cl.label, members: cl.members, ax: r * Math.cos(th), ay: r * Math.sin(th) };
        if (mode === "focus") { ctr.ax = 165 * Math.cos(th); ctr.ay = 165 * Math.sin(th); }
        ctr.x = ctr.ax; ctr.y = ctr.ay;
        for (const m of cl.members) m.centres = [ctr];
        return ctr;
      });
    }
  }
  function clusterLabel(key, cs) {
    const top = (get) => (counts(get, cs)[0] || [])[0];
    const shortV = (v) => trunc(String(v).split(" / ")[0].replace(/,\s*\d{4}$/, ""), 30);
    const [f, v] = key.split("|");
    if (f !== "c") return f === "year" ? `साल ${NE(v)}` : shortV(v);
    const parts = [];
    for (const g of [...G.picked]) {
      if (g === "cite") continue;
      const t = top((c) => GF[g].get(c)); if (t) parts.push(shortV(t));
    }
    if (G.picked.has("cite") || !parts.length) {
      const cat = top((c) => c.categories), act = top((c) => c.acts.filter((a) => !GENERIC_ACTS.some((x) => a.startsWith(x))));
      for (const t of [cat, act]) if (t && !parts.includes(shortV(t))) parts.push(shortV(t));
    }
    return parts.slice(0, 2).join(" · ") || "Cluster";
  }
  function clusterTopPrecedent(cl) {
    let best = null;
    for (const m of cl.members) for (const k of m.c.cited) { const n = citeAll.get(k.decision_no) || 0; if (!best || n > best.n) best = { dn: k.decision_no, n }; }
    return best;
  }
  // convex hull (monotone chain) of member positions, recomputed every few frames
  function hullOf(pts) {
    if (pts.length < 3) return pts;
    pts = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lo = [], up = [];
    for (const p of pts) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], p) <= 0) lo.pop(); lo.push(p); }
    for (let i = pts.length - 1; i >= 0; i--) { const p = pts[i]; while (up.length >= 2 && cross(up[up.length - 2], up[up.length - 1], p) <= 0) up.pop(); up.push(p); }
    return lo.slice(0, -1).concat(up.slice(0, -1));
  }
  // collapse by hand, or by itself when a big view (1,500+ cases) is zoomed out
  const collapsedWanted = () => mode === "all" && CL.list.length > 1 &&
    (CL.state === "on" || (CL.state === "auto" && CL.byNode.size > 1500 && Graph.zoom() < 0.55));
  const isCollapsed = (n) => CL.k > 0.5 && CL.byNode.has(n);
  // with gravity clusters on in the all-cases view, cases (and older precedents) that belong to no cluster step back,
  // so the clusters read clearly; hovering, selecting or highlighting one brings it back to full strength
  const isLoose = (n) => mode === "all" && G.picked.size > 0 && !CL.implicit && CL.list.length > 1 && G.pull > 0 &&
    (n.kind === "case" || n.kind === "ext") && !CL.byNode.has(n) && n !== hoverNode && n.id !== selected && !(highlight.size && highlight.has(n.id));
  function drawClusters(ctx, scale) {
    CL.k += ((collapsedWanted() ? 1 : 0) - CL.k) * 0.15;
    if (!CL.list.length) { CL.hulls = []; CL.bubbles = []; return; }
    if (++CL.hullFrame % 4 === 0 || CL.hulls.length !== CL.list.length) {
      // hull of each cluster's core: the farthest ~15 % of cases (stragglers pulled toward other clusters)
      // would otherwise stretch the outline across its neighbours and make the hulls overlap
      CL.hulls = CL.list.map((cl) => {
        const pts = cl.members.filter((m) => m.x != null).map((m) => [m.x, m.y]);
        if (pts.length < 8) return hullOf(pts);
        let cx = 0, cy = 0; for (const [x, y] of pts) { cx += x; cy += y; } cx /= pts.length; cy /= pts.length;
        const core = pts.map((p) => [p, (p[0] - cx) ** 2 + (p[1] - cy) ** 2]).sort((a, b) => a[1] - b[1]);
        return hullOf(core.slice(0, Math.ceil(core.length * 0.85)).map((x) => x[0]));
      });
      CL.bubbles = CL.list.map((cl) => {
        let x = 0, y = 0; for (const m of cl.members) { x += m.x; y += m.y; }
        return { cl, x: x / cl.members.length, y: y / cl.members.length, r: 10 + 4 * Math.sqrt(cl.members.length) };
      });
    }
    const pad = 14 / Math.max(0.35, scale) + 4;
    CL.hulls.forEach((h, i) => {
      if (h.length < 2 || (CL.implicit && CL.k < 0.5)) return;   // topic groups without gravity: bubbles only
      const cl = CL.list[i], hot = CL.hover === cl || (CL.pin === cl && Date.now() - CL.pinT < 6000);
      const quiet = CL.hover && !hot;   // while one cluster is pointed at, the rest step back
      ctx.beginPath(); h.forEach(([x, y], j) => (j ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath();
      ctx.lineJoin = "round"; ctx.lineWidth = pad * 2;
      const fade = 1 - CL.k * 0.7;
      ctx.globalAlpha = (hot ? 0.2 : quiet ? 0.04 : 0.09) * fade;
      ctx.strokeStyle = cl.color; ctx.stroke(); ctx.fillStyle = cl.color; ctx.fill();
      // a crisp edge just outside the soft band, so each cluster reads as its own shape
      if (h.length >= 3) {
        ctx.globalAlpha = (hot ? 0.95 : quiet ? 0.15 : 0.45) * fade;
        ctx.lineWidth = (hot ? 2.4 : 1.2) / scale; ctx.setLineDash(hot ? [] : [5 / scale, 4 / scale]);
        ctx.beginPath();
        let cx = 0, cy = 0; for (const [x, y] of h) { cx += x; cy += y; } cx /= h.length; cy /= h.length;
        h.forEach(([x, y], j) => { const d = Math.hypot(x - cx, y - cy) || 1, X = x + (x - cx) / d * pad, Y = y + (y - cy) / d * pad; j ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
        ctx.closePath(); ctx.strokeStyle = cl.color; ctx.stroke(); ctx.setLineDash([]);
      }
      ctx.globalAlpha = 1;
    });
  }
  function drawBubbles(ctx, scale) {
    if (CL.k < 0.02) return;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.globalAlpha = CL.k;
    // a highlight (colour-key row, hovered or selected case) still shows when cases are folded into bubbles:
    // each bubble gets a wedge for its share of highlighted cases and "lit / all" as its count; the rest step back
    const hlOn = highlight.size > 0 || selected != null;
    const hlCol = keyPick != null ? (colorMap.get(keyPick) || T.ink) : T.ink;
    for (const b of CL.bubbles) {
      let lit = 0, sel = false;
      if (hlOn) for (const m of b.cl.members) { if (highlight.has(m.id)) lit++; if (m.id === selected) sel = true; }
      b.lit = lit;
      const n = b.cl.members.length, quiet = hlOn && !lit && !sel;
      ctx.globalAlpha = CL.k * (quiet ? 0.25 : 1);
      ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, 2 * Math.PI);
      ctx.fillStyle = rgba(b.cl.color, lit ? (T.dark ? 0.3 : 0.35) : T.dark ? 0.55 : 0.75); ctx.fill();
      ctx.lineWidth = 1.5 / scale; ctx.strokeStyle = b.cl.color; ctx.stroke();
      if (lit) {
        const a0 = -Math.PI / 2, a1 = a0 + 2 * Math.PI * Math.max(lit / n, 0.04);
        ctx.beginPath(); ctx.moveTo(b.x, b.y); ctx.arc(b.x, b.y, b.r, a0, a1); ctx.closePath();
        ctx.fillStyle = hlCol; ctx.fill();
        ctx.beginPath(); ctx.arc(b.x, b.y, b.r + 3 / scale, 0, 2 * Math.PI);
        ctx.lineWidth = 2.5 / scale; ctx.strokeStyle = hlCol; ctx.stroke();
      }
      if (sel) {   // the selected case is inside this bubble
        ctx.beginPath(); ctx.arc(b.x, b.y, b.r + 7 / scale, 0, 2 * Math.PI);
        ctx.lineWidth = 2 / scale; ctx.setLineDash([4 / scale, 3 / scale]); ctx.strokeStyle = T.ink; ctx.stroke(); ctx.setLineDash([]);
      }
      const txt = lit ? `${NE(lit)} / ${NE(n)}` : NE(n);
      ctx.font = `${lit ? 700 : 600} ${Math.max(LZ * 11 / scale, 3)}px ${MONO}`;
      if (lit) {   // ink on a paper halo, so it reads over both the wedge and the bubble
        ctx.lineJoin = "round"; ctx.lineWidth = Math.max(LZ * 11 / scale, 3) * 0.35; ctx.strokeStyle = rgba(T.paper, 0.92);
        ctx.strokeText(txt, b.x, b.y); ctx.fillStyle = T.ink;
      } else ctx.fillStyle = T.dark ? T.ink : T.paper;
      ctx.fillText(txt, b.x, b.y);
    }
    ctx.globalAlpha = CL.k;
    // names above the bubbles, biggest first; one that would overlap another waits for zoom (or hover)
    const placed = [];
    const order = CL.bubbles.slice().sort((p, q) => (q.cl === CL.hover) - (p.cl === CL.hover) || (q.lit > 0) - (p.lit > 0) || q.cl.members.length - p.cl.members.length);
    for (const b of order) {
      ctx.globalAlpha = CL.k * (hlOn && !b.lit ? 0.35 : 1);
      const fs = Math.max(LZ * (13 + Math.min(7, Math.sqrt(b.cl.members.length) * 0.5)) / scale, 3);
      ctx.font = `800 ${fs}px ${DISPLAY}`;
      const lab = trunc(b.cl.label, 30), ly = b.y - b.r - fs * 0.85, w = ctx.measureText(lab).width / 2 + fs * 0.2, h = fs * 0.62;
      if (placed.some((o) => Math.abs(o.x - b.x) < o.w + w && Math.abs(o.y - ly) < o.h + h)) continue;
      placed.push({ x: b.x, y: ly, w, h });
      ctx.lineJoin = "round"; ctx.lineWidth = fs * 0.32; ctx.strokeStyle = rgba(T.paper, 0.9); ctx.strokeText(lab, b.x, ly);
      ctx.fillStyle = T.ink; ctx.fillText(lab, b.x, ly);
    }
    ctx.globalAlpha = 1;
  }
  function clusterAt(px, py) {
    if (CL.k > 0.5) { const b = CL.bubbles.find((b) => Math.hypot(b.x - px, b.y - py) <= b.r); return b ? b.cl : null; }
    const inside = (h, x, y) => { let c = false; for (let i = 0, j = h.length - 1; i < h.length; j = i++) { const [xi, yi] = h[i], [xj, yj] = h[j]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; } return c; };
    // where hulls still overlap, the cluster whose middle is nearest the pointer wins
    let best = null, bd = Infinity;
    for (let i = 0; i < CL.hulls.length; i++) {
      const h = CL.hulls[i];
      if (h.length < 3 || !inside(h, px, py)) continue;
      let cx = 0, cy = 0; for (const [x, y] of h) { cx += x; cy += y; }
      const d = Math.hypot(cx / h.length - px, cy / h.length - py);
      if (d < bd) { bd = d; best = CL.list[i]; }
    }
    return best;
  }
  function clusterCard(cl) {
    const cs = cl.members.map((m) => m.c);
    const tp = clusterTopPrecedent(cl);
    const precs = rankPrecedents(cs).filter((x) => x.topic > 0).slice(0, 3);
    const laws = notGeneric(counts((c) => c.acts, cs)).slice(0, 3).map(([a]) => trunc(a.replace(/,\s*\d{4}$/, ""), 28));
    const judges = counts((c) => c.judges, cs).slice(0, 3).map(([j]) => j);
    const L = (cls, html) => (html ? `<div class="tc-${cls}">${html}</div>` : "");
    const lit = highlight.size ? cl.members.filter((m) => highlight.has(m.id)).length : 0;
    return L("head", `<span class="tc-kind">Cluster · ${NE(cl.members.length)} cases</span>`) + L("title", esc(cl.label)) +
      (lit ? L("meta", `<b>${NE(lit)}</b> of them highlighted`) : "") +
      (tp ? L("meta", `Most-cited precedent: ${nn(tp.dn)} (cited ${NE(tp.n)}×)`) : "") +
      precs.map((x) => L("cite", `${nn(x.dn)} ${x.c ? esc(trunc(x.c.subject, 30)) : ""}`)).join("") +
      L("laws", laws.map(esc).join(" · ")) + L("meta", judges.length ? "Judges: " + judges.map(esc).join(", ") : "") +
      L("hint", CL.k > 0.5 ? "Click: expand this cluster" : "Click: open the cluster · double-click: focus on it" + (Graph.zoom() < READ_Z ? " · zoom in to pick one case" : ""));
  }
  function openCluster(cl) {
    const cs = cl.members.map((m) => m.c).sort((a, b) => b.pub_order - a.pub_order);
    const d = describe(cl);
    select(null);
    showClusterKeys(cl);
    showPanel(`<div class="etype">Cluster · ${NE(cs.length)} cases</div><h2>${esc(cl.label)}</h2>${crumbsHTML()}
      <div class="actions"><button class="btn primary" data-clf="${esc(cl.key)}" title="Show only this cluster's cases on the graph (Esc to return)">Focus</button> <button class="btn" data-cluster-topic="1">Use as topic</button> <button class="btn" data-cllinks="1" aria-expanded="false" title="Pick cases and copy their nkp.gov.np links, one per line (to paste as sources in NotebookLM)">Copy links</button> ${splitSelect(cl)} <button class="linkbtn" data-clexp="1">All clusters ›</button></div>
      <div class="clpick hidden"></div>
      <div class="clgrid">
        <div><span class="cllab">Cohesion</span>${d.cohesion == null ? `<span class="hint">—</span>` : `<b>${pct(d.cohesion)}</b><span class="clsub">${esc(d.cohesionOf)}</span>`}</div>
        <div><span class="cllab">Decided</span>${yearSpark(d)}</div>
        <div><span class="cllab">Outcomes</span>${outcomeBar(d)}</div>
      </div>
      <h3>What sets it apart</h3><div class="clfeats">${d.feats.map(featChip).join("") || `<span class="hint">nothing stands out from the rest of the screen</span>`}</div>
      <h3>Most-cited precedents in this cluster</h3><ul class="rows">${rankPrecedents(cs).filter((x) => x.topic > 0).slice(0, 8).map(precRow).join("")}</ul>
      <h3>Cases</h3><ul class="rows">${cs.slice(0, 80).map((c) => caseRow(c)).join("")}</ul>`);
    const lb = $("detail").querySelector("[data-cllinks]");
    if (lb) lb.onclick = () => toggleLinkPicker(cs, lb, $("detail").querySelector(".clpick"));
    const btn = $("detail").querySelector("[data-cluster-topic]");
    if (btn) btn.onclick = () => {
      const [f, v] = cl.key.split("|");
      // an issue tag (grouped under Principle) is not in the Principle filter: show the cluster's cases instead
      if (FILTER_OF[f] && !(f === "prin" && !CASES.some((c) => c.principle_tags.includes(v)))) setFilter(FILTER_OF[f], v);
      else { searchIds = new Set(cs.map((c) => c.id)); searchTerms = []; searchLabel = "cluster: " + cl.label; $("searchinfo").textContent = `${cs.length} judgement(s) in this cluster`; goTop(); }
    };
  }
  // Copy links: every case's own nkp.gov.np page (the full_detail address it was downloaded from), one per line,
  // ready to paste as website sources in NotebookLM. Only real full_detail links; anything else is skipped.
  const NOTEBOOKLM_MAX = 50;   // sources per notebook on NotebookLM's free plan (paid plans allow more)
  const realLink = (c) => /^https:\/\/nkp\.gov\.np\/full_detail\/\d+$/.test(c.url || "") || !!(c.sc && /^https:\/\/supremecourt\.gov\.np\/./.test(c.url || ""));
  // the Copy links button opens a checklist of the cluster's cases (all ticked) under the buttons; Copy copies the ticked ones
  function toggleLinkPicker(cs, lb, box) {
    const open = box.classList.toggle("hidden") === false;
    lb.setAttribute("aria-expanded", open);
    if (!open || box.dataset.ready) return;
    box.dataset.ready = "1";
    box.innerHTML = `<div class="clpickbar"><button class="linkbtn" data-pk="all">All</button> · <button class="linkbtn" data-pk="none">None</button>
        <span class="clpickn"></span><button class="btn small primary" data-pk="copy">Copy</button></div>
      <div class="clpickwarn hint"></div>
      <ul class="clpicklist">${cs.map((c, i) => `<li><label${realLink(c) ? "" : ` class="nolink" title="No nkp.gov.np link stored for this case"`}><input type="checkbox" data-i="${i}"${realLink(c) ? " checked" : " disabled"}>${nn(c.decision_no)}<span>${c.party_line ? esc(c.party_line) : `<span class="hint">parties not found</span>`}<span class="sub">${NE(c.decision_date_bs || "")}${realLink(c) ? "" : " · no nkp.gov.np link"}</span></span></label></li>`).join("")}</ul>`;
    const boxes = [...box.querySelectorAll("input[data-i]:not(:disabled)")];
    const picked = () => boxes.filter((x) => x.checked).map((x) => cs[+x.dataset.i]);
    const copyBtn = box.querySelector('[data-pk="copy"]');
    const count = () => {
      const n = picked().length;
      box.querySelector(".clpickn").textContent = `${NE(n)} of ${NE(boxes.length)} selected`;
      copyBtn.textContent = `Copy ${NE(n)} link${n === 1 ? "" : "s"}`; copyBtn.disabled = !n;
      box.querySelector(".clpickwarn").textContent = n > NOTEBOOKLM_MAX ? `NotebookLM's free plan takes ${NOTEBOOKLM_MAX} sources per notebook.` : "";
    };
    box.querySelector('[data-pk="all"]').onclick = () => { boxes.forEach((x) => { x.checked = true; }); count(); };
    box.querySelector('[data-pk="none"]').onclick = () => { boxes.forEach((x) => { x.checked = false; }); count(); };
    box.querySelector(".clpicklist").onchange = count;
    copyBtn.onclick = () => copyClusterLinks(picked(), copyBtn, count);
    count();
  }
  async function copyClusterLinks(cs, b, after) {
    const urls = [...new Set(cs.filter(realLink).map((c) => c.url))];
    if (!urls.length) { toast("No cases with an nkp.gov.np link are selected"); return; }
    const text = urls.join("\n");
    let ok = await navigator.clipboard.writeText(text).then(() => true, () => false);
    if (!ok) {   // some browsers refuse the clipboard API; the older copy command still works from a click
      const ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;left:-9999px;top:0";
      document.body.appendChild(ta); ta.select();
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
    }
    if (!ok) { toast("Couldn't copy to the clipboard"); return; }
    b.textContent = `Copied ${NE(urls.length)} ✓`; setTimeout(after, 2500);
    toast(`Copied ${NE(urls.length)} link${urls.length === 1 ? "" : "s"}`
      + (urls.length > NOTEBOOKLM_MAX ? `. NotebookLM's free plan takes ${NOTEBOOKLM_MAX} sources per notebook, so paste them in batches or untick some cases.` : ""));
  }
  function expandCluster(cl) {
    CL.state = "off"; updateCollapseBtn(); showClusterKeys(cl);
    const b = CL.bubbles.find((x) => x.cl === cl);
    if (b) camTo(b.x, b.y, Math.max(Graph.zoom() * 2.2, 0.9), 700);
    setTimeout(() => { if (CL.state === "off") CL.state = "auto"; updateCollapseBtn(); }, 900);
  }
  window.NKPClusters = () => ({ count: CL.list.length, labels: CL.list.slice(0, 8).map((c) => `${c.label} (${c.members.length})`) });
  window.NKPClusterK = () => +CL.k.toFixed(2);
  // debug hook for tests: each cluster's members on screen, and whether a tap there goes to the cluster
  window.NKPClusterPts = () => { const r = el.getBoundingClientRect(); return CL.list.slice(0, 6).map((cl) => ({ label: cl.label, n: cl.members.length, pts: cl.members.filter((m) => m.x != null && clusterAt(m.x, m.y) === cl).slice(0, 5).map((m) => { const q = Graph.graph2ScreenCoords(m.x, m.y); return { x: q.x + r.left, y: q.y + r.top, id: m.id, small: smallInCluster(m) }; }) })); };
  function updateCollapseBtn() {
    const b = $("g-collapse"); if (!b) return;
    b.textContent = CL.k > 0.5 || CL.state === "on" ? "Expand all clusters" : "Collapse all clusters";
  }

  // ------------------------------------------------------------------ cluster explorer + drill-down
  // What sets a cluster apart: values over-represented in it compared with all the cases on screen.
  // score = p·ln(p/q) (p = share in the cluster, q = share on screen) favours values that are both common
  // in the cluster and rare elsewhere, so a value every cluster has (e.g. a bench type) is not a label.
  const DESC_FIELDS = ["cat", "act", "prov", "judge", "prin", "type", "out", "bench", "inst"];
  const fieldVals = (f, c) => {
    const vs = [].concat(GF[f].get(c) || []).filter(Boolean);
    return f === "act" ? vs.filter((a) => !GENERIC_ACTS.some((g) => a.startsWith(g))) : vs;
  };
  function baseCounts(f) {
    if (!CL.base) CL.base = new Map();
    if (!CL.base.has(f)) {
      const m = new Map();
      for (const n of CL.scope || []) for (const v of new Set(fieldVals(f, n.c))) m.set(v, (m.get(v) || 0) + 1);
      CL.base.set(f, m);
    }
    return CL.base.get(f);
  }
  function distinctive(cl, fields, k = 5, minP = 0.2) {
    const N = (CL.scope || []).length || 1, S = cl.members.length, out = [];
    for (const f of fields) {
      const base = baseCounts(f), m = new Map();
      for (const n of cl.members) for (const v of new Set(fieldVals(f, n.c))) m.set(v, (m.get(v) || 0) + 1);
      for (const [v, cnt] of m) {
        if (cnt < 2) continue;
        const p = cnt / S, q = (base.get(v) || cnt) / N;
        if (p < minP || p <= q * 1.15) continue;
        out.push({ f, v, cnt, p, lift: p / q, score: p * Math.log(p / q) });
      }
    }
    return out.sort((a, b) => b.score - a.score).slice(0, k);
  }
  const shortVal = (f, v) => (f === "year" ? `साल ${NE(v)}` : trunc(String(v).split(" / ")[0].replace(/,\s*\d{4}$/, ""), 30));
  const pct = (x) => Math.round(x * 100) + "%";
  const yearOf = (c) => (c.decision_date_bs ? +c.decision_date_bs.slice(0, 4) || null : null);
  // fields used for a cluster's own label: the picked factors (citations and year say little as words)
  function labelFields() {
    const fs = (CL.implicit ? ["cat"] : [...G.picked]).filter((f) => f !== "cite" && f !== "year");
    return fs.length ? fs : ["cat", "act"];
  }
  function describe(cl) {
    if (cl.desc && cl.desc.ver === CL.ver) return cl.desc;
    const cs = cl.members.map((m) => m.c), S = cs.length;
    const [kf, kv] = cl.key.split("|");
    const single = kf !== "c";
    const lab = single ? [] : distinctive(cl, labelFields(), 2, 0.25);
    // cohesion: how many members actually share what the cluster is named after
    let cohesion = null, cohesionOf = "";
    if (single) { cohesion = 1; cohesionOf = shortVal(kf, kv); }
    else if (lab.length) { cohesion = lab[0].p; cohesionOf = shortVal(lab[0].f, lab[0].v); }
    else if (G.picked.has("cite")) {
      const tp = counts((c) => c.cited.map((x) => x.decision_no), cs)[0];
      if (tp) { cohesion = tp[1] / S; cohesionOf = "cite नि.नं. " + NE(tp[0]); }
    }
    const feats = distinctive(cl, DESC_FIELDS.filter((f) => !(single && f === kf)), 6, 0.2);
    const ys = cs.map(yearOf).filter(Boolean).sort((a, b) => a - b);
    const years = new Map(); for (const y of ys) years.set(y, (years.get(y) || 0) + 1);
    const outs = counts((c) => c.site_outcome, cs);
    const tp = clusterTopPrecedent(cl);
    cl.desc = {
      ver: CL.ver, lab, cohesion, cohesionOf, feats, years, y0: ys[0], y1: ys[ys.length - 1], ymed: ys.length ? ys[ys.length >> 1] : null,
      outs, outN: outs.reduce((s, [, n]) => s + n, 0),
      acts: notGeneric(counts((c) => c.acts, cs)).slice(0, 3), judges: counts((c) => c.judges, cs).slice(0, 3), tp,
    };
    return cl.desc;
  }
  const FIELD_LABEL = { cat: "Category", act: "Act", prov: "Section", judge: "Judge", prin: "Principle/Issue", type: "Case type", out: "Outcome", bench: "Bench", inst: "Institution", year: "Year", cite: "Citations" };
  const featChip = (x) => `<span class="clfeat" title="${esc(FIELD_LABEL[x.f] || x.f)}: ${esc(x.v)} — ${x.cnt} of the cluster's cases (${pct(x.p)}), ${x.lift.toFixed(1)}× as common as on screen"><i>${esc(FIELD_LABEL[x.f] || x.f)}</i>${esc(shortVal(x.f, x.v))} <small>${pct(x.p)} · ×${x.lift < 10 ? x.lift.toFixed(1) : Math.round(x.lift)}</small></span>`;
  // outcome colours are fixed by how common each outcome is on screen, so bars compare across clusters
  function outcomeColours() {
    if (CL.outCol && CL.outCol.ver === CL.ver) return CL.outCol.map;
    const order = counts((c) => c.site_outcome, (CL.scope || []).map((n) => n.c)).map(([v]) => v);
    const map = new Map(order.map((v, i) => [v, i < 6 ? PALETTE[i] : T.ink3]));
    CL.outCol = { ver: CL.ver, map };
    return map;
  }
  function outcomeBar(d) {
    if (!d.outN) return `<span class="hint">no outcome</span>`;
    const col = outcomeColours();
    const segs = d.outs.map(([v, n]) => `<span style="flex:${n};background:${col.get(v) || T.ink3}" title="${esc(v)}: ${n} (${pct(n / d.outN)})"></span>`).join("");
    const top = d.outs.slice(0, 2).map(([v, n]) => `${esc(v)} ${pct(n / d.outN)}`).join(" · ");
    return `<span class="clbar">${segs}</span><span class="clsub">${top}</span>`;
  }
  function yearSpark(d) {
    const Y0 = CL.yr0, Y1 = CL.yr1;
    if (!d.years.size || Y0 == null) return `<span class="hint">—</span>`;
    const W = 120, H = 18, span = Math.max(1, Y1 - Y0 + 1), bw = W / span, max = Math.max(...d.years.values());
    const bars = [...d.years].map(([y, n]) => `<rect x="${((y - Y0) * bw).toFixed(1)}" y="${(H - 1 - (H - 2) * Math.sqrt(n / max)).toFixed(1)}" width="${Math.max(1, bw - 0.4).toFixed(1)}" height="${((H - 2) * Math.sqrt(n / max) + 1).toFixed(1)}"/>`).join("");
    return `<svg class="clspark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><line x1="0" x2="${W}" y1="${H - 0.5}" y2="${H - 0.5}"/>${bars}</svg>` +
      `<span class="clsub">${NE(d.y0)}–${NE(d.y1)} · median ${NE(d.ymed)}</span>`;
  }
  const splitSelect = (cl) => {
    const kf = cl.key.split("|")[0];
    return `<select class="clsplit" data-cl="${esc(cl.key)}" title="Re-cluster only this cluster's cases by another factor">
      <option value="">Split by…</option>${GFACTORS.filter(([k]) => k !== kf).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select>`;
  };
  const clByKey = (k) => CL.list.find((c) => c.key === k);
  let CLSORT = "size";
  function crumbsHTML() {
    if (!DRILL.length) return "";
    const pk = (p) => p.map((f) => (FIELD_LABEL[f] || f)).join(" + ") || "no factor";
    const items = DRILL.map((d, i) => `<button class="linkbtn crumb" data-crumb="${i}" title="Go back to this level">${esc(i ? trunc(DRILL[i - 1].into, 28) : "All on screen")} <small>by ${esc(pk(d.picked))}</small></button>`);
    items.push(`<b>${esc(trunc(DRILL[DRILL.length - 1].into, 34))}</b> <small>by ${esc(pk([...G.picked]))}</small>`);
    return `<div class="crumbs">${items.join(" › ")}</div>`;
  }
  function explorerHTML() {
    const crumbs = crumbsHTML();
    if (!CL.list.length) {
      return `<div class="etype">Cluster explorer</div><h2>No clusters yet</h2>${crumbs}
        <p class="hint">Open <b>Group by</b> (top right of the graph) and tick one or more factors — e.g. Category, Act or Judge. The clusters then appear here with what sets each one apart.</p>`;
    }
    const rows = CL.list.map((cl) => ({ cl, d: describe(cl) }));
    const key = { size: (r) => -r.cl.members.length, cohesion: (r) => -(r.d.cohesion ?? -1), year: (r) => r.d.ymed ?? 1e9, yeard: (r) => -(r.d.ymed ?? -1) }[CLSORT];
    rows.sort((a, b) => key(a) - key(b));
    const inC = CL.byNode.size, all = (CL.scope || []).length, un = all - inC;
    const sortBtn = (k, l) => `<button class="linkbtn ${CLSORT === k ? "on" : ""}" data-clsort="${k}">${l}</button>`;
    const how = CL.implicit ? "grouped by category (no Group by factor picked)" : `grouped by ${[...G.picked].map((f) => FIELD_LABEL[f] || f).join(" + ")}`;
    return `<div class="etype">Cluster explorer · ${NE(CL.list.length)} clusters</div><h2>What the clusters are about</h2>${crumbs}
      <p class="hint">${NE(inC)} of ${NE(all)} cases on screen, ${esc(how)}. Features are the values over-represented in a cluster compared with everything on screen (share in the cluster · times as common).</p>
      <div class="clsort">Sort: ${sortBtn("size", "size")} ${sortBtn("cohesion", "cohesion")} ${sortBtn("year", "oldest")} ${sortBtn("yeard", "newest")}${EXT.clusterButtons ? EXT.clusterButtons() : ""}</div>
      <ol class="cltable">${rows.map(({ cl, d }) => `
        <li style="--cc:${cl.color}">
          <div class="clhead"><span class="cldot"></span><span class="clickable cltitle" data-clz="${esc(cl.key)}" title="Show this cluster on the graph">${esc(cl.label)}</span>
            <span class="n">${NE(cl.members.length)} cases</span></div>
          <div class="clgrid">
            <div><span class="cllab">Cohesion</span>${d.cohesion == null ? `<span class="hint">—</span>` : `<b>${pct(d.cohesion)}</b><span class="clsub" title="Share of the cluster's cases that have this">${esc(d.cohesionOf)}</span>`}</div>
            <div><span class="cllab">Decided</span>${yearSpark(d)}</div>
            <div><span class="cllab">Outcomes</span>${outcomeBar(d)}</div>
          </div>
          <div class="clfeats">${d.feats.map(featChip).join("") || `<span class="hint">nothing stands out from the rest of the screen</span>`}</div>
          <div class="clmeta">${d.tp ? `Most-cited precedent ${nn(d.tp.dn)} <small>(${NE(d.tp.n)}×)</small> · ` : ""}${d.judges.length ? "Judges: " + d.judges.map(([j, n]) => `${esc(j)} <small>${NE(n)}</small>`).join(", ") : ""}</div>
          <div class="clacts"><button class="btn small" data-clf="${esc(cl.key)}" title="Show only this cluster's cases on the graph (Esc to return)">Focus</button> <button class="btn small" data-clo="${esc(cl.key)}">Open cases</button> ${splitSelect(cl)}</div>
        </li>`).join("")}
        ${un > 0 ? `<li class="clun"><div class="clhead"><span class="cldot"></span><span>Not in any cluster</span><span class="n">${NE(un)} cases</span></div>
          <div class="hint">Groups smaller than 3 cases, cases that share none of the picked values, or clusters past the 40 largest.</div></li>` : ""}
      </ol>`;
  }
  function openExplorer(replace) {
    const html = explorerHTML();
    select(null); showClusterKeys(null);
    if (replace && panelStack.length && $("detail").querySelector(".cltable, .crumbs")) { panelStack[panelStack.length - 1] = { html, sel: null }; showPanel(html, true); }
    else showPanel(html);
  }
  window.NKPExplorer = () => openExplorer();
  // show one cluster on the graph: expand if collapsed, fit to its cases, light its hull for a moment
  function showCluster(cl) {
    if (CL.k > 0.5) { CL.state = "off"; updateCollapseBtn(); setTimeout(() => { if (CL.state === "off") CL.state = "auto"; }, 1500); }
    CL.pin = cl; CL.pinT = Date.now();
    showClusterKeys(cl);
    const set = new Set(cl.members);
    fitTo(cl.members.filter((n) => n.x != null), 700, 80);
  }
  // ---- drill-down: re-cluster only one cluster's cases by another factor, with breadcrumbs back up
  const DRILL = [];   // [{snap, picked, into}] one per level we went down from
  function syncFactorBoxes() {
    for (const b of $("g-factors").querySelectorAll("input")) b.checked = G.picked.has(b.value);
    $("gravcount").textContent = G.picked.size ? `· ${G.picked.size}` : "";
  }
  function splitCluster(cl, f) {
    DRILL.push({ snap: snapshot(), picked: CL.implicit ? [] : [...G.picked], into: cl.label });
    const ids = cl.members.map((m) => m.c.id);
    searchIds = new Set(ids); searchTerms = []; searchLabel = "cluster: " + cl.label;
    $("searchinfo").textContent = `${ids.length} judgement(s) in the cluster “${cl.label}”, split by ${FIELD_LABEL[f] || f}`;
    mode = "all"; focus = null; $("topn").value = "all";
    G.picked = new Set([f]); syncFactorBoxes();
    refresh();
    setTimeout(() => openExplorer(), 400);
  }
  function drillTo(i) {
    const d = DRILL[i]; if (!d) return;
    DRILL.length = i;
    const h = d.snap;
    mode = h.mode; focus = h.focus; WOPEN.clear();
    for (const [k, x] of Object.entries(FILTERS)) $(x.el).value = h.f[k];
    $("f-prov").value = h.prov; $("f-from").value = h.from; $("f-to").value = h.to; $("topn").value = h.topn; $("byrecent").checked = !!h.recent;
    $("q").value = h.q; searchIds = h.searchIds; searchTerms = h.searchTerms; searchLabel = h.searchLabel; $("searchinfo").textContent = h.info;
    if (h.stack) { STACK = h.stack.slice(); stackIds = h.stackIds; }
    G.picked = new Set(d.picked); syncFactorBoxes();
    refresh(h);
    setTimeout(() => openExplorer(), 300);
  }
  function wireClusters(d) {
    for (const e of d.querySelectorAll("[data-clz]")) e.onclick = () => { const cl = clByKey(e.dataset.clz); if (cl) showCluster(cl); else toast("That cluster is no longer on screen"); };
    for (const e of d.querySelectorAll("[data-clf]")) e.onclick = () => { const cl = clByKey(e.dataset.clf); if (cl) focusCluster(cl); else toast("That cluster is no longer on screen"); };
    for (const e of d.querySelectorAll("[data-clo]")) e.onclick = () => { const cl = clByKey(e.dataset.clo); if (cl) { showCluster(cl); openCluster(cl); } else toast("That cluster is no longer on screen"); };
    for (const e of d.querySelectorAll("select.clsplit")) e.onchange = () => { const cl = clByKey(e.dataset.cl); if (cl && e.value) splitCluster(cl, e.value); else if (!cl) toast("That cluster is no longer on screen"); };
    for (const e of d.querySelectorAll("[data-clsort]")) e.onclick = () => { CLSORT = e.dataset.clsort; openExplorer(true); };
    for (const e of d.querySelectorAll("[data-crumb]")) e.onclick = () => drillTo(+e.dataset.crumb);
    for (const e of d.querySelectorAll("[data-clexp]")) e.onclick = () => openExplorer();
  }

  function toast(msg, action, fn) {
    const t = $("toast");
    t.innerHTML = `<span>${esc(msg)}</span>${action ? `<button class="btn small">${esc(action)}</button>` : ""}`;
    t.classList.remove("hidden");
    if (action) t.querySelector("button").onclick = () => { fn(); t.classList.add("hidden"); };
    clearTimeout(t._h); t._h = setTimeout(() => t.classList.add("hidden"), 12000);
  }
  // ------------------------------------------------------------------ recentring
  // Fit the camera to what matters in the visible graph area (the canvas already excludes the sidebar and the
  // details half/panel): the focused node and its neighbourhood, or the topic's nodes. Never fights the user:
  // if they panned or zoomed since the view changed, automatic recentring is skipped.
  let fitSince = 0, userMovedAt = 0, userPannedAt = 0, panelOpenedAt = 0, keepCamOnce = false;
  // any press on the graph (a node too) means the user is working there: stop the remaining automatic refits, which
  // would otherwise slide nodes out from under the pointer for a few seconds after a search pick
  // capture phase: force-graph's zoom handler stops these events on the canvas, so a listener waiting for them to
  // bubble up never heard them, and the end-of-settling fit (~5 s after a new view) zoomed out under the reader
  for (const ev of ["wheel", "pointerdown", "mousedown", "touchstart"]) el.addEventListener(ev, () => { userMovedAt = Date.now(); }, { passive: true, capture: true });
  // the most a fit may zoom in: one or two cases must not swell to fill the screen
  const MAX_FIT_ZOOM = 3.2;
  function fitTo(list, ms, pad, outOnly) {
    if (!list.length) return;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const n of list) {
      const r = (n._r || radius(n)) + 14;        // room for the नि.नं. badge and the label
      x0 = Math.min(x0, n.x - r); x1 = Math.max(x1, n.x + r); y0 = Math.min(y0, n.y - r); y1 = Math.max(y1, n.y + r);
    }
    const w = Math.max(1, el.clientWidth - 2 * pad), h = Math.max(1, el.clientHeight - 2 * pad - 60);   // keep clear of the top bar
    let z = Math.max(0.05, Math.min(MAX_FIT_ZOOM, w / Math.max(1, x1 - x0), h / Math.max(1, y1 - y0)));
    if (outOnly) z = Math.min(z, Graph.zoom());   // an early fit, while the layout is still spreading out: never zoom in yet
    camTo((x0 + x1) / 2, (y0 + y1) / 2 - 30 / z, z, ms);
  }
  // where the camera should be to show the view: its nodes (pos(n) gives the position to use, e.g. where a node
  // is heading), and in Focus view the focused node in the middle of the visible area
  function viewTarget(list, pos = (n) => n) {
    list = list.filter((n) => !n.dim && pos(n) && pos(n).x != null);
    if (!list.length) return null;
    // a narrow map (a phone) can't spare desktop-sized margins: less padding, and less room kept for side headings
    const narrow = el.clientWidth < 560, side = narrow ? 95 : 140;
    const pad = narrow ? 16 : 50, sel = mode === "focus" ? list : list.filter((n) => n.kind !== "case" || !n.small || list.length < 60);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const n of sel) {
      const p = pos(n), r = (n._r || radius(n)) + 14;
      x0 = Math.min(x0, p.x - r); x1 = Math.max(x1, p.x + r); y0 = Math.min(y0, p.y - r); y1 = Math.max(y1, p.y + r);
    }
    // Focus view: the wedge headings and their "+N more" chips stay in the frame too
    if (mode === "focus") for (const w of WEDGES) {
      const c = Math.cos(w.ang), x = w.r * c, y = w.r * Math.sin(w.ang);
      x0 = Math.min(x0, c < -0.35 ? x - side : x - 60); x1 = Math.max(x1, c > 0.35 ? x + side : x + 60);
      y0 = Math.min(y0, y - 16); y1 = Math.max(y1, y + 40);
    }
    // Focus view: one fit that already has the focused node in the middle (the box is made symmetric around it),
    // instead of fitting the neighbourhood and then panning a second time
    const c = mode === "focus" && list.find((n) => n.centre);
    if (c) {
      const p = pos(c), hx = Math.max(p.x - x0, x1 - p.x), hy = Math.max(p.y - y0, y1 - p.y);
      x0 = p.x - hx; x1 = p.x + hx; y0 = p.y - hy; y1 = p.y + hy;
    }
    // keep clear of the view-title bar (taller, and lower, when the graph area is narrow)
    const vb = $("viewbar").getBoundingClientRect(), top = Math.max(pad + 60, vb.bottom - el.getBoundingClientRect().top + 10);
    const w = Math.max(1, el.clientWidth - 2 * pad), h = Math.max(1, el.clientHeight - top - pad);
    const z = Math.max(0.05, Math.min(MAX_FIT_ZOOM, w / Math.max(1, x1 - x0), h / Math.max(1, y1 - y0)));
    return { x: (x0 + x1) / 2, y: (y0 + y1) / 2 - (top - pad) / 2 / z, z };
  }
  // quiet: skip it when the camera is already about right (the end-of-settling check must not nudge for nothing)
  function recentre(force, early, quiet) {
    const t = viewTarget(Graph.graphData().nodes);
    if (!t) return;
    if (early) t.z = Math.min(t.z, Graph.zoom());
    let ms = 700;
    if (quiet) {
      const c = Graph.centerAt(), z = Graph.zoom();
      if (c && Math.abs(Math.log(t.z / z)) < 0.2 && Math.hypot(t.x - c.x, t.y - c.y) * z < 0.1 * Math.min(el.clientWidth, el.clientHeight)) return;
      ms = 900;
    }
    VIEWZ = t.z;
    camTo(t.x, t.y, t.z, ms);
  }
  function autoFit(early) { if (userMovedAt > fitSince || userPannedAt > fitSince) return; recentre(false, early, true); }

  // ---- view changes in one move. refresh() lets force-graph lay the new view out before drawing it (warm-up
  // ticks, time-boxed to ~150 ms so big views don't freeze), then for ~0.65 s: cases that stay slide from their old
  // places to their new ones, new nodes fade in where they settled, and the camera glides once to frame them.
  let MORPH = null, VIEWZ = 0;   // VIEWZ: the zoom that frames the current view (drift locks when zoomed in past it)
  const WARM = { on: false, n: 0, t0: 0, t1: 0, perNode: 0.007 };   // perNode: ms per node per tick, learned
  function warmTicks(count) { return Math.max(0, Math.min(150, Math.floor(150 / Math.max(0.05, WARM.perNode * count)))); }
  const easeInOut = (t) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);
  function fadeIn(n) { return n._born ? Math.min(1, (performance.now() - n._born) / 350) : 1; }
  function stepMorph() {
    const M = MORPH;
    if (!M) return;
    const now = performance.now();
    if (M.pending) {
      if (!M.nodes.length) { MORPH = null; return; }
      if (M.nodes[0].index == null) return;   // force-graph hasn't taken the new data (and run the warm-up) yet
      M.pending = false; M.t0 = now;
      if (WARM.on) {
        WARM.on = false;
        if (WARM.n > 4) WARM.perNode = 0.5 * WARM.perNode + 0.5 * ((WARM.t1 - WARM.t0) / (WARM.n - 1)) / M.nodes.length;
      }
      Graph.warmupTicks(0);
      for (const n of M.nodes) { n._to = { x: n.x, y: n.y }; n._born = n._from ? 0 : now; }
      const t = viewTarget(M.nodes, (n) => n._to);
      if (t) VIEWZ = t.z;
      if (t && userMovedAt <= fitSince) camTo(t.x, t.y, t.z, M.ms, easeInOut);
    }
    const t = Math.min(1, (now - M.t0) / M.ms), e = easeInOut(t);
    // the layout holds still while it morphs; the simulation picks up from the settled places afterwards
    for (const n of M.nodes) {
      if (!n._to) continue;
      if (n._from) { n.x = n._from.x + (n._to.x - n._from.x) * e; n.y = n._from.y + (n._to.y - n._from.y) * e; }
      else { n.x = n._to.x; n.y = n._to.y; }
      n.vx = 0; n.vy = 0; n._pvx = 0; n._pvy = 0;
    }
    if (t >= 1) { for (const n of M.nodes) { n._from = null; n._to = null; } MORPH = null; }
  }

  // ------------------------------------------------------------------ motion
  // slow spin of entity shapes and dashed rings, plus a gentle orbital drift of the layout.
  // MOTION.k eases between 0 (paused) and 1 so stopping and resuming are smooth.
  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MOTION = { on: localStorage.getItem("nkp-motion") != null ? localStorage.getItem("nkp-motion") === "1" : !reduceMotion,
                   k: 0, t: 0, last: 0, dragging: false, overPanel: false, settleUntil: 0 };
  const hashOf = (id) => { let h = 0; for (const ch of String(id)) h = (h * 31 + ch.charCodeAt(0)) | 0; return h; };
  const spinOf = (n) => {            // one turn in 30-60 s, own phase, alternate directions
    if (n._spin == null) { const h = hashOf(n.id); n._spin = { phase: (h & 1023) / 1023 * 6.283, dir: h & 1 ? 1 : -1, period: 30 + (Math.abs(h >> 10) % 31) }; }
    return n._spin.phase + n._spin.dir * (MOTION.t / n._spin.period) * 6.283;
  };
  function motionWanted() {
    // held still while something is picked (its page is open): nodes don't wander off while you read about them
    // and locked once you zoom in past the view's own framing: you're looking closely, nothing should move
    return MOTION.on && !hoverNode && !MOTION.dragging && !tipNode && !MOTION.overPanel && Date.now() > MOTION.settleUntil &&
      selected == null && !(VIEWZ && Graph.zoom() > VIEWZ * 1.25);
  }
  function stepMotion() {
    const now = performance.now(), dt = MOTION.last ? Math.min(0.1, (now - MOTION.last) / 1000) : 0;
    MOTION.last = now;
    MOTION.k += ((motionWanted() ? 1 : 0) - MOTION.k) * Math.min(1, dt * 2.5);   // ~0.5 s ease in/out
    if (MOTION.k < 0.002) return;
    MOTION.t += dt * MOTION.k;
    // anchored drift: each node circles its own resting place (radius ~2.5, one turn in 9-15 s, own phase).
    // It used to orbit the whole layout around the middle, which carried clusters off screen when zoomed in.
    // Each frame applies only the change in the offset, so a node never strays more than the radius from its place.
    for (const n of Graph.graphData().nodes) {
      if (n.fx != null || n.x == null) continue;
      if (n._bob == null) { const h = hashOf(n.id); n._bob = { ph: (h & 1023) / 1023 * 6.283, w: 6.283 / (9 + (Math.abs(h >> 10) % 7)), ox: 0, oy: 0 }; }
      const b = n._bob, a = b.ph + MOTION.t * b.w, R = 2.5 * MOTION.k;
      const ox = R * Math.cos(a), oy = R * Math.sin(a) * 0.7;
      n.x += ox - b.ox; n.y += oy - b.oy; b.ox = ox; b.oy = oy;
    }
  }
  function shapePathRot(ctx, shape, x, y, r, ang) {
    if (!ang) return shapePath(ctx, shape, x, y, r);
    ctx.save(); ctx.translate(x, y); ctx.rotate(ang); shapePath(ctx, shape, 0, 0, r); ctx.restore();
  }

  function shapePath(ctx, shape, x, y, r) {
    ctx.beginPath();
    if (shape === "diamond") { ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y); ctx.closePath(); }
    else if (shape === "square") ctx.rect(x - r * 0.8, y - r * 0.8, r * 1.6, r * 1.6);
    else if (shape === "triangle") { ctx.moveTo(x, y - r); ctx.lineTo(x + r * 0.95, y + r * 0.7); ctx.lineTo(x - r * 0.95, y + r * 0.7); ctx.closePath(); }
    else ctx.arc(x, y, r, 0, 2 * Math.PI);
  }
  function label(ctx, text, x, y, scale, col, size = 11, bold = false, font = DISPLAY) {
    const fs = Math.max(LZ * size / scale, 1.8);
    ctx.font = `${bold ? "700 " : "500 "}${fs}px ${font}`; ctx.textAlign = "center"; ctx.textBaseline = "top";
    ctx.lineWidth = 3 / scale; ctx.strokeStyle = rgba(T.paper, 0.9); ctx.lineJoin = "round"; ctx.strokeText(text, x, y);
    ctx.fillStyle = col; ctx.fillText(text, x, y);
  }
  // A case's label on the graph. When many cases on screen share one title (a topic search: a dozen
  // "जबरजस्ती करणी" circles), the title tells them apart from nothing, so those show the parties instead.
  let commonSubjects = new Set();
  const titleKey = (s) => String(s || "").replace(/[।.\s]+/g, "").replace(/[ीू]/g, (ch) => (ch === "ी" ? "ि" : "ु"));
  function sameTitles(nodes) {
    const n = new Map();
    for (const x of nodes) if (x.kind === "case" && !x.small) { const k = titleKey(x.c.subject); n.set(k, (n.get(k) || 0) + 1); }
    return new Set([...n].filter(([, k]) => k >= 3).map(([t]) => t));
  }
  function nodeTitle(c) {
    if (commonSubjects.has(titleKey(c.subject)) && c.party_line) {
      const [a, b] = c.party_line.split(" वि. ");
      const s = (x) => trunc(String(x || "").replace(/\s*समेत$/, ""), 16);
      return b ? `${s(a)} वि. ${s(b)}` : trunc(a, 28);
    }
    return trunc(c.subject, 25);
  }
  // the visible part of the graph, refreshed once per frame by the grid pass
  let VIEW = null;
  const onScreen = (n) => !VIEW || (n.x >= VIEW.x0 && n.x <= VIEW.x1 && n.y >= VIEW.y0 && n.y <= VIEW.y1);
  // in a focus view the centre is selected, which lights every neighbour: name only each wedge's top three then
  const wedgeQuiet = (n) => mode === "focus" && (n.wr != null || n.wp) && (!hoverNode || hoverNode.centre);
  // a ruling a later bench overruled (red) or disagreed with (gold): a stroke through its dot, and its number framed
  const laterOf = (dn) => (window.NK_LATER || {})[dn];
  const laterCol = (dn) => (laterOf(dn).s === "overruled" ? T.red : T.gold);
  function laterStroke(ctx, dn, x, y, r, scale) {
    const d = (r + Math.max(2.5, 3 / scale)) * 0.71;
    ctx.lineCap = "round";
    for (const [w, col] of [[4.6, T.paper], [2.2, laterCol(dn)]]) {
      ctx.beginPath(); ctx.moveTo(x - d, y + d); ctx.lineTo(x + d, y - d);
      ctx.lineWidth = Math.max(w * Math.min(1, r / 6), w * 0.55 / scale); ctx.strokeStyle = col; ctx.stroke();
    }
    ctx.lineCap = "butt";
  }
  function drawNode(n, ctx, scale) {
    if (isCollapsed(n)) return;
    const target = radius(n) * (n.small || n.kind === "ent" || n.centre ? 1 : 1 + 0.9 * (n.cn || 0) ** 1.5);
    n._r = n._r == null ? target : n._r + (target - n._r) * 0.12;   // sizes glide when weights change
    const r = n._r;
    const faded = n.dim || (highlight.size && !highlight.has(n.id));
    const lit = highlight.size && highlight.has(n.id);
    ctx.globalAlpha = (faded ? 0.18 : isLoose(n) ? 0.22 : 1) * fadeIn(n);
    if (n.kind === "case") {
      // monochrome first: key precedents are solid ink, topic cases small hollow dots
      const col = colorMap.get(colorKey(n.c)) || T.ink3;
      if (n.glow > 0 && !faded && !isLoose(n)) {   // most connected: a soft bloom in the node's own colour
        const R = r * (1.9 + 2.4 * n.glow), a = ctx.globalAlpha;
        ctx.globalAlpha = a * (0.35 + 0.65 * n.glow);
        ctx.drawImage(glowSprite(col), n.x - R, n.y - R, 2 * R, 2 * R);
        ctx.globalAlpha = a;
      }
      if (isRecent(n.c) && !n.dim && !n.small) {   // recent: a quiet olive ring, no animation
        ctx.beginPath(); ctx.arc(n.x, n.y, r + 2.6, 0, 2 * Math.PI);
        ctx.strokeStyle = T.gold; ctx.lineWidth = 1.5;
        if (MOTION.k > 0.002 && onScreen(n)) { ctx.setLineDash([5, 2.2]); ctx.lineDashOffset = -spinOf(n) * (r + 2.6); }
        ctx.stroke(); ctx.setLineDash([]); ctx.lineDashOffset = 0;
      }
      ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 2 * Math.PI);
      if (n.small) { ctx.globalAlpha *= 0.7; ctx.fillStyle = T.citer; ctx.fill(); }
      else if ($("colorby").value === "category" && (!n.c.categories.length || isCatUnc(n.c))) {
        // solid = case type from the मुद्दा line; hollow ring = only guessed from the headnotes; grey ring = no case type
        // a faint fill of its own colour, so a ring reads as "paler, unsure" rather than a hole when zoomed out
        ctx.fillStyle = rgba(col, T.dark ? 0.3 : 0.22); ctx.fill(); ctx.lineWidth = Math.max(r * 0.34, 1.2 / scale); ctx.strokeStyle = col; ctx.stroke();
      }
      else { ctx.fillStyle = col; ctx.fill(); }
      if (n.role) { ctx.lineWidth = 2; ctx.strokeStyle = n.role === "petitioner" ? T.olive : T.red; ctx.stroke(); }
      if (selected === n.id || n.centre) { ctx.beginPath(); ctx.arc(n.x, n.y, r + 1.8, 0, 2 * Math.PI); ctx.lineWidth = selected === n.id ? 2 : 1.2; ctx.strokeStyle = selected === n.id ? T.red : T.ink2; ctx.stroke(); }
      if (laterOf(n.c.decision_no)) laterStroke(ctx, n.c.decision_no, n.x, n.y, r, scale);
      // labels only where they help: hover, selection, the focus centre, a few key precedents, or when zoomed in
      const show = onScreen(n, ctx) && (hoverNode === n || selected === n.id || n.centre || (lit && keyPick == null && !wedgeQuiet(n)) || scale > 2.6) ||
        (n.key && n.prec && n.prec.rank < 6) || (mode === "focus" && (n.wr != null ? n.wr < 3 : focusCases <= 12));
      if (show && !faded && !n.small) {
        label(ctx, nodeTitle(n.c), n.x, n.y + r + 2, scale, T.ink, n.key || n.centre ? 12.5 : 11, true);
      }
      if (EXT.nodeBadge && !n.small && !faded) EXT.nodeBadge(ctx, "c:" + n.c.id, n.x, n.y, r, scale, T);
    } else if (n.kind === "ext") {
      if (n.glow > 0 && !faded && !isLoose(n)) {
        const R = r * (1.9 + 2.4 * n.glow), a = ctx.globalAlpha;
        ctx.globalAlpha = a * (0.3 + 0.6 * n.glow);
        ctx.drawImage(glowSprite(T.extKey), n.x - R, n.y - R, 2 * R, 2 * R);
        ctx.globalAlpha = a;
      }
      ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 2 * Math.PI);
      ctx.fillStyle = rgba(T.ext, 0.14); ctx.fill();
      ctx.strokeStyle = n.key ? T.extKey : T.ext; ctx.setLineDash([2.2, 1.8]); ctx.lineWidth = n.key ? 1.5 : 0.8;
      if (MOTION.k > 0.002 && onScreen(n)) ctx.lineDashOffset = -spinOf(n) * r;
      ctx.stroke(); ctx.setLineDash([]); ctx.lineDashOffset = 0;
      if (selected === n.id || n.centre) { ctx.beginPath(); ctx.arc(n.x, n.y, r + 2.2, 0, 2 * Math.PI); ctx.lineWidth = selected === n.id ? 2 : 1.2; ctx.strokeStyle = selected === n.id ? T.red : T.ink2; ctx.stroke(); }
      if (EXT.nodeBadge && !faded) EXT.nodeBadge(ctx, "x:" + n.ref.decision_no, n.x, n.y, r, scale, T);
    } else if (n.kind === "bul") {      // a bulletin summary: a small open square, unlike any judgement
      shapePath(ctx, "square", n.x, n.y, r);
      ctx.fillStyle = T.paper; ctx.fill(); ctx.lineWidth = 1.3; ctx.strokeStyle = T.ink2; ctx.stroke();
      if (selected === n.id) { shapePath(ctx, "square", n.x, n.y, r + 2.2); ctx.lineWidth = 2; ctx.strokeStyle = T.red; ctx.stroke(); }
      if (!faded && (hoverNode === n || selected === n.id || (scale > 2.6 && onScreen(n)))) label(ctx, trunc(n.b.subject || "", 25), n.x, n.y + r + 2, scale, T.ink2, 10.5);
    } else {
      const st = ENT[n.ent] || ENT.prin;
      const ang = MOTION.k > 0.002 && onScreen(n) ? spinOf(n) : 0;
      shapePathRot(ctx, st.shape, n.x, n.y, r, ang);
      ctx.fillStyle = st.color; ctx.fill();
      if (n.centre || selected === n.id) { shapePathRot(ctx, st.shape, n.x, n.y, r + 2.2, ang); ctx.lineWidth = selected === n.id ? 2 : 1.2; ctx.strokeStyle = selected === n.id ? T.red : T.ink2; ctx.stroke(); }
      if (n.centre || selected === n.id || (mode === "focus" && !n.wp && (n.wr == null || n.wr < 3)) || scale > 1.8 || hoverNode === n || (lit && keyPick == null && !wedgeQuiet(n))) label(ctx, trunc(n.label, n.centre ? 60 : 34), n.x, n.y + r + 2, scale, T.ink, n.centre ? 13 : 10.5, n.centre || n.ent === "judge");
    }
    ctx.globalAlpha = 1;
  }
  // a row clicked in the colour key highlights every case of that colour, until a node is hovered or the background clicked
  let keyPick = null;
  function setHighlight(n) {
    if (n && n.trail && n !== hoverNode) n = null;   // the node carried over from the last view: don't dim the new view for it
    highlight = new Set();
    if (keyPick != null && (!n || n !== hoverNode)) {
      for (const x of Graph.graphData().nodes) if (x.kind === "case" && !x.small && colorKey(x.c) === keyPick) highlight.add(x.id);
      return;
    }
    if (!n) return;
    highlight.add(n.id);
    for (const l of Graph.graphData().links) {
      if (l.type && l.type.endsWith("-weak")) continue;
      if (id(l.source) === n.id) highlight.add(id(l.target));
      if (id(l.target) === n.id) highlight.add(id(l.source));
    }
  }
  // ------------------------------------------------------------------ hover research cards
  let cardCache = new Map(), rankIndex = new Map(), tipTimer = null, tipNode = null;
  function scheduleTip(n) {
    if (n === tipNode) return;
    tipNode = n;
    clearTimeout(tipTimer);
    const t = $("tooltip");
    if (!n) { t.style.display = "none"; return; }
    tipTimer = setTimeout(() => {
      if (tipNode !== n) return;
      t.innerHTML = cardFor(n); t.style.display = "block"; placeTip();
    }, 170);
  }
  function cardFor(n) {
    const a = anchorNode(), an = a && a !== n && !n.hullOf && !n.cluster ? a : null;
    const key = n.id + "|" + mode + "|" + (an ? an.id : "") + (n.cluster ? "|" + highlight.size + "|" + keyPick : "");   // cluster cards show the highlighted count
    if (!cardCache.has(key)) cardCache.set(key, (an ? connCard(n, an) : "") + buildCard(n));
    return cardCache.get(key);
  }

  // ------------------------------------------------------------------ connection to the node in focus
  // In Focus view the anchor is the centre node; elsewhere it is the selected case. Worked out only for the
  // hovered node (graph path + what the two share), cached; citation passages load on demand.
  let CONN = null;
  const connCache = new Map(), passCache = new Map(), passLoading = new Set();
  function anchorNode() {
    const ns = Graph.graphData().nodes;
    if (mode === "focus") return ns.find((x) => x.centre) || null;
    if (selCase() != null) return ns.find((x) => x.id === selected) || null;
    return null;
  }
  let adjMemo = { d: null, n: -1, m: null };
  function adjacency() {
    const d = Graph.graphData();
    if (adjMemo.d === d && adjMemo.n === d.links.length) return adjMemo.m;
    const m = new Map(), put = (a, b, l) => { if (!m.has(a)) m.set(a, []); m.get(a).push([b, l]); };
    for (const l of d.links) { const s = id(l.source), t = id(l.target); put(s, t, l); put(t, s, l); }
    adjMemo = { d, n: d.links.length, m };
    return m;
  }
  const isWeak = (l) => !!(l.type && l.type.endsWith("-weak"));
  function connPath(n, a) {
    const adj = adjacency();
    const direct = (adj.get(n.id) || []).filter(([x]) => x === a.id).map(([, l]) => l);
    if (direct.length) return { links: direct, via: [] };
    const toA = new Map();
    for (const [x, l] of adj.get(a.id) || []) if (!toA.has(x) || isWeak(toA.get(x))) toA.set(x, l);
    const paths = [];
    for (const [m, l1] of adj.get(n.id) || []) if (m !== a.id && toA.has(m)) paths.push({ m, l1, l2: toA.get(m) });
    paths.sort((p, q) => (isWeak(p.l1) + isWeak(p.l2)) - (isWeak(q.l1) + isWeak(q.l2)));
    const seen = new Set(), top = paths.filter((p) => !seen.has(p.m) && seen.add(p.m)).slice(0, 4);
    return { links: top.flatMap((p) => [p.l1, p.l2]), via: top.map((p) => p.m) };
  }
  function linkLabel(l) {
    const ty = (l.type || "").replace(/-weak$/, ""), s = l.source, t = l.target;
    const entOf = (k) => (s.kind === "ent" && s.ent === k ? s : t.kind === "ent" && t.ent === k ? t : null);
    if (ty === "cite") return "cites";
    if (ty === "judge") return "same judge";
    if (ty === "act") return "law";
    if (ty === "prov") { const p = entOf("prov"); return p ? NE(trunc(p.label.split(" — ")[1] || "section", 24)) : "section"; }
    if (ty === "inst") {
      const c = s.kind === "case" ? s : t.kind === "case" ? t : null, i = entOf("inst");
      const r = c && i ? (c.c.institutions.find((x) => x.name === i.label) || {}).role : i && i.role;
      return r || "party";
    }
    if (ty === "prin") return "principle";
    return ty || "linked";
  }
  function setConn(n) {
    CONN = null;
    const a = n && anchorNode();
    if (!a || a === n || n.hullOf || n.cluster || isCollapsed(n)) return;
    const p = connPath(n, a);
    if (!p.links.length) return;
    CONN = { n, a, links: new Set(p.links), via: p.via };
    highlight = new Set([n.id, a.id, ...p.via]);
  }
  const nodeName = (x) => !x ? "" : x.kind === "case" ? nn(x.c.decision_no) : x.kind === "ext" ? nn(x.ref.decision_no) : x.kind === "bul" ? `<b>${esc(trunc(x.b.subject, 34))}</b>` : `<b>${esc(trunc(x.label, 34))}</b>`;
  const plainGeneric = (v) => GENERIC_ACTS.some((g) => v.startsWith(g));
  function sharedBits(c1, c2) {
    const inter = (x, y) => x.filter((v) => y.includes(v)), out = [];
    const j = inter(c1.judges, c2.judges);
    if (j.length) out.push(`<span class="tc-ck">Same judge</span> ${j.slice(0, 3).map(esc).join(", ")}`);
    const ps = inter(c1.provisions, c2.provisions).filter(tellingLaw);
    const as = ps.length ? [] : inter(c1.acts, c2.acts).filter((a) => !plainGeneric(a));
    if (ps.length) out.push(`<span class="tc-ck">Shared law</span> ${ps.slice(0, 2).map((p) => esc(lawShort(p))).join(" · ")}`);
    else if (as.length) out.push(`<span class="tc-ck">Shared law</span> ${as.slice(0, 2).map((a) => esc(shortAct(a))).join(" · ")}`);
    for (const i of c1.institutions) {
      const o = c2.institutions.find((x) => x.name === i.name);
      if (o) { out.push(`<span class="tc-ck">${o.role === i.role ? "Same " + (i.role === "petitioner" ? "petitioner" : "respondent") : "Same party"}</span> ${esc(trunc(i.name, 40))}${o.role !== i.role ? ` <small>(${i.role} here, ${o.role} there)</small>` : ""}`); break; }
    }
    const iss = (c) => (c.about || []).filter((t) => t.t === "issue").map((t) => t.l);
    const ci = inter(iss(c1), iss(c2));
    const cat = inter(c1.categories, c2.categories);
    if (ci.length) out.push(`<span class="tc-ck">Same issue</span> ${ci.slice(0, 2).map(esc).join(", ")}`);
    else if (cat.length) out.push(`<span class="tc-ck">Same topic</span> ${esc(cat[0].split(" / ")[0])}`);
    const both = inter(c1.cited.map((k) => k.decision_no), c2.cited.map((k) => k.decision_no));
    if (both.length) out.push(`<span class="tc-ck">Both cite</span> ${both.slice(0, 3).map((d) => nn(d)).join("")}`);
    return out;
  }
  // how an entity relates to a case (judge on the bench, law relied on, party ...)
  function entRole(e, c, entHovered) {
    const v = e.label;
    if (!c) return null;
    if (e.ent === "judge") return c.judges.includes(v) ? (entHovered ? "Judge on the bench of the case in focus" : "Sat on this case's bench") : null;
    if (e.ent === "act" || e.ent === "prov") {
      const has = e.ent === "act" ? c.acts.includes(v) : c.provisions.includes(v);
      return has ? { text: entHovered ? "Law relied on by the case in focus" : "This case relies on it", pass: { cid: c.id, type: e.ent, v } } : null;
    }
    if (e.ent === "inst") { const i = c.institutions.find((x) => x.name === v); return i ? `${entHovered ? "Party in the case in focus" : "A party here"}: <b>${i.role}</b>` : null; }
    if (e.ent === "prin") return c.principle_tags.includes(v) ? "Principle tag of the case" : null;
    return null;
  }
  function passKey(p) { return p.dn != null ? `c:${p.cid}:${p.dn}` : `m:${p.cid}:${p.type}:${p.v}`; }
  function loadPass(p, n) {
    const k = passKey(p);
    if (passCache.has(k) || passLoading.has(k)) return;
    passLoading.add(k);
    const url = p.dn != null ? `/api/citecontext/${p.cid}/${p.dn}` : `/api/case/${p.cid}/mentions?${p.type === "prov" ? "section" : "act"}=${encodeURIComponent(p.v)}`;
    fetch(url).then((r) => r.json()).then((j) => {
      passCache.set(k, ((j.passages || j.mentions || [])[0]) || null);
      passLoading.delete(k);
      for (const key of [...connCache.keys()]) if (key.startsWith(n.id + ">")) connCache.delete(key);
      for (const key of [...cardCache.keys()]) if (key.startsWith(n.id + "|")) cardCache.delete(key);
      if (tipNode === n) { $("tooltip").innerHTML = cardFor(n); placeTip(); }
    }).catch(() => { passCache.set(k, null); passLoading.delete(k); });
  }
  function passHtml(p, n) {
    if (!p) return "";
    const k = passKey(p);
    if (!passCache.has(k)) { loadPass(p, n); return L("cpass", `<span class="m">Finding the passage…</span>`); }
    const x = passCache.get(k);
    if (!x) return "";
    const where = x.where === "headnote" ? "Headnote" : x.where === "related" ? "Related laws" : x.para ? `प्रकरण ${NE(x.para)}` : "Judgement text";
    return L("cpass", `<span class="tc-cw">${where}${x.quoted ? " · quotes its headnote" : ""}</span>${x.html}`);
  }
  function connCard(n, a) {
    const key = n.id + ">" + a.id;
    if (connCache.has(key)) return connCache.get(key);
    const rows = [];
    let pass = null;
    const dnOf = (x) => (x.kind === "case" ? x.c.decision_no : x.kind === "ext" ? x.ref.decision_no : null);
    const isDoc = (x) => x.kind === "case" || x.kind === "ext";
    if (isDoc(n) && isDoc(a)) {
      const nd = dnOf(n), ad = dnOf(a);
      if (n.kind === "case" && n.c.cited.some((k) => k.decision_no === ad)) { rows.push(`<b>Cites</b> ${nodeName(a)}`); pass = { cid: n.c.id, dn: ad }; }
      if (a.kind === "case" && a.c.cited.some((k) => k.decision_no === nd)) { rows.push(`<b>Is cited by</b> ${nodeName(a)}`); pass = pass || { cid: a.c.id, dn: nd }; }
      if (n.kind === "case" && a.kind === "case") rows.push(...sharedBits(n.c, a.c));
    } else if (n.kind === "ent" && a.kind === "case") {
      const r = entRole(n, a.c, true);
      if (r) { rows.push(r.text || r); pass = r.pass || null; }
    } else if (n.kind === "case" && a.kind === "ent") {
      const r = entRole(a, n.c, false);
      if (r) { rows.push(r.text || r); pass = r.pass || null; }
    } else if (n.kind === "ent" && a.kind === "ent") {
      const k = casesOfEntity(a.ent, a.label).filter((c) => entityValues(n.ent, c).includes(n.label)).length;
      if (k) rows.push(`Together in <b>${NE(k)}</b> case(s)`);
    } else if (n.kind === "ent" && a.kind === "ext") {
      const k = CASES.filter((c) => c.cited.some((x) => x.decision_no === a.ref.decision_no) && entityValues(n.ent, c).includes(n.label)).length;
      if (k) rows.push(`In <b>${NE(k)}</b> of the cases citing it`);
    } else if (n.kind === "ext" && a.kind === "ent") {
      const k = casesOfEntity(a.ent, a.label).filter((c) => c.cited.some((x) => x.decision_no === n.ref.decision_no)).length;
      if (k) rows.push(`Cited by <b>${NE(k)}</b> of its cases`);
    }
    if (CONN && CONN.n === n && CONN.via.length) {
      const byIdN = new Map(Graph.graphData().nodes.map((x) => [x.id, x]));
      rows.push(`<span class="tc-ck">via</span> ${CONN.via.slice(0, 3).map((v) => nodeName(byIdN.get(v))).join(" ")}`);
    }
    if (!rows.length) { connCache.set(key, ""); return ""; }
    const html = `<div class="tc-conn"><div class="tc-connh">Connection to ${nodeName(a)}</div>${rows.map((r) => `<div class="tc-crow">${r}</div>`).join("")}${passHtml(pass, n)}</div>`;
    if (!pass || passCache.has(passKey(pass))) connCache.set(key, html);
    return html;
  }
  const surname = (j) => j.split(" ").slice(-1)[0];
  const realAct = (a) => /(ऐन|संहिता|संविधान|नियमावली)(,\s*\d{4})?$/.test(a) && a.split(" ").length <= 9;
  const shortAct = (a) => trunc(a.replace(/,\s*\d{4}$/, ""), 30);
  const lawShort = (p) => { const [a, sec] = p.split(" — "); return sec ? `${shortAct(a)} — ${NE(sec)}` : shortAct(a); };
  const viewCases = () => Graph.graphData().nodes.filter((x) => x.kind === "case" && !x.dim).map((x) => x.c);
  const splitStr = (pairs, k = 4) => pairs.slice(0, k).map(([v, c]) => `${esc(v)} ${NE(c)}`).join(" · ");
  const L = (cls, html) => (html ? `<div class="tc-${cls}">${html}</div>` : "");

  function buildCard(n) {
    if (n.hullOf) return clusterCard(n.hullOf);
    if (n.cluster) {
      const c = n.c;
      return L("head", `<span class="tc-kind">${esc((GF[c.f] || { label: "Cluster" }).label)}</span>`) + L("title", esc(c.label)) +
        L("why", `${NE(c.members.length)} case(s) in this view drawn to this value`);
    }
    if (n.kind === "case") {
      const c = n.c, x = rankIndex.get(c.id);
      const date = c.decision_date_bs ? `${NE(c.decision_date_bs)}${c.decision_date_ad ? ` <small>${c.decision_date_ad}</small>` : ""}` : "";
      const meta = [kindOf(c), c.site_outcome].filter(Boolean).map(esc).join(" · ");
      const js = c.judges.length > 2 ? c.judges.map(surname) : c.judges;
      const laws = c.provisions.filter(tellingLaw).slice(0, 3);
      const lawsTxt = (laws.length ? laws.map(lawShort) : c.acts.filter((a) => realAct(a) && !GENERIC_ACTS.some((g) => a.startsWith(g))).slice(0, 2).map(shortAct)).map(esc).join(" · ");
      const topic = x ? x.topic : 0, all = citeAll.get(c.decision_no) || 0;
      const why = [`cited by ${NE(topic)} in this topic`, `${NE(all)} overall`, `cites ${NE(c.cited.length)}`]
        .concat(isRecent(c) ? [`<span class="recent">● recent</span>`] : []).concat([`${NE(n.conn || 0)} links here`]).join(" · ");
      return L("head", `${nn(c.decision_no)}<span class="tc-ref">${nkpRef(c).replace(/, नि\.नं\..*$/, "")}</span>`) +
        L("date", date) +
        L("title", esc(trunc(c.subject, 70))) +
        L("tags", topAbout(c).map((t) => aboutChip(t, false)).join("")) +
        L("parties", esc(c.party_line || c.short_parties || "")) +
        L("meta", meta) +
        L("meta", [benchNe(c), js.join(", ")].filter(Boolean).map(esc).join(" · ")) +
        L("laws", lawsTxt) +
        (c.key_principle ? L("prin", `<span class="tc-rl">${c.ratio_source === "text" ? "Holding (from text)" : "Ratio"}</span>${esc(c.key_principle)}`) : "") +
        L("why", why) +
        L("hint", mode === "focus" && n.centre ? "Click: details" : "Click: details · then “Focus” for its judges, laws and citations");
    }
    if (n.kind === "ext") {
      const dn = n.ref.decision_no;
      const citers = CASES.filter((c) => c.cited.some((k) => k.decision_no === dn)).sort((a, b) => b.pub_order - a.pub_order);
      const here = viewCases().filter((c) => c.cited.some((k) => k.decision_no === dn)).length;
      return L("head", `${nn(dn)}<span class="tc-ref">${nkpRef(null, n.ref).replace(/,?\s*नि\.नं\..*$/, "")}</span>`) +
        L("title", "Precedent not downloaded yet") +
        L("why", `cited by ${NE(here)} case(s) here · ${NE(citers.length)} overall`) +
        citers.slice(0, 3).map((c) => L("cite", `${nn(c.decision_no)} ${esc(trunc(c.subject, 34))}`)).join("") +
        L("hint", "Click: see who cites it" + (EXT.fetchButton ? " · fetch it from NKP" : ""));
    }
    if (n.kind === "bul") {
      const b = BUL.card(n);
      return L("head", `<span class="tc-kind">Bulletin summary</span>`) + L("title", esc(b.title)) + L("parties", esc(b.parties)) + L("meta", esc(b.meta)) +
        L("meta", esc(b.cite)) + L("prin", esc(trunc(b.first, 260))) + L("hint", "The court's own short summary, not the full judgement. Click: read it");
    }
    // entities
    const st = ENT[n.ent] || ENT.prin, v = n.label;
    const all = casesOfEntity(n.ent, v), inView = viewCases().filter((c) => entityValues(n.ent, c).includes(v)).length;
    const head = L("head", `<span class="tc-kind">${st.label} · ${st.ne}</span>`) + L("title", esc(v)) +
      L("why", `${NE(inView)} case(s) in this view · ${NE(all.length)} in all`);
    const topPrec = () => { const r = rankPrecedents(all).filter((x) => x.topic > 0)[0]; return r ? L("meta", `Top precedent here: ${nn(r.dn)} ${r.c ? esc(trunc(r.c.subject, 28)) : ""}`) : ""; };
    if (n.ent === "judge") {
      const yrs = all.map((c) => +(c.decision_date_bs || "").slice(0, 4)).filter(Boolean);
      const acts = notGeneric(counts((c) => c.acts, all)).filter(([a]) => realAct(a)).slice(0, 3).map(([a]) => shortAct(a));
      const co = counts((c) => c.judges, all).filter(([j]) => j !== v).slice(0, 3).map(([j]) => j);
      return head + L("meta", yrs.length ? `Decisions ${NE(Math.min(...yrs))}–${NE(Math.max(...yrs))} BS` : "") +
        L("meta", splitStr(counts(benchNe, all), 3)) +
        L("laws", acts.map(esc).join(" · ")) +
        L("meta", co.length ? `Often sat with ${co.map(esc).join(", ")}` : "") +
        L("meta", splitStr(counts((c) => c.site_outcome, all))) + L("hint", "Click: judge page · Focus from there");
    }
    if (n.ent === "act") {
      const secs = counts((c) => c.provisions.filter((p) => actOf(p) === v), all).slice(0, 3).map(([p, k]) => `${NE(p.split(" — ")[1] || p)} (${NE(k)})`);
      return head + L("laws", secs.length ? `Most cited: ${secs.map(esc).join(" · ")}` : "") + topPrec() + L("hint", "Click: act page");
    }
    if (n.ent === "prov") {
      return head + L("meta", `Part of ${esc(shortAct(actOf(v)))}`) + topPrec() +
        L("hint", mode === "focus" && focus && focus.type === "case" ? "Click: where and how this case cites it" : "Click: section page");
    }
    if (n.ent === "inst") {
      const roles = { petitioner: [], respondent: [] };
      for (const c of all) for (const i of c.institutions) if (i.name === v && roles[i.role]) roles[i.role].push(c);
      return head +
        L("meta", `<span class="role-p">As petitioner ${NE(roles.petitioner.length)}</span>${roles.petitioner.length ? ": " + splitStr(counts((c) => c.site_outcome, roles.petitioner), 3) : ""}`) +
        L("meta", `<span class="role-r">As respondent ${NE(roles.respondent.length)}</span>${roles.respondent.length ? ": " + splitStr(counts((c) => c.site_outcome, roles.respondent), 3) : ""}`) +
        topPrec() + L("hint", "Click: institution page");
    }
    return head;
  }

  function showTip(n) {
    const t = $("tooltip");
    if (!n) { t.style.display = "none"; return; }
    let h = "";
    if (n.kind === "case") {
      const c = n.c, by = (citedBy.get(c.id) || []).length;
      h = `${nn(c.decision_no)} <b>${esc(c.subject)}</b><br><span class="m">${nkpRef(c)}</span><br>${esc(c.short_parties)}<br>` +
          `<span class="m">Decided ${NE(c.decision_date_bs || "?")} · ${esc(benchNe(c))}${c.site_outcome ? " · " + esc(c.site_outcome) : ""}</span>` +
          (n.prec ? `<br>Cited by <b>${n.prec.topic}</b> case(s) in this topic · ${n.prec.all} in all` : by ? `<br>Cited by ${by} downloaded case(s)` : "") +
          (n.role ? `<br>Institution's role here: <b>${n.role}</b>` : "") +
          (isRecent(c) ? `<br><span class="recent">● published in the latest NKP issue(s)</span>` : "") +
          `<br><span class="m">${n.conn || 0} connection(s) in this view${G.picked.size ? ` · group weight ${n.w}` : ""}</span>` + `<br><span class="hintline">Click to read</span>`;
    } else if (n.kind === "ext") {
      h = `${nn(n.ref.decision_no)} <b>Precedent</b><br><span class="m">${nkpRef(null, n.ref)}</span><br>An older judgement cited by ${citeAll.get(n.ref.decision_no) || n.deg} downloaded case(s); not downloaded yet.<br><span class="m">${n.conn || 0} connection(s) in this view</span><br><span class="hintline">Click to see who cites it${EXT.fetchButton ? ", or fetch it" : ""}</span>`;
    } else {
      const st = ENT[n.ent] || ENT.prin;
      h = `<b>${esc(n.label)}</b><br><span class="m">${st.label} · ${st.ne}${n.deg > 1 ? ` · ${n.deg} cases` : ""}</span><br><span class="hintline">${mode === "focus" && focus && focus.type === "case" && (n.ent === "act" || n.ent === "prov") ? "Click to see where and how this case cites it" : "Click to open its page"}</span>`;
    }
    t.innerHTML = h; t.style.display = "block";
  }

  function legendHTML() {
    const sw = (shape, opts = {}) => {
      const col = opts.col || T.ink;
      const s = {
        disc: `<circle cx="9" cy="9" r="${opts.r || 6}" fill="${col}"/>`,
        hollow: `<circle cx="9" cy="9" r="${opts.r || 3.5}" fill="${T.citer}" opacity=".7"/>`,
        dashed: `<circle cx="9" cy="9" r="6" fill="none" stroke="${col}" stroke-width="1.2" stroke-dasharray="2 2"/>`,
        diamond: `<polygon points="9,2 16,9 9,16 2,9" fill="${col}"/>`, square: `<rect x="3" y="3" width="12" height="12" fill="${col}"/>`,
        triangle: `<polygon points="9,2 16,15 2,15" fill="${col}"/>`,
        glow: `<defs><radialGradient id="lg"><stop offset="0" stop-color="${PALETTE[0]}" stop-opacity=".6"/><stop offset="1" stop-color="${PALETTE[0]}" stop-opacity="0"/></radialGradient></defs><circle cx="9" cy="9" r="9" fill="url(#lg)"/><circle cx="9" cy="9" r="4" fill="${PALETTE[0]}"/>`,
        struck: `<circle cx="9" cy="9" r="5" fill="${PALETTE[0]}"/><line x1="3" y1="15" x2="15" y2="3" stroke="${T.paper}" stroke-width="4.4" stroke-linecap="round"/><line x1="3" y1="15" x2="15" y2="3" stroke="${T.red}" stroke-width="2" stroke-linecap="round"/>`,
        ring: `<circle cx="9" cy="9" r="4.5" fill="${PALETTE[0]}"/><circle cx="9" cy="9" r="7.5" fill="none" stroke="${T.gold}" stroke-width="1.5"/>`,
        arrow: `<line x1="1" y1="9" x2="13" y2="9" stroke="${T.red}" stroke-width="1.3"/><polygon points="17,9 12,6 12,12" fill="${T.red}"/>`,
      }[shape];
      return `<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">${s}</svg>`;
    };
    const rows = [];
    if (BUL.on && BUL.on()) rows.push([`<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><rect x="4.5" y="4.5" width="9" height="9" fill="none" stroke="${T.ink2}" stroke-width="1.4"/></svg>`, "Bulletin summary — the court's own short summary, not a full judgement"]);
    if (mode === "top") {
      rows.push([sw("disc", { r: 7, col: PALETTE[0] }), "Key precedent — bigger = more relied on; colour as in the key above"]);
      rows.push([sw("dashed", { col: T.extKey }), "Key precedent not downloaded yet"]);
      rows.push([sw("hollow"), "A case in your topic that cites it"]);
    } else if (mode === "all") {
      rows.push([sw("disc", { col: PALETTE[0] }), G.picked.size ? "Case — size = connections through the Group by factors" : "Case — size = how often it is cited; tone = " + esc($("colorby").selectedOptions[0].text)]);
      rows.push([sw("dashed", { col: T.ext }), "Older precedent cited by these cases"]);
    } else {
      rows.push([sw("disc", { col: PALETTE[0] }), "Case — colour as in the key above (red ring = the one in focus)"]);
      rows.push([sw("dashed", { col: T.ext }), "Cited precedent not downloaded yet"]);
      rows.push([sw("diamond", { col: ENT.judge.color }), "Judge · न्यायाधीश"]);
      rows.push([sw("square", { col: ENT.act.color }), "Act / section · ऐन / दफा"]);
      rows.push([sw("triangle", { col: ENT.inst.color }), "Institution · संस्था"]);
    }
    rows.push([sw("arrow"), "Cites — the arrow points at the cited judgement"]);
    rows.push([sw("glow"), "Glow + bigger = most connected in this view"]);
    rows.push([sw("ring"), "Gold ring — published in the latest NKP issue(s)"]);
    if (window.NK_LATER) rows.push([sw("struck"), "Struck through — overruled by a later full or larger bench (gold: it disagreed)"]);
    return colourKeyHTML(sw) + rows.map(([a, b]) => `${a}<span>${b}</span>`).join("");
  }
  // the colour key: every colour in this view with its number of cases; click a row to highlight those cases
  function colourKeyHTML(sw) {
    let gnodes;
    try { gnodes = Graph.graphData().nodes; } catch (e) { return ""; }   // called before the graph exists
    const by = $("colorby").value, isCat = by === "category";
    const cnt = new Map();
    let unc = 0;
    for (const n of gnodes) if (n.kind === "case" && !n.small && !n.dim) {
      const k = colorKey(n.c); cnt.set(k, (cnt.get(k) || 0) + 1);
      if (isCat && isCatUnc(n.c)) unc++;
    }
    if (!cnt.size) return "";
    if (keyPick != null && !cnt.has(keyPick)) keyPick = null;
    let keys = [...cnt.keys()].sort((a, b) => (a === "(none)") - (b === "(none)") || cnt.get(b) - cnt.get(a));
    if (isCat) keys = [...FAMILIES.map((f) => f.k), "(none)"].filter((k) => cnt.has(k));
    const lab = (k) => k === "(none)" ? (isCat ? "No case type" : "Not recorded")
      : isCat ? `${esc(FAM_LABEL.get(k).en)} <small>${esc(FAM_LABEL.get(k).ne)}</small>` : esc(k);
    const shown = keys.slice(0, 16);
    const rowsH = shown.map((k) => {
      const col = colorMap.get(k) || T.ink3, hollow = isCat && k === "(none)";
      const dot = hollow ? `<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="4.5" fill="none" stroke="${col}" stroke-width="1.6"/></svg>` : sw("disc", { col });
      return `<button type="button" class="ckrow${keyPick === k ? " on" : ""}" data-ck="${esc(k)}" aria-pressed="${keyPick === k}" title="Highlight these cases (click again, or click the background, to clear)">${dot}<span>${lab(k)}</span><b>${NE(cnt.get(k))}</b></button>`;
    }).join("");
    const more = keys.length > shown.length ? `<span class="ckmore">+ ${keys.length - shown.length} more, shown in grey</span>` : "";
    const uncRow = isCat && unc ? `<div class="ckunc"><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="5" fill="none" stroke="${T.ink2}" stroke-width="1.8"/></svg><span>Hollow ring = case type only guessed from the headnotes (${NE(unc)} here) — check it</span></div>` : "";
    return `<div class="ckey"><div class="ckhead">Colour = ${esc($("colorby").selectedOptions[0].text)}</div>${rowsH}${more}${uncRow}</div>`;
  }

  // ------------------------------------------------------------------ refresh
  // the (n) after each filter choice counts the judgements it would show with everything else already applied:
  // the search, the section, the years and the other filters (its own filter is left out, so switching
  // between its choices still shows their sizes). Choices with nothing left are greyed; the picked one never is.
  let countsKey = null, countsSearch = null;
  function updateFilterCounts() {
    const key = Object.values(FILTERS).map((f) => $(f.el).value).concat($("f-prov").value, $("f-from").value, $("f-to").value).join("\u0001");
    if (key === countsKey && searchIds === countsSearch) return;
    countsKey = key; countsSearch = searchIds;
    const picked = Object.entries(FILTERS).map(([k, f]) => [k, f, $(f.el).value]).filter((x) => x[2]);
    const has = (f, c, v) => [].concat(f.get(c) || []).includes(v);
    // the search, section and years first (one pass), then each select leaves out its own value
    const keepFilters = Object.fromEntries(Object.values(FILTERS).map((f) => [f.el, $(f.el).value]));
    for (const f of Object.values(FILTERS)) $(f.el).value = "";
    const base = CASES.filter(matches);
    for (const f of Object.values(FILTERS)) $(f.el).value = keepFilters[f.el];
    for (const [k, f] of Object.entries(FILTERS)) {
      const list = picked.length ? base.filter((c) => picked.every(([k2, f2, v]) => k2 === k || has(f2, c, v))) : base;
      const n = new Map(counts(f.get, list));
      const sel = $(f.el);
      for (const o of sel.options) {
        if (!o.value) continue;
        const m = n.get(o.value) || 0;
        const t = o.textContent.replace(/\s\([\d,]+\)$/, "");
        o.textContent = `${t} (${m})`;
        o.disabled = !m && o.value !== sel.value;
        o._n = m;
      }
      // most matches first; an indented sub-option (↳, under Case type) stays under its parent and is sorted among its siblings
      const groups = [];
      for (const o of [...sel.options]) {
        if (!o.value) continue;
        if (/^\s*↳/.test(o.textContent) && groups.length) groups[groups.length - 1].kids.push(o);
        else groups.push({ o, kids: [] });
      }
      const byN = (a, b) => b._n - a._n;
      groups.sort((a, b) => byN(a.o, b.o));
      for (const g of groups) { sel.appendChild(g.o); for (const k of g.kids.sort(byN)) sel.appendChild(k); }
    }
  }
  // a filter (dropdown, section, years) that would leave 0 judgements is not applied: the last filters that
  // showed something are put back, with a note under the search box
  const FILTER_IDS = () => Object.values(FILTERS).map((f) => f.el).concat("f-prov", "f-from", "f-to");
  let lastGoodFilters = null;
  function guardFilters() {
    const now = Object.fromEntries(FILTER_IDS().map((id) => [id, $(id).value]));
    if (CASES.some(matches)) {
      if (lastGoodFilters && FILTER_IDS().some((id) => now[id] !== lastGoodFilters[id])) $("searchinfo").querySelector(".nores")?.remove();   // an older "not applied" note
      lastGoodFilters = now; return;
    }
    if (!lastGoodFilters || FILTER_IDS().every((id) => now[id] === lastGoodFilters[id])) return;
    for (const id of FILTER_IDS()) $(id).value = lastGoodFilters[id];
    if (!CASES.some(matches)) { for (const id of FILTER_IDS()) $(id).value = now[id]; return; }   // nothing better to go back to
    try { syncYearSlider(); } catch (_) {}
    $("searchinfo").querySelector(".nores")?.remove();
    $("searchinfo").insertAdjacentHTML("beforeend", `<div class="searchtip nores"><b>No judgements match that filter</b> with everything else applied, so it wasn't applied. The map stays as it was.</div>`);
    return true;
  }
  let drawnSearch = "";          // the search the map and the list show, as the address writes it
  function refresh(restore) {
    guardFilters();
    drawnSearch = searchPart(stateHash());
    updateFilterCounts();
    renderTopicChips();
    const vis = CASES.filter(matches);
    // with a filter on (a dropdown, the section or the years), only judgements that match it exactly are drawn:
    // precedents they cite that don't match, and ones not downloaded yet, are left out
    let ranked = rankPrecedents(vis);
    fewHits = !!searchIds && vis.length <= FEW_HITS;
    if (filterActive()) { const vs = new Set(vis.map((c) => c.id)); ranked = ranked.filter((x) => x.c && vs.has(x.c.id)); }
    if (recentOn()) { const vs = new Set(vis.map((c) => c.id)); ranked = ranked.filter((x) => x.c && vs.has(x.c.id)).sort((a, b) => newerFirst(a.c, b.c)); }
    else if (TOOLS.sort) ranked = TOOLS.sort(ranked, vis);
    rankIndex = new Map(ranked.map((x) => [x.key, x]));
    const n = $("topn").value === "all" ? 15 : +$("topn").value;
    renderKeyList(ranked, Math.max(10, Math.min(n, 30)));
    buildColors(vis.length ? vis : CASES);
    let data;
    if (mode === "focus" && focus) data = dataFocus(focus);
    else if (mode === "all") data = dataAll(vis);
    else data = dataTop(vis, ranked, n);
    syncGraphOptions();
    if (BUL.view) {
      const typed = STACK.filter((p) => p.kind === "q" && p.role !== "issue");
      // the judge and the years narrow the summaries too; nothing else in the filters can (they have no acts, outcomes …)
      const by = { judge: $(FILTERS.judge.el).value, from: $("f-from").value.trim(), to: $("f-to").value.trim() };
      const other = Object.entries(FILTERS).some(([k, f]) => k !== "judge" && $(f.el).value) || !!$("f-prov").value.trim() || typed.length < STACK.length;
      BUL.view(typed.map((p) => (p.alts || [p]).map((a) => a.q)), by, other, other || fewHits || STACK.some((p) => p.exact), data, mode);
    }
    trailInto(data);   // a new view keeps the node you came from
    computeGravity(data.nodes);
    focusCases = data.nodes.filter((x) => x.kind === "case").length;
    // nodes that stay keep their place; new ones start near their cluster (or around the focus)
    const old = restore ? restore.pos : new Map(Graph.graphData().nodes.map((x) => [x.id, x]));
    for (const nd of data.nodes) {
      const o = old.get(nd.id);
      nd._from = !restore && o && o.x != null ? { x: o.x, y: o.y } : null;   // where a case that stays slides from
      nd._to = null; nd._born = 0; delete nd.index;
      if (o && (mode !== "focus" || restore)) { nd.x = o.x; nd.y = o.y; nd.vx = 0; nd.vy = 0; }
      else if (nd.centres) {
        nd.x = nd.centres.reduce((s, c) => s + c.ax, 0) / nd.centres.length + (Math.random() - 0.5) * 20;
        nd.y = nd.centres.reduce((s, c) => s + c.ay, 0) / nd.centres.length + (Math.random() - 0.5) * 20;
      } else if (mode === "focus" && nd.wx != null) { nd.x = nd.wx; nd.y = nd.wy; }
      else if (mode === "focus") { const a = Math.random() * 6.283; nd.x = nd.centre ? 0 : 120 * Math.cos(a); nd.y = nd.centre ? 0 : 120 * Math.sin(a); }
    }
    G.calm = restore ? 300 : old.size && mode !== "focus" ? 60 : 0;
    G.ease = 1; G.fadeT = 0;
    // a new view is laid out out of sight first (a time-boxed warm-up), then shown in one move: see stepMorph()
    if (!restore) { MORPH = { pending: true, nodes: data.nodes, ms: 650 }; Object.assign(WARM, { on: true, n: 0 }); Graph.warmupTicks(warmTicks(data.nodes.length)); }
    else { MORPH = null; WARM.on = false; Graph.warmupTicks(0); }
    Graph.graphData(data);
    if (!hoverNode) setHighlight(selNode());
    computeConn();
    applyForces();
    MOTION.settleUntil = Date.now() + (mode === "focus" ? 3500 : 2500);   // hold still while a new view settles
    pendingFit = !restore;
    // one glide to the new layout (stepMorph), then at most one quiet correction when the layout stops moving
    if (!restore && !keepCamOnce) fitSince = Date.now();
    keepCamOnce = false;
    commonSubjects = sameTitles(data.nodes);
    if (restore && restore.center) { camStop(); Graph.zoom(restore.zoom, 0); Graph.centerAt(restore.center.x, restore.center.y, 0); }
    let title;
    if (mode === "focus" && focus.type === "ext") title = `Focus: precedent <b>नि.नं. ${NE(focus.key)}</b> — the cases citing it and the laws they share`;
    else if (mode === "focus") title = focus.type === "case" ? `Focus: <b>${esc(trunc(byId.get(focus.key).subject, 40))}</b> — its judges, laws, institutions and citations`
      : `Focus: <b>${esc(trunc(focus.key, 50))}</b> (${ENT[focus.type].label}) — its cases and related ${focus.type === "act" ? "sections & judges" : "judges & laws"}`;
    else if (mode === "all" && clFocus) title = `Focus: cluster <b>${esc(trunc(clFocus.label, 50))}</b> — its ${NE(vis.length)} cases`;
    else if (mode === "all") title = allCapped ? `Showing the <b>${NE(ALL_CAP)} ${recentOn() ? "most recent" : "most-cited"}</b> of ${NE(allCapped)} ${topicActive() ? "matching " : ""}cases · narrow with search or filters to see the rest`
      : `Showing <b>all ${vis.length}</b> ${topicActive() ? "matching " : ""}cases`;
    else if (fewHits) title = `Showing the <b>${NE(vis.length)} matching case(s)</b> for ${esc(trunc(topicLabel(), 50))}`;
    else if (recentOn()) title = `Showing the <b>${Math.min(n, ranked.length)} most recent judgements</b> ${topicActive() ? `for ${esc(trunc(topicLabel(), 50))} · ${vis.length} case(s) in this topic` : "across all downloaded judgements"}`;
    else title = `Showing the <b>top ${Math.min(n, ranked.length)} precedents</b> ${topicActive() ? `for ${esc(trunc(topicLabel(), 50))}` : "across all downloaded judgements"} · ${vis.length} case(s) in this topic`;
    $("viewtitle").innerHTML = title + (DRILL.length ? ` · <button class="linkbtn crumb" data-up="1" title="Back to the clusters this one came from">↑ up a level</button>` : "");
    $("viewtitle").title = $("viewtitle").textContent;   // the whole title on hover when it is cut to one line
    const up = $("viewtitle").querySelector("[data-up]");
    if (up) up.onclick = () => drillTo(DRILL.length - 1);
    $("back").classList.toggle("hidden", mode !== "focus" && !history.length);
    $("topn").parentElement.classList.toggle("hidden", mode === "focus");
    syncTopn();
    $("gravcount").textContent = G.picked.size ? `· ${G.picked.size}` : "";
    $("legend").innerHTML = legendHTML();
    renderCrumbs();
    saveHash();
    if (fromHome && !hintShown) mapHint();
    else if (topicActive() && mode !== "focus" && !G.picked.size) groupTip();
    // until Group by has been opened once (or its tip waved away), its button wears a quiet accent ring
    $("gravbox").classList.toggle("suggest", !localStorage.getItem("nkp-grouptip") && !G.picked.size && mode !== "focus");
  }

  // keep the slider, its label and the "all cases" box in step with the view (URL, Back, drill-down set it too)
  function syncTopn() {
    const v = $("topn").value, all = v === "all";
    $("topn-all").checked = all;
    if (!all) $("topn-range").value = v;
    $("topn-range").classList.toggle("off", all);
    $("topn-val").textContent = all ? "" : `top ${v}`;
  }
  // how connected each node is in the current view: its visible links (citations in/out, entity ties)
  // plus, when gravity factors are picked, the cases it shares a factor value with
  let badgeOrder = { len: -1 }, connVersion = 0;
  function computeConn() {
    connVersion++;
    cardCache.clear();
    const { nodes, links } = Graph.graphData();
    const deg = new Map();
    for (const l of links) {
      if (l.type && l.type.endsWith("-weak")) continue;
      for (const e of [id(l.source), id(l.target)]) deg.set(e, (deg.get(e) || 0) + 1);
    }
    let max = 1;
    for (const n of nodes) {
      n.conn = (deg.get(n.id) || 0) + (G.picked.size && n.kind === "case" ? n.w || 0 : 0);
      if (!n.centre && n.kind !== "ent" && n.conn > max) max = n.conn;
    }
    // cn: 0..1 (sqrt so hubs stand apart); glow only for roughly the top 5-10 %
    const vals = nodes.filter((n) => n.kind !== "ent" && !n.small).map((n) => n.conn).sort((a, b) => a - b);
    const small = vals.length < 40;
    const cut = vals.length ? vals[Math.floor(vals.length * (small ? 0.7 : 0.93))] : 0;
    for (const n of nodes) {
      n.cn = Math.sqrt(Math.min(1, (n.conn || 0) / max));
      n.glow = n.small || n.kind === "ent" || (small ? n.conn < cut : n.conn <= cut) || n.conn < 2 ? 0 : Math.min(1, (n.conn - cut) / Math.max(1, max - cut) * 0.75 + 0.25);
    }
  }
  // soft coloured bloom, drawn from a cached radial sprite per colour (cheap for ~1000 nodes)
  const glowCache = new Map();
  function glowSprite(col) {
    const key = col + (T.dark ? "d" : "p");
    if (glowCache.has(key)) return glowCache.get(key);
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const g = c.getContext("2d"), grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    if (T.dark) {
      grd.addColorStop(0, rgba(col, 0.85)); grd.addColorStop(0.35, rgba(col, 0.42)); grd.addColorStop(1, rgba(col, 0));
    } else {
      // on paper a plain tint of a muted ink colour reads as a smudge; use a brighter, more saturated version of
      // the colour with a near-white core, so it looks lit from behind rather than stained
      const h = col.replace("#", ""), rgb = [0, 2, 4].map((j) => parseInt(h.slice(j, j + 2), 16));
      const avg = (rgb[0] + rgb[1] + rgb[2]) / 3;
      const vivid = rgb.map((v) => Math.max(0, Math.min(255, Math.round(avg + (v - avg) * 1.45 + 40))));
      const hex = "#" + vivid.map((v) => v.toString(16).padStart(2, "0")).join("");
      const core = "#" + vivid.map((v) => Math.round(v + (255 - v) * 0.6).toString(16).padStart(2, "0")).join("");
      grd.addColorStop(0, rgba(core, 0.9)); grd.addColorStop(0.18, rgba(hex, 0.72)); grd.addColorStop(0.45, rgba(hex, 0.32));
      grd.addColorStop(0.75, rgba(hex, 0.09)); grd.addColorStop(1, rgba(hex, 0));
    }
    g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
    glowCache.set(key, c);
    return c;
  }

  // ---- auto-balance: when Group by factors change, set Weight and Cluster pull so the clusters stay visible.
  // First a starting point from how many factors are picked (more factors = more, smaller clusters, so a
  // stronger pull and lighter weights); then, once the layout settles, measure how many clusters still
  // overlap and tighten a step at a time (at most 3 rounds). Dragging a slider by hand always wins.
  let showSliders = () => {}, balanceRun = 0;
  function overlapShare() {
    if (CL.implicit || CL.list.length < 2) return 0;
    const cs = [];
    for (const cl of CL.list) {
      const ps = cl.members.filter((m) => m.x != null); if (ps.length < 3) continue;
      let x = 0, y = 0; for (const m of ps) { x += m.x; y += m.y; } x /= ps.length; y /= ps.length;
      const ds = ps.map((m) => Math.hypot(m.x - x, m.y - y)).sort((a, b) => a - b);
      cs.push({ x, y, r: ds[ds.length >> 1] });
    }
    let ov = 0, all = 0;
    for (let i = 0; i < cs.length; i++) for (let j = i + 1; j < cs.length; j++) { all++; if (Math.hypot(cs[i].x - cs[j].x, cs[i].y - cs[j].y) < cs[i].r + cs[j].r) ov++; }
    return all ? ov / all : 0;
  }
  function autoBalance(start) {
    const run = ++balanceRun;
    if (start) {
      const k = G.picked.size;
      if (!k) return;
      G.pull = Math.min(3, +(1 + 0.35 * (k - 1)).toFixed(2));
      G.weight = Math.max(0.4, +(1 - 0.15 * (k - 1)).toFixed(2));
      showSliders(); return;
    }
    let round = 0;
    const check = () => {
      if (run !== balanceRun || !G.picked.size || CL.k > 0.5) return;   // a newer change, no grouping, or bubbles
      const share = overlapShare();
      if (share <= 0.03 || round >= 3 || (G.pull >= 3 && G.weight <= 0.3)) return;
      round++;
      G.pull = Math.min(3, +(G.pull + 0.45).toFixed(2)); G.weight = Math.max(0.3, +(G.weight - 0.15).toFixed(2));
      showSliders(); saveGravity();
      G.calm = 0; G.ease = 1; applyForces(); Graph.d3ReheatSimulation();
      setTimeout(check, 2600);
    };
    setTimeout(check, 3000);
    for (const id of ["g-weight", "g-pull"]) $(id).addEventListener("input", () => { balanceRun++; }, { once: true });   // hand-tuning stops it
  }
  window.NKPOverlap = () => +overlapShare().toFixed(3);
  window.NKPBalance = () => ({ pull: G.pull, weight: G.weight });
  // re-arrange for new gravity settings without rebuilding the graph: nodes glide to their new places
  function regravity() {
    const nodes = Graph.graphData().nodes;
    G.fading = G.centres.slice(0, 60); G.fadeT = G.fading.length ? 1 : 0;
    computeGravity(nodes);
    computeConn();
    G.ease = 0; G.calm = 90;
    applyForces();
    Graph.d3ReheatSimulation();
    $("gravcount").textContent = G.picked.size ? `· ${G.picked.size}` : "";
    $("legend").innerHTML = legendHTML();
  }

  // ---- view history: Back button, browser back and Esc all return to exactly the previous view
  function snapshot() {
    const f = {};
    for (const [k, x] of Object.entries(FILTERS)) f[k] = $(x.el).value;
    const ctr = Graph.centerAt();
    return {
      mode, focus, f, prov: $("f-prov").value, from: $("f-from").value, to: $("f-to").value, topn: $("topn").value, recent: recentOn(),
      q: $("q").value, searchIds, searchTerms, searchLabel, info: $("searchinfo").textContent, stack: STACK.slice(), stackIds,
      pos: new Map(Graph.graphData().nodes.map((n) => [n.id, { x: n.x, y: n.y }])),
      zoom: Graph.zoom(), center: ctr ? { x: ctr.x, y: ctr.y } : null, clFocusPrev: clFocus,
      // the Group by factors and sliders as they were, so Back returns to exactly this view
      grav: { picked: [...G.picked], weight: G.weight, pull: G.pull },
    };
  }
  function enterFocus(type, key, withPage) {   // withPage: its page opens in the panel too, and one Back undoes both
    flushHash();
    history.push(snapshot());
    if (restoring) {   // from an address: its browser step is there already, unless the link leads straight to this view (then the view under it gets one)
      if (!navKinds.some((k) => k[0] === "g")) { window.history.replaceState(navState(), "", hashUrl(stateHash())); navPush("g"); }
    } else if (!landing) { navPush(withPage ? "gp" : "g"); if (withPage) covered = selSeq + 1; }
    mode = "focus"; focus = { type, key }; WOPEN.clear();
    refresh();
  }
  function goBack() {
    const h = history.pop();
    if (!h) { if (mode === "focus") { mode = $("topn").value === "all" ? "all" : "top"; focus = null; refresh(); } return; }
    mode = h.mode; focus = h.focus; WOPEN.clear();
    for (const [k, x] of Object.entries(FILTERS)) $(x.el).value = h.f[k];
    $("f-prov").value = h.prov; $("f-from").value = h.from; $("f-to").value = h.to; $("topn").value = h.topn; $("byrecent").checked = !!h.recent;
    $("q").value = h.q; searchIds = h.searchIds; searchTerms = h.searchTerms; searchLabel = h.searchLabel; $("searchinfo").textContent = h.info;
    if (h.stack) { STACK = h.stack.slice(); stackIds = h.stackIds; }
    // the Group by factors and sliders that view had (older snapshots: the factors from before a cluster)
    if (h.grav) { G.picked = new Set(h.grav.picked); G.weight = h.grav.weight; G.pull = h.grav.pull; syncFactorBoxes(); if (showSliders) showSliders(); saveGravity(); }
    else if (clFocus && clFocus.prevPicked) { G.picked = new Set(clFocus.prevPicked); syncFactorBoxes(); saveGravity(); }
    clFocus = h.clFocusPrev || null;
    refresh(h);
  }
  // ---- focus on one cluster: the graph shows only its cases (same gravity factors, so its sub-groups show),
  // with Back / Esc / browser back returning to exactly the view it came from
  let clFocus = null;
  function focusCluster(cl) {
    const ids = cl.members.map((m) => m.c.id);
    flushHash();
    history.push(snapshot()); navPush("g");
    // a focused cluster starts ungrouped, its cases spread out; Group by then takes one factor at a time.
    // Back (prevPicked) and Start over (rootPicked) bring back the factors picked before
    const prevPicked = [...G.picked], rootPicked = clFocus ? clFocus.rootPicked : prevPicked;
    G.picked = new Set(); syncFactorBoxes();
    clFocus = { label: cl.label, n: ids.length, prevPicked, rootPicked };
    searchIds = new Set(ids); searchTerms = []; searchLabel = "cluster: " + cl.label;
    $("searchinfo").textContent = `${ids.length} judgement(s) in the cluster “${cl.label}”`;
    mode = "all"; focus = null; $("topn").value = "all";
    const explorerOpen = !$("panel").classList.contains("hidden") && $("detail").querySelector(".cltable");
    refresh();
    if (explorerOpen) setTimeout(() => openExplorer(true), 400);   // the table now lists the sub-groups inside this cluster
  }
  // ---- the browser's Back. Within one search, every page opened in the panel (a case, a judge, a section …) and every
  // view of the map is a step of its own. navKinds lists the steps up to here, oldest first: "p" = a page, "g" = a view
  // (focus, a cluster), "gp" = both at once (a case that wasn't on the map), "s" = a step whose page is closed already.
  // Each browser entry keeps its own list, so the app knows what a Back undoes, also after a refresh or a Forward;
  // whatever can't be undone from memory is opened from the entry's address (the hashchange handler).
  const navOf = (st) => ((st || {}).nav || "").split(",").filter(Boolean);
  const navKinds = navOf(window.history.state), navState = () => ({ nav: navKinds.join(",") });
  window.history.replaceState(navState(), "");
  function navPush(kind) { navKinds.push(kind); window.history.pushState(navState(), ""); }
  let rewinding = false;     // × closed the pages; the browser is on its way back over their steps
  let pageOnWay = null;      // a page being loaded again after a Back
  window.addEventListener("popstate", (e) => {
    const had = navKinds.splice(0), known = !!e.state && e.state.nav != null;
    navKinds.push(...navOf(e.state));
    if (rewinding) { rewinding = false; pagesClosed(); saveNow(); return; }
    if (restoring) { restoreAgain = restoreOn; return; }      // still opening the entry just left: this one's address instead
    // Back to an earlier search (or Undo): put that search back
    if (fullReady && searchPart(location.hash.slice(1)) !== searchPart(stateHash())) { restoreHash(); return; }
    if (!known || navKinds.length >= had.length) return;      // Forward, or an address typed in
    const undo = had.slice(navKinds.length), pages = undo.filter((k) => k.endsWith("p")).length, views = undo.filter((k) => k[0] === "g").length;
    if (undo.includes("z")) endNothing(true);
    if (pages) pagesBack(pages);
    if (views && (history.length || mode === "focus")) { history.length = Math.min(history.length, Math.max(1, history.length - views + 1)); goBack(); }
    if (fullReady && location.hash.length <= 1 && stateHash()) restoreHash();
  });
  // the graph's ← Back: the view before this one, with the pages opened since undone too
  const requestBack = () => { if (history.length) crumbBack(history.length - 1); else goBack(); };
  // ---- the trail above the graph: ⌖ (start over) › your search › each view you opened › the case you are reading.
  // Every earlier step is a link back to exactly that view (and the browser's Back goes the same way, one step at a time).
  function viewLabel(v) {
    if (v.mode === "focus" && v.focus) {
      const f = v.focus;
      if (f.type === "case") { const c = byId.get(f.key); return "Focus: " + (c ? (c.decision_no ? "नि.नं. " + NE(c.decision_no) : trunc(c.subject, 24)) : "case"); }
      if (f.type === "ext") return "Focus: नि.नं. " + NE(f.key);
      return "Focus: " + trunc(f.key.split(" / ")[0], 28);
    }
    if (v.cl) return "Cluster: " + trunc(v.cl.label, 26);
    const parts = (v.stack || []).map((p) => (p.kind === "q" ? `“${trunc(p.label, 28)}”` : trunc(p.label, 28)));
    for (const [k, x] of Object.entries(v.f || {})) if (x && FILTERS[k]) parts.push(FILTERS[k].label + ": " + trunc(x.split(" / ")[0], 18));
    if (v.prov) parts.push(trunc(v.prov, 24));
    return parts.length ? parts.join(" + ") : "All judgements";
  }
  function renderCrumbs() {
    const box = $("crumbs");
    if (!box) return;
    syncStack();
    const f = {};
    for (const [k, x] of Object.entries(FILTERS)) f[k] = $(x.el).value;
    const views = history.map((h) => ({ mode: h.mode, focus: h.focus, stack: h.stack || [], cl: h.clFocusPrev, f: h.f, prov: h.prov }))
      .concat([{ mode, focus, stack: STACK, cl: clFocus, f, prov: $("f-prov").value }]);
    const sep = `<span class="csep" aria-hidden="true">›</span>`;
    let html = `<button class="crumb home" data-start="1" title="Start over: the default map of the top precedents across all judgements (no search, filters or focus)" aria-label="Start over: the default map"><svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><circle cx="8" cy="8" r="5" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="8" cy="8" r="1.6" fill="currentColor"/><path d="M8 0.5v3M8 12.5v3M0.5 8h3M12.5 8h3" stroke="currentColor" stroke-width="1.5"/></svg></button>`;
    views.forEach((v, i) => {
      const lab = esc(NE(viewLabel(v)));
      html += sep + (i < views.length - 1 ? `<button class="crumb" data-depth="${i}" title="Back to this view">${lab}</button>`
        : `<span class="crumb cur" aria-current="step">${lab}</span>`);
    });
    const c = typeof selected === "number" ? byId.get(selected) : null;
    if (c && !$("panel").classList.contains("hidden")) html += sep + `<span class="crumb case" title="${esc(c.subject)}">${c.decision_no ? "नि.नं. " + NE(c.decision_no) + " · " : ""}${esc(trunc(c.subject, 26))}</span>`;
    box.innerHTML = html;
    for (const b of box.querySelectorAll("[data-depth]")) b.onclick = () => crumbBack(+b.dataset.depth);
    box.querySelector("[data-start]").onclick = startOver;
  }
  function crumbBack(depth) {
    if (depth >= history.length) return;
    let g = history.length - depth, steps = 0;
    // the browser steps to undo: each graph view down to `depth`, and the panel pages opened in between
    while (g > 0 && steps < navKinds.length) { steps++; if (navKinds[navKinds.length - steps][0] === "g") g--; }
    if (g > 0) { history.length = depth + 1; goBack(); return; }     // a view with no step of its own (the page arrived at it)
    window.history.go(-steps);
  }
  // ---- the first visit from the welcome page: one small card on reading the map (instead of the full tour)
  let hintShown = false, tipThisVisit = false;
  function mapHint() {
    hintShown = true;
    if (localStorage.getItem("nkp-maphint")) return;
    setTimeout(() => {
      if ($("maphint")) return;
      $("graphwrap").insertAdjacentHTML("beforeend", `<div id="maphint" class="maphint" role="dialog" aria-labelledby="maphint-t">
        <div class="mh-t" id="maphint-t">Reading the map</div>
        <ul><li><b>Each dot is a judgement.</b> Bigger dots are cited more; red lines are citations.</li>
        <li><b>Click</b> a dot to read it. <b>Double-click</b> to see everything around it.</li>
        <li><b>← Back</b> (or Esc) steps back. The trail above always shows where you are; click any step to return.</li></ul>
        <div class="mh-f"><button class="btn small primary" id="maphint-ok">Got it</button><span class="hint">The ⋯ menu has a full guided tour.</span></div></div>`);
      // one tip per visit: the Group by tip waits for the next visit
      tipThisVisit = true;
      const close = () => { localStorage.setItem("nkp-maphint", "1"); localStorage.setItem(TOUR_KEY, "done"); const h = $("maphint"); if (h) h.remove(); };
      $("maphint-ok").onclick = close;
      $("maphint").addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
    }, 1400);
  }
  // once, after a search has results on the map (and the "Reading the map" card is closed): a small note under
  // Group by saying what it does. Closing it, or opening Group by, means it never shows again.
  function groupSeen() {
    localStorage.setItem("nkp-grouptip", "1");
    $("gravbox").classList.remove("suggest");
    const t = $("grouptip"); if (t) t.remove();
  }
  function groupTip() {
    if (tipThisVisit || localStorage.getItem("nkp-grouptip") || $("grouptip") || $("maphint") || $("tour")) return;
    clearTimeout(groupTip.t);
    groupTip.t = setTimeout(() => {
      if (tipThisVisit || localStorage.getItem("nkp-grouptip") || $("grouptip") || $("maphint") || G.picked.size || mode === "focus") return;
      tipThisVisit = true;
      $("gravbox").insertAdjacentHTML("beforeend", `<div id="grouptip" class="grouptip" role="note">
        <b>Tip · सुझाव</b> <span><b>Group by</b> gathers these cases by judge, act, year and more, so patterns stand out.</span>
        <div class="gt-f"><button class="btn small primary" id="grouptip-try">Show me</button><button class="linkbtn" id="grouptip-no">No thanks</button></div></div>`);
      const done = groupSeen;
      $("grouptip-no").onclick = (e) => { e.stopPropagation(); done(); };
      $("grouptip-try").onclick = (e) => { e.stopPropagation(); done(); if ($("gravbody").classList.contains("hidden")) $("gravtoggle").click(); };
    }, 2200);
  }
  // ---- graph-focused fullscreen (button ⛶, key F, Esc to leave)
  // a new size refits the view only if the reader hasn't panned or zoomed it (e.g. coming back to the Map on a phone)
  const resizeGraph = () => setTimeout(() => { Graph.width(el.clientWidth).height(el.clientHeight); if (userPannedAt <= fitSince) { fitSince = Date.now(); autoFit(); } }, 60);
  let split = Math.min(0.75, Math.max(0.25, +localStorage.getItem("nkp-split") || 0.5));
  function applySplit() {
    const on = document.body.classList.contains("fs");
    // graph and details share whatever the sidebar (if open) leaves, in the dragged ratio
    $("graphwrap").style.flex = on ? `${split.toFixed(3)} 1 0px` : "";
    $("panel").style.width = on ? "auto" : ""; $("panel").style.minWidth = on ? "320px" : ""; $("panel").style.flex = on ? `${(1 - split).toFixed(3)} 1 0px` : "";
    resizeGraph();
  }
  // ---- collapsible search sidebar: remembered in the normal view; closed by default in fullscreen, open on demand
  let sbOff = localStorage.getItem("nkp-sidebar") === "off", sbInFs = false;
  const sidebarShown = () => (document.body.classList.contains("fs") ? sbInFs : !sbOff);
  function applySidebar() {
    const fs = document.body.classList.contains("fs");
    document.body.classList.toggle("sb-off", !fs && sbOff);
    document.body.classList.toggle("sb-on", fs && sbInFs);
    const shown = sidebarShown(), b = $("sbtoggle");
    b.textContent = shown ? "⟨" : "☰"; b.setAttribute("aria-expanded", shown);
    b.title = shown ? "Hide the search sidebar (S)" : "Show the search sidebar (S)";
    resizeGraph();
  }
  function toggleSidebar() {
    if (document.body.classList.contains("fs")) sbInFs = !sbInFs;
    else { sbOff = !sbOff; localStorage.setItem("nkp-sidebar", sbOff ? "off" : "on"); }
    applySidebar();
    if (sidebarShown()) setTimeout(() => $("q").focus({ preventScroll: true }), 80);
  }
  $("sbtoggle").onclick = toggleSidebar;
  applySidebar();
  // ---- phones (and short landscape screens): one view at a time, List or Map, switched from a bar at the bottom;
  // an opened case covers the screen and × goes back to the view underneath. Desktop never gets body.phone.
  const phoneMQ = matchMedia("(max-width: 760px), (max-height: 500px) and (max-width: 1000px)");
  const isPhone = () => document.body.classList.contains("phone");
  function setMView(v) {
    document.body.dataset.mview = v;
    for (const b of document.querySelectorAll("#mtabs [data-v]")) b.setAttribute("aria-pressed", b.dataset.v === v);
    if (v !== "map") setMOpts(false);
    if (v === "map") resizeGraph();
  }
  function setMOpts(on) {
    document.body.classList.toggle("mopts", on);
    $("moptsbtn").setAttribute("aria-expanded", on);
    $("moptsbtn").textContent = on ? "Done" : "Options";
  }
  function applyPhone() {
    document.body.classList.toggle("phone", phoneMQ.matches);
    if (!document.body.dataset.mview) setMView("list");
    resizeGraph();
  }
  for (const b of document.querySelectorAll("#mtabs [data-v]")) b.onclick = () => { if (!$("panel").classList.contains("hidden")) $("close").click(); setMView(b.dataset.v); };
  $("moptsbtn").onclick = () => setMOpts(!document.body.classList.contains("mopts"));
  phoneMQ.addEventListener ? phoneMQ.addEventListener("change", applyPhone) : phoneMQ.addListener(applyPhone);
  applyPhone();
  // a phone sent here for the map (the judgement page's "Open in the map": #focus=case:N&mview=map) starts on it
  if (isPhone() && new URLSearchParams(location.hash.slice(1)).get("mview") === "map") setMView("map");
  // phones, Map view: a case opened from the map splits the screen, the map above and the case below (side by side
  // on a phone held sideways), so the reader keeps their place on the map. Opened from the List it still covers the
  // screen. ⤢ gives the case the whole screen, ⤡ splits again.
  function syncMSplit() {
    const open = !$("panel").classList.contains("hidden");
    if (!open && document.body.classList.contains("mfull")) document.body.classList.remove("mfull");
    const on = isPhone() && document.body.dataset.mview === "map" && open && !document.body.classList.contains("mfull");
    $("mexpand").textContent = document.body.classList.contains("mfull") ? "⤡" : "⤢";
    $("mexpand").title = document.body.classList.contains("mfull") ? "Show the map again, above the case" : "Show the case on the whole screen";
    if (on === document.body.classList.contains("msplit")) return;
    document.body.classList.toggle("msplit", on);
    if (on) setMOpts(false);
    setTimeout(() => {   // the map's area changed: fit it, and keep the opened node in the middle of what's left
      Graph.width(el.clientWidth).height(el.clientHeight);
      if (!on) return;
      const t0 = Date.now();
      splitCentre(450);
      setTimeout(() => { if (userPannedAt < t0 && document.body.classList.contains("msplit")) splitCentre(300); }, 800);   // once the map has settled
    }, 60);
  }
  // the opened node in the middle of the map's open part: below the bar of crumbs at its top
  function splitCentre(ms) {
    const n = selNode(); if (!n || n.x == null) return;
    const k = Math.max(Graph.zoom(), 1.4), vb = $("viewbar"), H = el.clientHeight;
    const top = vb && vb.offsetParent ? vb.getBoundingClientRect().bottom - el.getBoundingClientRect().top : 0;
    const want = Math.min(H - 30, (Math.max(0, top) + H) / 2);
    camTo(n.x, n.y + (H / 2 - want) / k, k, ms);
  }
  $("mexpand").onclick = () => { document.body.classList.toggle("mfull"); syncMSplit(); };
  new MutationObserver(syncMSplit).observe($("panel"), { attributes: true, attributeFilter: ["class"] });
  new MutationObserver(syncMSplit).observe(document.body, { attributes: true, attributeFilter: ["data-mview", "class"] });
  // the guided tour on a phone: show the view that holds the step's element first
  function phoneTourView(s) {
    if (!isPhone()) return;
    const t = (s.spot && document.querySelector(s.spot)) || document.querySelector(s.el);
    if (!t || s.tab || t.closest("#panel")) return;
    if (!$("panel").classList.contains("hidden")) $("close").click();
    if (t.closest("#graphwrap")) { setMView("map"); setMOpts(!!t.closest("#gravbox, #btools, .topnwrap")); }
    else setMView("list");
  }
  // in fullscreen with nothing selected, the right half shows the topic's key precedents
  function showKeyInPanel() {
    restoreKeybox();
    $("detail").innerHTML = "";
    $("detail").appendChild($("keybox"));
    drawerEnd();
    $("panel").classList.remove("hidden");
    panelStack.length = 0; select(null);
  }
  function restoreKeybox() {
    if ($("detail").contains($("keybox"))) $("sidebar").insertBefore($("keybox"), $("sidebar").querySelector("footer"));
  }
  // fullscreen is the main page, just filling the whole screen: same sidebar, panel and layout behaviour.
  // (The old split-view layout keyed on body.fs is no longer switched on, so those code paths stay idle.)
  function setFull(on) {
    document.body.classList.toggle("fs-on", on);
    $("fullbtn").setAttribute("aria-pressed", on); $("fullbtn").title = on ? "Exit fullscreen (Esc / F)" : "Fullscreen graph (F)";
    resizeGraph();
  }
  function toggleFull() {
    const on = !document.body.classList.contains("fs-on");
    if (on && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => {});
    if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => {});
    setFull(on);
  }
  // draggable divider between graph and details
  $("splitter").addEventListener("mousedown", (e) => {
    e.preventDefault();
    const move = (ev) => {
      const x0 = $("graphwrap").getBoundingClientRect().left, w = window.innerWidth - x0 - $("splitter").offsetWidth;
      split = Math.min(0.75, Math.max(0.25, (ev.clientX - x0) / Math.max(1, w)));
      $("graphwrap").style.flex = `${split.toFixed(3)} 1 0px`; $("panel").style.flex = `${(1 - split).toFixed(3)} 1 0px`;
      Graph.width(el.clientWidth).height(el.clientHeight);
    };
    const up = () => { document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up); localStorage.setItem("nkp-split", split.toFixed(3)); resizeGraph(); };
    document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
  });
  document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement && document.body.classList.contains("fs-on")) setFull(false); });
  document.addEventListener("keydown", (e) => {
    if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
    if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); toggleFull(); return; }
    if ((e.key === "s" || e.key === "S") && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); toggleSidebar(); return; }
    if ((e.key === "c" || e.key === "C") && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); recentre(true); return; }
    const extKey = EXT.keys && EXT.keys[e.key.toLowerCase()];
    if (extKey && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); extKey(); return; }
    if (e.key === "Escape" && document.body.classList.contains("fs") && !document.fullscreenElement && mode !== "focus" && $("panel").classList.contains("hidden")) { setFull(false); return; }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
    if (mode === "focus") requestBack();
    else if (panelStack.length > 1) panelBack();
    else if (clFocus && $("panel").classList.contains("hidden")) requestBack();
    else $("close").click();
  });
  // search results, key-list items and case links all land here: the case's node ends up on the graph, ringed,
  // centred, with its page in the panel. A case that isn't in the current view opens in Focus view (Back returns).
  function focusCase(cid) {
    const n = Graph.graphData().nodes.find((x) => x.id === cid);
    if (!n) { enterFocus("case", cid, !pageOpen(cid)); openCase(cid); return; }
    if (isCollapsed(n)) { CL.state = "off"; updateCollapseBtn(); setTimeout(() => { if (CL.state === "off") CL.state = "auto"; updateCollapseBtn(); }, 1500); }
    if (n.x != null) camTo(n.x, n.y, Math.max(Graph.zoom(), 1.6), 600);
    openCase(cid);
  }

  // ------------------------------------------------------------------ detail panel
  const badge = (v, cls = "") => (v ? `<span class="badge ${cls}">${esc(v)}</span>` : "");
  // ---- "what is this case about" tags (built on the server, nkp/tags.py): area of law, 2-3 issues,
  // the main law, procedure + outcome, and signals (bench, landmark, departs from precedent, recent)
  let catIdx = null;
  function catColour(v) {
    if (T.fam) { const f = famOf(v); return f === "(none)" ? T.ink3 : T.fam[f]; }
    if (!catIdx) catIdx = new Map(counts((c) => c.categories[0] || null, CASES).map(([k], i) => [k, i]));
    const i = catIdx.get(v);
    return i != null && i < PALETTE.length ? PALETTE[i] : T.ink3;
  }
  function aboutTags(c) {
    const out = (c.about || []).slice();
    if (c.pub_order && isRecent(c)) out.push({ t: "signal", l: "हालै प्रकाशित", en: "Published in the latest NKP issue(s)", s: "recent" });
    return out;
  }
  function aboutChip(t, live = true) {
    const col = t.t === "area" && t.v ? catColour(t.v) : t.t === "law" ? ENT[t.f === "prov" ? "prov" : "act"].color : "";
    const act = !live ? "" : t.f ? ` data-af="${t.f}" data-av="${esc(t.v)}"${t.f2 ? ` data-af2="${t.f2}" data-av2="${esc(t.v2)}"` : ""}`
      : t.q ? ` data-aq="${esc(t.q)}"` : t.s === "landmark" ? ` data-as="landmark"` : "";
    const tip = (t.en || "") + (live && (t.f || t.q) ? " · click to use it as the topic" : live && t.s === "landmark" ? " · click to see the cases citing it" : "");
    return `<span class="atag ${t.t}${t.s ? " " + t.s : ""}${t.u ? " unc" : ""}${col ? " col" : ""}${act ? " clickable" : ""}"${col ? ` style="--tc:${col}"` : ""}${act} title="${esc(tip)}">${esc(NE(t.l))}</span>`;
  }
  function topAbout(c, k = 3) {
    const a = aboutTags(c);
    return a.filter((t) => t.t === "area").concat(a.filter((t) => t.t === "issue" || t.t === "phrase"), a.filter((t) => t.t === "law")).slice(0, k);
  }
  const aboutLine = (c, k = 3) => { const t = topAbout(c, k); return t.length ? `<span class="rtags">${t.map((x) => aboutChip(x, false)).join("")}</span>` : ""; };
  function useAbout(ds) {
    if (ds.as === "landmark") { const t = $("detail").querySelector('.tab[data-tab="prec"]'); if (t) { t.click(); t.scrollIntoView({ block: "nearest", behavior: "smooth" }); } return; }
    if (ds.aq) { $("q").value = ds.aq; doSearch(); return; }
    if (ds.af2 && FILTERS[ds.af2]) $(FILTERS[ds.af2].el).value = ds.av2;
    setFilter(ds.af, ds.av);
  }
  const caseRow = (c, extra = "") => `<li>${nn(c.decision_no)}<span class="clickable" data-case="${c.id}">${esc(trunc(c.subject, 60))}${aboutLine(c)}${c.party_line ? `<span class="rparty">${esc(c.party_line)}</span>` : ""}${c.key_principle ? `<span class="rratio">${esc(c.key_principle)}</span>` : ""}<span class="sub">${NE(c.decision_date_bs || "")} · ${esc(benchNe(c))}${c.site_outcome ? " · " + esc(c.site_outcome) : ""}</span></span>${extra}</li>`;
  const entLink = (type, v, n) => `<li><span class="clickable" data-ent="${type}" data-v="${esc(v)}">${esc(v)}</span>${n != null ? `<span class="n">${n} case${n === 1 ? "" : "s"}</span>` : ""}</li>`;
  const precRow = (x) => x.c
    ? `<li>${nn(x.dn)}<span class="clickable" data-case="${x.c.id}">${esc(trunc(x.c.subject, 60))}${aboutLine(x.c)}<span class="sub">${nkpRef(x.c)} · ${esc(trunc(firstPrinciple(x.c), 90))}</span></span><span class="n">cited ${x.topic}×</span></li>`
    : `<li>${nn(x.dn)}<span class="clickable" data-ext="${x.dn}">${nkpRef(null, x.ref)}<span class="sub">not downloaded yet</span></span><span class="n">cited ${x.topic}×</span></li>`;

  // ---- "where I came from": leaving a node's page for another case, judge, law or topic keeps that node on the
  // graph, marked, with a dashed line from it to what you're reading now. Clicking it goes back to it.
  let TRAIL = null;
  function nodeSpec(sid) {
    if (sid == null) return null;
    if (typeof sid === "number") { const c = byId.get(sid); return c ? { id: sid, kind: "case", c } : null; }
    if (sid.startsWith("x:")) { const dn = +sid.slice(2); return { id: sid, kind: "ext", ref: extRef.get(dn) || { decision_no: dn }, deg: 1 }; }
    const m = /^e:([a-z]+):(.*)$/.exec(sid);
    return m ? { id: sid, kind: "ent", ent: m[1], label: m[2], deg: 1 } : null;
  }
  function leaveTrail() {
    const from = !$("panel").classList.contains("hidden") && nodeSpec(selected);
    if (from) { TRAIL = from; ensureTrailNode(); }
  }
  function clearTrail() { TRAIL = null; }
  // the original node isn't part of the view: add it, with its citation links into the view
  function trailInto(data) {
    if (!TRAIL || data.nodes.some((n) => n.id === TRAIL.id)) return null;
    const node = { ...TRAIL, trail: true }, have = new Set(data.nodes.map((n) => n.id));
    if (node.kind === "case") {
      for (const k of node.c.cited) { const t = byDec.get(k.decision_no), tid = t ? t.id : "x:" + k.decision_no; if (have.has(tid)) data.links.push({ source: node.id, target: tid, type: "cite" }); }
      for (const x of citedBy.get(node.id) || []) if (have.has(x)) data.links.push({ source: x, target: node.id, type: "cite" });
    }
    data.nodes.push(node);
    return node;
  }
  function ensureTrailNode() {   // same view: put it in without rebuilding the graph
    const g = Graph.graphData();
    if (!TRAIL || !g.nodes.length || g.nodes.some((n) => n.id === TRAIL.id)) return;
    const data = { nodes: g.nodes.slice(), links: g.links.slice() }, node = trailInto(data), c = Graph.centerAt();
    node.x = c.x + 60; node.y = c.y + 60;
    Graph.graphData(data); applyForces();
  }
  // leaving through anything on a node's page that leads somewhere else
  let pageLink = false;      // the topic now being set comes from a link on the open page
  $("detail").addEventListener("click", (e) => {
    if (e.target.closest(".pback, #keybox, .focusbtn")) return;
    pageLink = !!e.target.closest("[data-filter], [data-aq], [data-af]");
    if (e.target.closest("[data-case], [data-ext], [data-ent], [data-mention], [data-filter], [data-aq], [data-af], .ft-cite, .ft-law")) leaveTrail();
  }, true);
  const trailName = (n) => (n.kind === "case" ? "नि.नं. " + NE(n.c.decision_no || "?") : n.kind === "ext" ? "नि.नं. " + NE(n.ref.decision_no) : trunc(n.label, 28));
  function drawTrail(ctx, scale) {
    if (!TRAIL) return;
    const from = Graph.graphData().nodes.find((n) => n.id === TRAIL.id);
    if (!from || from.x == null || isCollapsed(from)) return;
    const to = selNode(), r = (from._r || radius(from)) + 5 / scale;
    ctx.save();
    ctx.globalAlpha = 1;
    ctx.strokeStyle = T.red; ctx.lineWidth = 1.8 / scale; ctx.setLineDash([7 / scale, 5 / scale]);
    if (to && to.x != null && !isCollapsed(to)) {
      const dx = to.x - from.x, dy = to.y - from.y, d = Math.hypot(dx, dy) || 1, r2 = (to._r || radius(to)) + 5 / scale;
      if (d > r + r2) { ctx.beginPath(); ctx.moveTo(from.x + dx / d * r, from.y + dy / d * r); ctx.lineTo(to.x - dx / d * r2, to.y - dy / d * r2); ctx.stroke(); }
    }
    ctx.beginPath(); ctx.arc(from.x, from.y, r, 0, 2 * Math.PI); ctx.stroke();
    ctx.setLineDash([]);
    const fs = LZ * 11 / scale, txt = "\u2190 came from " + trailName(from);
    ctx.font = `700 ${fs}px ${DISPLAY}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    const w = ctx.measureText(txt).width + 10 / scale, h = fs + 7 / scale, y = from.y + r + h / 2 + 3 / scale;
    ctx.fillStyle = T.paper; ctx.fillRect(from.x - w / 2, y - h / 2, w, h);
    ctx.lineWidth = 1 / scale; ctx.strokeRect(from.x - w / 2, y - h / 2, w, h);
    ctx.fillStyle = T.red; ctx.fillText(txt, from.x, y + 0.5 / scale);
    ctx.restore();
  }
  window.NKPTrail = () => (TRAIL ? TRAIL.id : null);

  const panelStack = [];
  // ---- one selection drives both the red ring on the graph and the details panel. `selected` is the node id
  // of what the panel shows (case id, "x:<dn>" for a precedent, "e:<type>:<value>" for a judge/law/institution),
  // or null for pages about no single node (clusters, the key list). Every panel page records its selection so
  // panel Back restores both together; `selSeq` drops a slow case fetch once something else has been picked.
  let selSeq = 0, mentionsSel = null;   // mentionsSel: the "how this case cites it" page showing, if any
  // which selection's page has its Back step already (or needs none), and which one the panel shows
  let covered = -1, shownSeq = -1;
  function select(id) {
    flushHash();             // the place being left keeps its own address
    selected = id == null ? null : id;
    if (mentionsSel && mentionsSel.id !== selected) mentionsSel = null;
    selSeq++;
    if (restoring || landing) covered = selSeq;
    if (!hoverNode) setHighlight(selNode());
    markKeyList();
    renderCrumbs();
    saveHash();
    return selSeq;
  }
  // the key-precedents list marks the same item (and any an add-on marks)
  function markKeyList() {
    const k = selected == null ? null : String(selected);
    for (const li of $("keylist").children) {
      li.classList.toggle("sel", k != null && li.dataset.key === k);
      const dk = li.dataset.key;
      li.classList.toggle("saved", !!dk && !!EXT.isMarked && EXT.isMarked(dk.startsWith("x:") ? dk : "c:" + dk));
    }
  }
  function selNode() { return selected == null ? null : Graph.graphData().nodes.find((x) => x.id === selected) || null; }
  function selCase() { return typeof selected === "number" ? selected : null; }
  window.NKPSel = () => ({ selected, panel: panelStack.length ? panelStack[panelStack.length - 1].sel : null, depth: panelStack.length });
  // where the reader was on the page now showing: scroll, open tab, opened sections and the full text's own scroll
  function panelPlace() {
    const d = $("detail"), t = d.querySelector(".tab.on"), ft = d.querySelector(".fulltext");
    return { scroll: $("panel").scrollTop, tab: t ? t.dataset.tab : null, open: [...d.querySelectorAll("details")].map((x) => x.open), ftScroll: ft ? ft.scrollTop : 0 };
  }
  function restorePlace(pl) {
    if (!pl) return;
    const d = $("detail");
    if (pl.tab) { const t = d.querySelector(`.tab[data-tab="${pl.tab}"]`); if (t) t.click(); }
    d.querySelectorAll("details").forEach((x, i) => { if (i < pl.open.length) x.open = pl.open[i]; });
    const ft = d.querySelector(".fulltext"); if (ft) ft.scrollTop = pl.ftScroll;
    $("panel").scrollTop = pl.scroll;
    requestAnimationFrame(() => { $("panel").scrollTop = pl.scroll; if (ft) ft.scrollTop = pl.ftScroll; });   // after layout settles
  }
  function showPanel(html, again, page, kind) {
    restoreKeybox();
    const top = panelStack[panelStack.length - 1];
    if (!again && top && !$("panel").classList.contains("hidden")) top.place = panelPlace();
    const wasPage = panelPage;
    panelPage = again ? wasPage : page || null;
    const same = !again && !!top && (top.page || null) === (page || null) && (top.kind || null) === (kind || null) &&
      (top.sel != null ? top.sel === selected : !!page && !$("panel").classList.contains("hidden") && pagePart(stateHash()) === pagePart(location.hash.slice(1)));   // (a page drawn again after a change on it)
    if (!again && !same) {   // a new page is a step of the browser's Back
      if (page && page === pageOnWay) pageOnWay = null;
      else if (covered !== selSeq) navPush("p");
      covered = -1;
    }
    shownSeq = selSeq;
    if (same) panelStack[panelStack.length - 1] = { html, sel: selected, page: page || null, kind: kind || null, keys: keyCluster, nav: true };   // the same page again (a double-click): no duplicate Back step
    else if (!again) { panelStack.push({ html, sel: selected, page: page || null, kind: kind || null, keys: keyCluster, nav: true }); if (panelStack.length > 30) panelStack.shift(); }
    panelPage = again ? (panelStack[panelStack.length - 1] || {}).page || null : page || null;
    const back = panelStack.length > 1 ? `<button class="btn small pback" title="Back to the previous page (Esc)">← Back</button>` : "";
    const c0 = camState(), sn = recentClicked() || selNode();
    $("detail").innerHTML = back + html;
    if ($("panel").classList.contains("hidden")) panelOpenedAt = Date.now();
    drawerEnd();   // reopened while the last one was still sliding away
    $("panel").classList.remove("hidden");
    renderCrumbs();
    $("panel").scrollTop = 0;
    Graph.width(el.clientWidth);
    holdInPlace(sn, c0);
    wirePanel();
  }
  const pageOpen = (nid) => { const top = panelStack[panelStack.length - 1]; return !$("panel").classList.contains("hidden") && !!top && top.sel === nid && !top.page && !top.kind; };
  // in-app Back (button, Esc): a page that is the browser's last step goes back through the browser, so both stay in step
  function panelBack() {
    if (panelStack.length < 2) return;
    if ((navKinds[navKinds.length - 1] || "").endsWith("p")) { window.history.back(); return; }
    panelBackNow();
  }
  // the browser went back over n pages: show the one before them, or close the panel
  function pagesBack(n) {
    if (panelStack.length > n) { panelStack.length -= n - 1; panelBackNow(); }
    else if (!pagePart(location.hash.slice(1))) closePanel();      // (else, after a refresh, that page is opened from its address)
  }
  function panelBackNow() {
    if (panelStack.length < 2) return;
    panelStack.pop();
    const p = panelStack[panelStack.length - 1];
    if (p.page) {
      pageOnWay = p.page; setTimeout(() => { if (pageOnWay === p.page) pageOnWay = null; }, 8000);
      if (EXT.pageBack && EXT.pageBack(p.page)) return;
      if (TOOLS.pageBack && TOOLS.pageBack(p.page)) return;
      pageOnWay = null;
    }
    clearTrail();
    showClusterKeys(p.keys || null);
    mentionsSel = p.ms || null;   // back on a "how this case cites it" page: its address says so again
    select(p.sel);
    showPanel(p.html, true);
    restorePlace(p.place);
  }
  function wirePanel() {
    const d = $("detail");
    const pb = d.querySelector(".pback");
    if (pb) pb.onclick = panelBack;
    for (const b of d.querySelectorAll(".copyratio")) b.onclick = async () => {
      try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = "Copied ✓"; }
      catch (e) { b.textContent = "Copy failed"; }
      setTimeout(() => { b.textContent = "Copy"; }, 1600);
    };
    for (const a of d.querySelectorAll(".ft-cite:not(.bul)")) a.onclick = (ev) => { ev.preventDefault(); if (a.dataset.full) openCase(+a.dataset.full); else openExt(+a.dataset.cite); };
    for (const e of d.querySelectorAll("button[data-full]")) e.onclick = () => openCase(+e.dataset.full);
    for (const a of d.querySelectorAll(".ft-law[data-law]")) a.onkeydown = (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); a.click(); } };
    for (const a of d.querySelectorAll(".ft-law")) a.onclick = () => {
      if (!a.dataset.v || (a.dataset.law === "prov" && !a.dataset.v.includes(" — "))) return;   // a section we couldn't tie to an act
      const curCase = selCase();
      if (curCase) openMentions(curCase, a.dataset.law, a.dataset.v); else openEntity(a.dataset.law, a.dataset.v);
    };
    for (const a of d.querySelectorAll(".jumps a")) a.onclick = (ev) => {
      ev.preventDefault();
      const t = document.getElementById(a.getAttribute("href").slice(1));
      if (t) { t.scrollIntoView({ block: "center", behavior: "smooth" }); t.classList.add("flash"); setTimeout(() => t.classList.remove("flash"), 1500); }
    };
    for (const e of d.querySelectorAll("[data-allsecs]")) e.onclick = () => { e.nextElementSibling.hidden = false; e.remove(); };
    for (const e of d.querySelectorAll("[data-mention]")) e.onclick = (ev) => {
      ev.stopPropagation();
      openMentions(+e.dataset.cid, e.dataset.mention, e.dataset.v);
    };
    for (const e of d.querySelectorAll("[data-case]")) e.onclick = () => focusCase(+e.dataset.case);
    for (const e of d.querySelectorAll("[data-ent]")) e.onclick = () => openEntity(e.dataset.ent, e.dataset.v);
    for (const e of d.querySelectorAll("[data-ext]")) e.onclick = () => openExt(+e.dataset.ext);
    for (const e of d.querySelectorAll("[data-filter]")) e.onclick = () => setFilter(e.dataset.filter, e.dataset.v);
    for (const e of d.querySelectorAll("[data-af],[data-aq],[data-as]")) e.onclick = (ev) => { ev.stopPropagation(); useAbout(e.dataset); };
    for (const t of d.querySelectorAll(".tab")) t.onclick = () => {
      for (const x of d.querySelectorAll(".tab")) x.classList.toggle("on", x === t);
      for (const p of d.querySelectorAll(".tabpane")) p.classList.toggle("hidden", p.dataset.pane !== t.dataset.tab);
    };
    const fb = d.querySelector("[data-focus]");
    if (fb) fb.onclick = () => { const i = fb.dataset.focus.indexOf("|"), t = fb.dataset.focus.slice(0, i), k = fb.dataset.focus.slice(i + 1); enterFocus(t, t === "case" || t === "ext" ? +k : k); };
    wireClusters(d);
    for (const bar of d.querySelectorAll(".citebar")) drawCiteBar(bar);
    for (const b of d.querySelectorAll("[data-bulopen]")) b.onclick = () => BUL.open(+b.dataset.bulopen);
    for (const b of d.querySelectorAll("[data-used]")) b.onclick = (ev) => { ev.stopPropagation(); openUsed(b); };
    if (EXT.wirePanel) EXT.wirePanel(d);
    if (TOOLS.wirePanel) TOOLS.wirePanel(d);
    if (LAWS.wirePanel) LAWS.wirePanel(d);
  }
  const tabs = (list) => `<div class="tabs">${list.map(([k, l], i) => `<button class="tab ${i ? "" : "on"}" data-tab="${k}">${l}</button>`).join("")}</div>`;
  const pane = (k, html, first) => `<div class="tabpane ${first ? "" : "hidden"}" data-pane="${k}">${html}</div>`;

  async function openCase(cid, tries = 0) {
    const seq = select(cid);
    // the panel answers at once: number, title and tags from the data already loaded, while the full page loads
    const top = panelStack[panelStack.length - 1], lc0 = byId.get(cid);
    let loaded = false;
    if (!tries && lc0 && !(top && top.sel === cid && !$("panel").classList.contains("hidden"))) {
      setTimeout(() => {
        if (loaded || seq !== selSeq) return;   // already loaded, or something else was picked
        showPanel(`
          <div class="nnhead">${nn(lc0.decision_no, "big")}${scMark(lc0)}</div>
          <h2>${esc(lc0.subject)}</h2>
          <div class="abouttags">${aboutTags(lc0).map((t) => aboutChip(t, false)).join("")}</div>
          <div class="meta"><b>${nkpRef(lc0)}</b>${lc0.sc ? "" : ` · ${NE(lc0.decision_date_bs || "")}`}</div>
          <div class="loadingline">Loading the judgement…</div>`);
      }, 60);
    }
    let c;
    try { c = await fetch("/api/case/" + cid).then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }); }
    catch (e) {   // the app may still be starting up: try again shortly
      if (seq === selSeq && tries < 4) setTimeout(() => { if (seq === selSeq) openCase(cid, tries + 1); }, 2500);
      return;
    }
    if (seq !== selSeq) return;   // something else was picked while this loaded
    loaded = true;   // a placeholder still waiting to show must not cover the page
    const lc = byId.get(cid);
    const cites = c.cited.map((k) => {
      const t = byDec.get(k.decision_no);
      return t ? caseRow(t) : `<li>${nn(k.decision_no)}<span class="clickable" data-ext="${k.decision_no}">${nkpRef(null, k)}<span class="sub">not downloaded yet · cited by ${citeAll.get(k.decision_no) || 1} downloaded case(s)</span></span></li>`;
    });
    const by = (citedBy.get(cid) || []).map((x) => caseRow(byId.get(x), usedTag(c, x)));
    // lists name a judge, Act or institution one way everywhere; say so when this judgement words it differently
    const asWritten = (name) => {
      if (!c.written || !(name in c.written)) return "";
      const w = c.written[name];
      return w === null ? `<span class="aswritten unc">not found in these words on this page (a standard name added by the app)</span>`
        : w !== name ? `<span class="aswritten">as written here: ${esc(w)}${/ऋय|तजभ|िब|mभ|भm|ऋऋ|क्ष्ल|ऋच्ऋ|ऋभ्|ऋब्/.test(w) ? " (English, garbled on nkp.gov.np)" : ""}</span>` : "";
    };
    const acts = new Map();
    for (const a of c.acts) acts.set(a, []);
    for (const p of c.provisions) { const a = actOf(p); if (!acts.has(a)) acts.set(a, []); acts.get(a).push(p); }
    // international treaties and declarations stand apart from Nepal's own laws (names from nkp/treaty.py)
    // by number (दफा 2, 2(1), 3 … 10), the first 20 in view and the rest one click away
    const bySection = (x, y) => (x.split(" — ")[1] || x).localeCompare(y.split(" — ")[1] || y, "ne", { numeric: true });
    const secChips = (chips) => chips.slice(0, 20).join("") + (chips.length > 22 ? `<button type="button" class="badge clickable" data-allsecs>+${NE(chips.length - 20)} more</button><span hidden>${chips.slice(20).join("")}</span>` : chips.slice(20).join(""));
    const lawRow = ([a, ps]) => `<li style="display:block"><span class="clickable" data-mention="act" data-cid="${c.id}" data-v="${esc(a)}" title="Show where and how this judgement cites it"><b>${esc(a)}</b></span>${constMark(c, a)}${yearMark(c, a)}${asWritten(a)}${oldMarkLaw(c, a)}
        <div>${secChips(ps.sort(bySection).map((p) => `<span class="badge clickable" data-mention="prov" data-cid="${c.id}" data-v="${esc(p)}" title="Show where and how this judgement cites it">${esc(p.split(" — ")[1] || p)}</span>`))}</div></li>`;
    const own = [...acts].filter(([a]) => !isTreaty(a)).map(lawRow), treaties = [...acts].filter(([a]) => isTreaty(a));
    const decl = treaties.filter(([a]) => a.includes("घोषणापत्र")).map(lawRow), conv = treaties.filter(([a]) => !a.includes("घोषणापत्र")).map(lawRow);
    const rowsOf = (title, note, list) => list.length ? `<h3 class="lawgroup">${title} (${list.length})</h3>${note ? `<div class="hint lawnote">${note}</div>` : ""}<ul class="rows">${list.join("")}</ul>` : "";
    const laws = treaties.length ? rowsOf("Nepal's laws", "", own) + rowsOf("International treaties", "", conv) + rowsOf("Declarations", "Not treaties: states don't sign or ratify a declaration.", decl)
      : `<ul class="rows">${own.join("") || "<li>—</li>"}</ul>`;
    const summary = `
      <dl class="kv">
        <dt>Outcome</dt><dd>${esc(c.site_outcome || "—")}</dd>
        <dt>Bench</dt><dd>${c.bench_type ? `<span class="badge clickable" data-filter="bench" data-v="${esc(c.bench_type)}" title="${c.sc ? "The bench named on the first scanned page" : "nkp.gov.np's इजलास type"}. Click for all cases of this bench type">${esc(c.bench_type)}</span>` : esc(c.bench || "—")}${benchUnc(c)}${c.bench_type && c.bench && c.bench.replace(/\s/g, "") !== benchNe(c).replace(/\s/g, "") ? `<span class="aswritten">as written in the judgement: ${esc(c.bench)}</span>` : ""}</dd>
        <dt>Decided</dt><dd>${NE(c.decision_date_bs || "?")} BS${c.decision_date_ad ? ` · ${c.decision_date_ad} AD` : ""}${dateUnc(c)}</dd>
        <dt>Published</dt><dd>${c.sc ? `Supreme Court website (not found in ने.का.प.)` : `ने.का.प. ${NE(c.nkp_year || "")}, ${esc(c.nkp_month_name || "")}, अङ्क ${NE(c.nkp_issue || "")} (भाग ${NE(c.nkp_volume || "")})${volUnc(c)}`}${(c.court_pdf || []).map((u) => ` · <a href="${esc(u)}" target="_blank" rel="noopener">the court's own PDF ↗</a>`).join("")}${(c.bulletins || []).map((b) => ` · <button class="linkbtn" data-bulopen="${b.id}" title="The court's own short summary of this judgement, in its bulletin">${esc(b.cite)}</button>`).join("")}</dd>
        <dt>Case no.</dt><dd>${c.case_numbers.map(esc).join(", ") || "—"}</dd>
        <dt>Case type</dt><dd>${c.site_case_type ? `<span class="badge clickable" data-filter="type" data-v="${esc(c.site_case_type)}" title="nkp.gov.np's मुद्दाको किसिम. Click for all cases of this type">${esc(c.site_case_type)}</span>` : ""}${procNe(c) && kindOf(c) !== c.site_case_type ? `<span class="badge clickable" data-filter="type" data-v="${esc(kindOf(c))}" title="${PROC_TIP}. Click for all cases of this type that came this way">${esc(procNe(c))}</span><span class="cmark" title="${PROC_TIP}">inferred</span>` : ""}${!c.site_case_type && !procNe(c) ? "—" : ""}</dd>
        <dt>Topics</dt><dd>${c.categories.map((x) => `<span class="badge clickable" data-filter="cat" data-v="${esc(x)}">${esc(x)}</span>`).join("") || "—"}${catUnc(c)}</dd>
        <dt>Principle tags</dt><dd>${c.principle_tags.map((x) => `<span class="badge clickable" data-filter="prin" data-v="${esc(x)}">${esc(x)}</span>`).join("") || "—"}</dd>
      </dl>`;
    const notes = (names) => names.map((n) => [n, asWritten(n)]).filter(([, h]) => h).map(([n, h]) => `<div class="hint">${esc(n)}: ${h}</div>`).join("");
    const judges = `<ul class="rows">${c.judges.map((j) => entLink("judge", j, casesOfEntity("judge", j).length)).join("") || "<li>—</li>"}</ul>${notes(c.judges)}
      <div class="hint">Click a judge for their cases, co-bench judges and most-applied laws.</div>`;
    const insts = `<ul class="rows">${c.institutions.map((i) => `<li><span class="clickable" data-ent="inst" data-v="${esc(i.name)}">${esc(i.name)}<span class="sub">${esc(i.type)}</span></span><span class="n ${i.role === "petitioner" ? "role-p" : "role-r"}">${i.role}</span></li>`).join("") || "<li class='hint'>No institution identified among the parties.</li>"}</ul>${notes(c.institutions.map((i) => i.name))}`;
    showPanel(`
      <div class="nnhead">${nn(c.decision_no, "big")}${scMark(c)}<button class="btn small focusbtn" data-focus="case|${c.id}" title="Focus in graph: this case with its judges, laws, institutions and citations">◎ Focus</button><a class="nkplink" href="${c.url}" target="_blank" rel="noopener" title="Open on ${c.sc ? "supremecourt.gov.np" : "nkp.gov.np"}">↗</a></div>
      <h2>${esc(c.subject)}</h2>
      ${recordNotes(c)}
      ${laterBench(c)}${overrulesList(c)}${oldNote(c)}
      ${TOOLS.caseLine ? TOOLS.caseLine(c) : ""}
      ${c.not_verbatim && !c.sc ? `<p class="cnote">The original page for this judgement couldn't be matched, so the text below is the app's cleaned copy, not the exact nkp.gov.np wording. Check it on nkp.gov.np (↗).</p>` : ""}
      ${citeBar("c:" + c.id, citeOf(c), c.decision_no)}
      <div class="abouttags">${aboutTags({ ...c, about: c.about && c.about.length ? c.about : (lc && lc.about) || [] }).map((t) => aboutChip(t)).join("")}</div>
      <div class="meta"><b>${nkpRef(c)}</b>${c.sc ? "" : ` · ${NE(c.decision_date_bs || "")}`}</div>
      ${partiesBlock(c)}
      ${c.sc ? scBlock(c) : matchBlock(c) + ratioBlock(c)}
      ${tabs([["sum", "Summary"], ["prec", `Precedents (${cites.length}↗ ${by.length}↙)`], ["judges", `Judges (${c.judges.length})`], ["laws", `Laws (${acts.size})`], ["inst", `Institutions (${c.institutions.length})`]])}
      ${pane("sum", summary, true)}
      ${pane("prec", `<h3>This case cites (${cites.length})</h3><ul class="rows">${cites.join("") || "<li>—</li>"}</ul><h3>Cited by downloaded cases (${by.length})</h3>${usedSum(c, by.length)}<ul class="rows">${by.join("") || "<li>—</li>"}</ul>`)}
      ${pane("judges", judges)}
      ${pane("laws", `${laws}<div class="hint">Click an act or section to see the passages where this judgement cites it; from there you can open all cases citing it.</div>`)}
      ${pane("inst", insts)}`);
  }
  // ---- parties: two labelled columns, institutions marked and clickable, details small and muted
  function partiesBlock(c) {
    const ps = c.parties_detail || [];
    // ~21 decisions: the page on nkp.gov.np has no party line at all (empty page, an order or note, judges only)
    if (!ps.length && c.sc) return `<div class="parties none">The parties could not be read for this judgement. Check the court's PDF.</div>`;
    if (!ps.length) return `<div class="parties none">No parties on the source page — nkp.gov.np gives no party line for this decision (usually an empty page, an order or note, or a judges-only page). Check the full text below.</div>`;
    const writ = ps.every((p) => !p.orig);
    const col = (side) => {
      // one entry per party (pid, from the server): a party restated in a cross-appeal, also with the sides swapped or
      // spelled a little differently, is listed once, on the side it first appears, with all its role tags
      const byId = new Map();
      for (const p of ps) {
        const id = p.pid ?? p.name;
        let e = byId.get(id);
        if (!e) byId.set(id, (e = { ...p, tags: [], names: [], details: [] }));
        const tag = ([p.appeal, p.orig].filter(Boolean).join(" · ") || p.role) + (p.side !== e.side ? ` (${p.side} side)` : "");
        if (tag && !e.tags.includes(tag)) e.tags.push(tag);   // a line with no role label on the page has no tag
        // nothing the judgement wrote is dropped by listing the party once: every wording is kept and shown
        if (!e.names.includes(p.name)) e.names.push(p.name);
        const d = p.detail || (p.name !== e.names[0] ? p.name : "");
        if (d && !e.details.includes(d)) e.details.push(d);
        e.inst = e.inst || p.inst;
      }
      const list = [...byId.values()].filter((x) => x.side === side);
      const heading = side === "petitioner" ? (writ ? "Petitioner side · निवेदक" : "Appellant / petitioner side") : (writ ? "Respondent side · विपक्षी" : "Respondent side");
      // a side the page never names (some pages repeat the petitioner's line after "विरुद्ध", or stop after one side)
      if (!list.length) return `<div class="pcol ${side}"><div class="plabel">${heading}</div><div class="aswritten unc">not named on the nkp.gov.np page: check the full text below</div></div>`;
      const one = (p) => `<div class="party">
          ${p.inst ? `<span class="instmark" title="Institution"></span><span class="pname clickable" data-ent="inst" data-v="${esc(p.inst)}">${esc(p.name)}</span>`
                   : `<span class="pname">${esc(p.name)}</span>`}
          <div class="ptags">${p.tags.map((t) => `<span class="ptag" title="appeal-stage role · role in the original case">${esc(t)}</span>`).join("")}</div>
          ${p.unverified ? unmatchedNote : ""}
          ${p.uncertain ? `<div class="aswritten unc" title="${esc(p.uncertain)}">uncertain: the party's name couldn't be picked out of this description with confidence, so it is shown as written</div>` : ""}
          ${p.placed ? `<div class="aswritten unc" title="The page's role label is missing, misspelt or the same on both sides, so the side comes from where the party is listed: before विरुद्ध is the petitioner side, after it the respondent side">uncertain: side read from its place before/after विरुद्ध</div>` : ""}
          ${p.maybe ? `<div class="pmaybe" title="The names or addresses differ enough that they are kept apart">uncertain: may be the same party as ${esc(p.maybe)}</div>` : ""}
          ${p.names.length > 1 ? `<div class="pdetail">also written: ${p.names.slice(1).map(esc).join(" · ")}</div>` : ""}
          ${p.details.map((d) => `<div class="pdetail">${esc(d)}</div>`).join("")}</div>`;
      const shown = list.slice(0, 4).map(one).join("");   // up to four names in full; a longer list opens on demand
      const more = list.length > 4 ? `<details class="pmore"><summary>+${list.length - 4} more</summary>${list.slice(4).map(one).join("")}</details>` : "";
      return `<div class="pcol ${side}"><div class="plabel">${heading}</div>${shown}${more}</div>`;
    };
    const cross = new Set(ps.map((p) => p.block)).size > 1;
    return `<div class="parties"><div class="ptitle">पक्ष · Parties${cross ? `<span class="rsrc">cross-appeals: each party is listed once, with all its roles</span>` : ""}</div>
      <div class="pgrid">${col("petitioner")}<div class="vs">वि.</div>${col("respondent")}</div></div>`;
  }
  // ---- a judgement from the court's website: its own summary and the way to the scanned pages; nothing machine-read is
  // shown as text
  function scBlock(c) {
    const s = ((c.principles || [])[0] || {}).text;
    return `${s ? `<div class="ratio"><div class="rlabel">The court website's own summary <button class="btn small copyratio" data-copy="${esc(`${s} (सर्वोच्च अदालत, ${nkpRef(c)})`)}" title="Copy it with the case number">Copy</button></div><div class="rtext">${esc(s)}</div></div>` : ""}
      ${scMatch(c)}
      <p class="cnote">This judgement is published as ${c.sc.pages ? `${c.sc.pages} scanned pages` : "scanned pages"}. Search, judges, laws and precedents here come from scanned text read by AI, so some may be missing or wrong. Quote only from the PDF.</p>`;
  }
  // where the searched words are on its scanned pages: the page numbers, and the first place as the court printed it (a strip
  // of the page's own picture: what the machine read is not shown as text)
  function scMatch(c) {
    const ts = searchTerms.filter((t) => t && t.length > 1);
    if (!ts.length || !(c.sc || {}).pages) return "";
    const t = encodeURIComponent(ts.join("|")), id = "scm" + c.id;
    fetch(`/api/court-find/${c.id}?t=${t}`).then((r) => (r.ok ? r.json() : null)).then((r) => {
      const box = $(id); if (!box || !r || !r.n) return;
      const to = (p) => `/c/${c.id}?hl=${t}#p-${p}`, first = r.pages.find((x) => x.hits.some((h) => h.length)), FEW = 12;
      const link = (x) => `<a href="${to(x.p)}" target="_blank" rel="noopener" title="${x.hits.length} mention${x.hits.length === 1 ? "" : "s"} on this page">${NE(x.p)}</a>`;
      box.classList.remove("hidden");
      box.innerHTML = `<div class="rlabel">Where your search appears · ${NE(r.n)} mention${r.n === 1 ? "" : "s"}
          <a class="btn small" href="${to(r.pages[0].p)}" target="_blank" rel="noopener" title="Open the scanned pages at the first mention; use ↑ ↓ there for the others">Show on the page ↗</a></div>
        <div class="scpages">Page${r.pages.length === 1 ? "" : "s"} ${r.pages.slice(0, FEW).map(link).join(" ")}${r.pages.length > FEW ? ` <details><summary>+${NE(r.pages.length - FEW)} more</summary>${r.pages.slice(FEW).map(link).join(" ")}</details>` : ""}</div>
        ${first && c.sc.local ? `<a class="scstrip" href="${to(first.p)}" target="_blank" rel="noopener" title="Page ${first.p} of the court's scan"><img alt="The place on page ${first.p} of the court's scan"></a>` : ""}`;
      const im = box.querySelector(".scstrip img");
      if (!im) return;
      const hit = first.hits.find((h) => h.length), H = 9, y0 = Math.max(0, Math.min(100 - H, hit[0][1] - H / 2 + hit[0][3] / 2)), s = im.parentElement;
      im.onload = () => { s.style.aspectRatio = `${im.naturalWidth} / ${im.naturalHeight * H / 100}`; s.classList.add("on"); };
      im.onerror = () => s.remove();
      im.style.top = -y0 / H * 100 + "%";
      for (const [l, tp, w, h] of first.hits.flat()) {
        if (tp + h < y0 || tp > y0 + H) continue;
        const m = document.createElement("i");
        m.style.cssText = `left:${l}%;width:${w}%;top:${(tp - y0) / H * 100}%;height:${h / H * 100}%`;
        s.append(m);
      }
      im.src = `/court-pdf/${c.id}/${first.p}.jpg`;
    }).catch(() => {});
    return `<div class="matchbox scmatch hidden" id="${id}"></div>`;
  }
  const unmatchedNote = `<div class="aswritten unc">couldn't be matched word for word to the nkp.gov.np page: check the original</div>`;
  // ---- opened from a search: where the searched words appear in this judgement (the page's own text, marked),
  // unless the ratio shown below already contains them; "Show in full judgement" opens the text at that place
  function searchRx() {
    const ts = searchTerms.filter((t) => t && t.length > 1).map((t) => anyDigits(t));
    return ts.length ? new RegExp(ts.join("|"), "g") : null;
  }
  function matchBlock(c) {
    const rx = searchRx();
    if (!rx || !c.full_text) return "";
    const prim = ((c.ratio || {}).primary || {}).text || "";
    rx.lastIndex = 0;
    if (prim && rx.test(prim)) return "";
    const lines = c.full_text.split("\n");
    let n = 0, first = -1;
    lines.forEach((l, i) => { rx.lastIndex = 0; const m = l.match(rx); if (m) { n += m.length; if (first < 0) first = i; } });
    if (first < 0) {
      // a precedent shown because the searched cases cite it, though its own text never uses the words
      const n2 = searchIds ? (citedBy.get(c.id) || []).filter((i) => searchIds.has(i)).length : 0;
      return n2 ? `<div class="matchbox none"><div class="rlabel">Why it's here</div><div class="hint">This judgement doesn't use your search words. It's shown because ${NE(n2)} judgement${n2 === 1 ? "" : "s"} in your search cite${n2 === 1 ? "s" : ""} it.</div></div>` : "";
    }
    const l = lines[first];
    rx.lastIndex = 0;
    const at = l.search(rx), a = Math.max(0, at - 220), z = Math.min(l.length, at + 320);
    const piece = (a > 0 ? "… " : "") + l.slice(a, z) + (z < l.length ? " …" : "");
    return `<div class="matchbox"><div class="rlabel">Where your search appears · ${NE(n)} mention${n === 1 ? "" : "s"} in this judgement
        <a class="btn small" href="/c/${c.id}?hl=${encodeURIComponent(searchTerms.filter((t) => t && t.length > 1).join("|"))}" target="_blank" rel="noopener" title="Open the full judgement at the first mention; use ↑ ↓ there for the others">Show in full judgement ↗</a></div>
      <div class="mtext">${highlightText(esc(piece))}</div></div>`;
  }
  // ↑ ↓ between the marked words in the open full judgement
  function hitNav(panel, dir) {
    const wrap = panel.querySelector(".fulltextwrap");
    if (!wrap) return;
    wrap.open = true;
    const marks = [...wrap.querySelectorAll(".fulltext mark")];
    if (!marks.length) return;
    let k = +(wrap.dataset.hit ?? -1) + dir;
    k = (k + marks.length) % marks.length;
    wrap.dataset.hit = k;
    marks.forEach((m, i) => m.classList.toggle("cur", i === k));
    marks[k].scrollIntoView({ block: "center", behavior: "smooth" });
    const lab = wrap.querySelector(".hitpos");
    if (lab) lab.textContent = `${NE(k + 1)} / ${NE(marks.length)}`;
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-hitgo],[data-hitnav]");
    if (!b) return;
    const panel = b.closest("#detail") || document;
    if (b.dataset.hitgo) { const w = panel.querySelector(".fulltextwrap"); if (w) delete w.dataset.hit; hitNav(panel, 1); }
    else hitNav(panel, +b.dataset.hitnav);
  });
  // ---- ratio decidendi: the primary principle, copyable with its citation; the rest on demand
  function ratioBlock(c) {
    const r = c.ratio || {};
    const prim = r.primary;
    if (!prim) return `<div class="ratio none"><div class="rlabel">Ratio decidendi · मुख्य सिद्धान्त</div><div class="hint">No headnote, and no clear holding found in the text.</div></div>`;
    const cite = `(ने.का.प. ${NE(c.nkp_year || "")}, अङ्क ${NE(c.nkp_issue || "")}, नि.नं. ${NE(c.decision_no || "")})`;
    const others = (r.principles || []).filter((p) => p.i !== prim.i);
    return `<div class="ratio">
      <div class="rlabel">Ratio decidendi · मुख्य सिद्धान्त
        ${r.source === "text" ? `<span class="rsrc">From the judgement text (no official headnote)</span>` : ""}
        <button class="btn small copyratio" data-copy="${esc(prim.text + " " + cite)}" title="Copy the principle with its citation">Copy</button></div>
      <div class="rtext">${esc(prim.text)}</div>${prim.unmatched ? unmatchedNote : ""}
      <div class="rmeta">${prim.paras ? `प्रकरण ${NE(prim.paras)}` : ""}${prim.quoted ? `${prim.paras ? " · " : ""}quoted by ${NE(prim.quoted)} later case(s)` : ""}</div>
      ${others.length ? `<details class="rall"><summary>All principles (${NE((r.principles || []).length)})</summary>
        ${(r.principles || []).map((p, k) => `<div class="principle"><span class="pnum">${NE(k + 1)}</span>${esc(p.text)}${p.unmatched ? unmatchedNote : ""}${p.paras ? `<small>प्रकरण ${NE(p.paras)}${p.quoted ? ` · quoted by ${NE(p.quoted)}` : ""}</small>` : ""}</div>`).join("")}</details>` : ""}
    </div>`;
  }
  // ---- full judgement with the parties block and the headnotes highlighted, plus jump links
  function fullTextBlock(c) {
    const lines = (c.full_text || "").split("\n");
    const prinTexts = ((c.ratio || {}).principles || []).map((p) => p.text);
    const partyRaw = (c.parties_detail || []).map((p) => p.detail || p.name);
    const mk = c.marks || { cites: [], laws: [], quoted: [] };
    const byLine = new Map();
    const add = (i, sp) => { if (!byLine.has(i)) byLine.set(i, []); byLine.get(i).push(sp); };
    mk.cites.forEach((x, k) => add(x.line, { ...x, type: "cite", k }));
    mk.laws.forEach((x, k) => add(x.line, { ...x, type: "law", k }));
    const quoted = new Map(mk.quoted.map((q) => [q.line, q.n]));
    const cid = c.id, citeFirst = new Map(), lawFirst = new Map();
    // one line of text -> html with citation links and law highlights (citations win overlaps)
    const markLine = (l, i) => {
      const spans = (byLine.get(i) || []).sort((a, b) => a.start - b.start || (a.type === "cite" ? -1 : 1));
      let out = "", pos = 0;
      for (const sp of spans) {
        if (sp.start < pos) continue;
        out += highlightText(esc(l.slice(pos, sp.start)));
        const txt = esc(l.slice(sp.start, sp.end));
        if (sp.type === "cite") {
          const idc = `ftc-${cid}-${sp.k}`;
          if (!citeFirst.has(sp.dn)) citeFirst.set(sp.dn, idc);
          const t = byDec.get(sp.dn);
          out += `<a id="${idc}" class="ft-cite" data-cite="${sp.dn}" title="${t ? esc("नि.नं. " + NE(sp.dn) + " — " + t.subject) : "Not downloaded yet — click to see it or fetch it"}">${txt}</a>`;
        } else if (sp.unclear) {
          // a section whose law isn't clear (or isn't one we recognise): marked, never linked to a guess
          out += `<span class="ft-law sec unclear" title="${esc(NE(sp.name))}: which law this belongs to is not clear, so it is not linked">${txt}</span>`;
        } else {
          const idl = `ftl-${cid}-${sp.k}`;
          if (!lawFirst.has(sp.name)) lawFirst.set(sp.name, idl);
          const g = sp.guess ? ` data-guess="${esc(sp.guess)}"` : "";   // NajirKosh's reading, not the text's words (nkp/seclink.py)
          out += `<span id="${idl}" class="ft-law ${sp.kind}${sp.guess ? " guess" : ""}" data-law="${sp.kind === "act" ? "act" : "prov"}" data-v="${esc(sp.name)}"${g} title="${esc(NE(sp.name))}${sp.guess ? " (uncertain: NajirKosh's reading, please confirm)" : ""}">${txt}</span>`;
        }
        pos = sp.end;
      }
      return out + highlightText(esc(l.slice(pos)));
    };
    const jumps = { parties: null, heads: [], quoted: [] };
    const html = lines.map((l, i) => {
      const e = markLine(l, i), idl = `ft-${cid}-${i}`;
      const isParty = partyRaw.some((x) => x && (l.includes(x.slice(0, 40)) || x.includes(l.slice(0, 40)))) && l.length > 8;
      const hn = prinTexts.findIndex((t) => l.length > 25 && t.includes(l.slice(0, 60)));
      const q = quoted.get(i);
      if (q) jumps.quoted.push({ id: idl, n: q });
      const qtag = q ? `<span class="ft-qtag">quoted by ${NE(q)} later case${q > 1 ? "s" : ""}</span>` : "";
      if (isParty) { if (!jumps.parties) jumps.parties = idl; return `<span id="${idl}" class="ft-party">${e}</span>`; }
      if (hn >= 0) { jumps.heads.push({ id: idl, n: hn + 1 }); return `<span id="${idl}" class="ft-ratio${q ? " ft-quoted" : ""}">${qtag}${e}</span>`; }
      if (q) return `<span id="${idl}" class="ft-quoted">${qtag}${e}</span>`;
      return e;
    }).join("\n");
    // indexes
    const precIdx = [...citeFirst.entries()].map(([dn, idc]) => ({ dn, idc, all: citeAll.get(dn) || 0, t: byDec.get(dn) }))
      .sort((a, b) => b.all - a.all || b.dn - a.dn);
    const lawIdx = [...lawFirst.entries()].sort((a, b) => (a[0].includes(" — ") - b[0].includes(" — ")) || a[0].localeCompare(b[0]));
    const quotedJ = jumps.quoted.sort((a, b) => b.n - a.n);
    const idx = [];
    if (jumps.parties) idx.push(`<a href="#${jumps.parties}">Parties</a>`);
    if (jumps.heads.length) idx.push(jumps.heads.map((h) => `<a href="#${h.id}">Headnote ${NE(h.n)}</a>`).join(" · "));
    const block = (title, items) => items.length ? `<details class="jumpgroup"><summary>${title}</summary><div class="jumplist">${items.join("")}</div></details>` : "";
    return `<details class="fulltextwrap"><summary>Read full judgement · ${Math.round((c.full_text || "").length / 1000)}k characters</summary>
      <div class="jumps">${(() => { const rx = searchRx(); if (!rx) return ""; const n = ((c.full_text || "").match(rx) || []).length;
          return n ? `<div class="hitnav">Your search: <span class="hitpos">${NE(n)} mention${n === 1 ? "" : "s"}</span><button class="btn small" data-hitnav="-1" title="Previous mention">↑</button><button class="btn small" data-hitnav="1" title="Next mention">↓</button></div>` : ""; })()}
        ${idx.length ? `Jump to: ${idx.join(" · ")}` : ""}
        ${block(`Precedents cited (${NE(precIdx.length)})`, precIdx.map((x) => `<a href="#${x.idc}" class="jrow">${nn(x.dn)}<span>${x.t ? esc(trunc(x.t.subject, 34)) : "not downloaded"}</span><small>cited by ${NE(x.all)} case${x.all === 1 ? "" : "s"} in the database</small></a>`))}
        ${block(`Passages later cases quote (${NE(quotedJ.length)})`, quotedJ.map((x, k) => `<a href="#${x.id}" class="jrow"><span>Passage ${NE(k + 1)}</span><small>quoted by ${NE(x.n)} later case${x.n > 1 ? "s" : ""}</small></a>`))}
        ${block(`Laws (${NE(lawIdx.length)})`, lawIdx.map(([name, idl]) => `<a href="#${idl}" class="jrow ${name.includes(" — ") ? "sec" : "act"}"><span>${esc(NE(name))}</span></a>`))}
      </div><div class="fulltext">${html}</div></details>`;
  }

  // judgement text is shown exactly as on nkp.gov.np: highlighting only wraps it, never changes it. A search term
  // written with either kind of digit matches either kind.
  const anyDigits = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/[0-9०-९]/g, (d) => { const n = +ASCII(d); return `[${n}${NE(n)}]`; });
  function highlightText(s) {
    const ts = searchTerms.filter((t) => t && t.length > 1).map((t) => anyDigits(esc(t)));
    return ts.length ? s.replace(new RegExp(ts.join("|"), "g"), (m) => `<mark>${m}</mark>`) : s;
  }

  function openExt(dn) {
    const t = byDec.get(dn);
    if (t) { openCase(t.id); return; }
    const ref = extRef.get(dn) || { decision_no: dn };
    select("x:" + dn);
    const citers = CASES.filter((c) => c.cited.some((k) => k.decision_no === dn)).sort((a, b) => b.pub_order - a.pub_order);
    showPanel(`
      <div class="etype">Cited precedent · not downloaded yet</div>
      <div class="nnhead">${nn(dn, "big")}<button class="btn small focusbtn" data-focus="ext|${dn}" title="Focus in graph: this precedent with the cases citing it">◎ Focus</button><a class="nkplink" target="_blank" rel="noopener" href="https://nkp.gov.np/advance_search/?Submit=Yes&nirnaya_number=${dn}" title="Find on nkp.gov.np">↗</a></div>
      <h2>${nkpRef(null, ref)}</h2>
      ${citeBar("x:" + dn, nkpRef(null, ref), dn)}
      <div class="meta">Cited by ${citers.length} downloaded judgement(s). ${EXT.fetchButton ? "Fetch it to see" : "Find it on nkp.gov.np to see"} its subject, headnote, judges and its own citations.</div>
      <div class="actions">
        ${EXT.fetchButton ? EXT.fetchButton(dn) : `<a class="btn primary" target="_blank" rel="noopener" href="https://nkp.gov.np/advance_search/?Submit=Yes&nirnaya_number=${dn}">Find on nkp.gov.np ↗</a>`}
      </div>
      <h3>Cited by</h3><ul class="rows">${citers.map((c) => caseRow(c)).join("")}</ul>`);
  }
  // an international treaty or declaration, by the names nkp/treaty.py gives them
  const isTreaty = (a) => /(महासन्धि|प्रतिज्ञापत्र|घोषणापत्र|बडापत्र|रोम विधान).*, (19|20)\d\d$/.test(a);
  const kindLabel = (type, v) => (type === "act" && isTreaty(v) ? (v.includes("घोषणापत्र") ? "Declaration · घोषणापत्र" : "Treaty · सन्धि")
    : type === "prov" && isTreaty(v.split(" — ")[0]) ? "Article · धारा" : `${ENT[type].label} · ${ENT[type].ne}`);
  function openEntity(type, v) {
    select(`e:${type}:${v}`);
    const cases = casesOfEntity(type, v).sort((a, b) => b.pub_order - a.pub_order);
    const ranked = rankPrecedents(cases).filter((x) => x.topic > 0);
    const rel = relatedEntities(type, v, cases);
    const st = ENT[type];
    let body = "", sub = "";
    const precList = `<h3>Most-cited precedents in these cases</h3><ul class="rows">${ranked.slice(0, 8).map(precRow).join("") || "<li class='hint'>These cases cite no precedents we could detect.</li>"}</ul>`;
    const roleOf = (c) => (c.institutions.find((i) => i.name === v) || {}).role;
    const caseList = `<h3>Cases (${cases.length})</h3><ul class="rows">${cases.slice(0, 80).map((c) => caseRow(c,
      type === "inst" ? `<span class="n ${roleOf(c) === "petitioner" ? "role-p" : "role-r"}">${roleOf(c) || ""}</span>` : "")).join("")}</ul>`;
    if (type === "judge") {
      body = `${precList}
        <h3>Frequent co-bench judges</h3><ul class="rows">${(rel.judge || []).slice(0, 8).map(([j, n]) => entLink("judge", j, n)).join("") || "<li>—</li>"}</ul>
        <h3>Most-applied laws</h3><ul class="rows">${(rel.act || []).slice(0, 8).map(([a, n]) => entLink("act", a, n)).join("") || "<li>—</li>"}</ul>
        <h3>Outcomes</h3><div>${counts((c) => c.site_outcome, cases).map(([o, n]) => badge(`${o} ${n}`)).join("")}</div>${caseList}`;
    } else if (type === "act") {
      const inf = cases.filter((c) => c.const_inf && c.const_inf[v]).length;
      const cnote = v === "संविधान (अनिश्चित)"
        ? `<p class="cnote">These judgements write only “संविधान” or “नेपालको संविधान”, and the date and context don't settle which constitution they mean (for example, filed under one constitution and decided under the next). Open a case to see its wording and the reason.</p>`
        : inf ? `<p class="cnote">${NE(inf)} of these ${NE(cases.length)} judgement(s) don't name it in full: they write “संविधान” or “नेपालको संविधान”, and were matched to this constitution by year, date and context (marked <span class="cmark">inferred</span> in the case details).</p>` : "";
      body = `${cnote}<h3>Most-litigated sections</h3><ul class="rows">${(rel.prov || []).slice(0, 12).map(([p, n]) => entLink("prov", p, n)).join("") || "<li>—</li>"}</ul>
        ${precList}
        <h3>Judges who applied it most</h3><ul class="rows">${(rel.judge || []).slice(0, 6).map(([j, n]) => entLink("judge", j, n)).join("")}</ul>${caseList}`;
    } else if (type === "prov") {
      body = `<h3>Act</h3><ul class="rows">${entLink("act", actOf(v), casesOfEntity("act", actOf(v)).length)}</ul>${precList}
        <h3>Judges</h3><ul class="rows">${(rel.judge || []).slice(0, 6).map(([j, n]) => entLink("judge", j, n)).join("")}</ul>${caseList}`;
    } else if (type === "inst") {
      const byRole = {};
      for (const c of cases) for (const i of c.institutions) if (i.name === v) {
        const m = byRole[i.role] || (byRole[i.role] = new Map());
        m.set(c.site_outcome || "?", (m.get(c.site_outcome || "?") || 0) + 1);
      }
      sub = (cases[0] && (cases[0].institutions.find((i) => i.name === v) || {}).type) || "";
      body = `<dl class="kv">${Object.entries(byRole).map(([r, m]) => `<dt class="${r === "petitioner" ? "role-p" : "role-r"}">As ${r}</dt><dd>${[...m.values()].reduce((a, b) => a + b, 0)} case(s) · outcomes: ${[...m].map(([o, k]) => `${esc(o)} ${k}`).join(", ")}</dd>`).join("")}</dl>
        <div class="hint">Outcome = the Supreme Court's decision on the petition/appeal (जारी = writ issued, खारेज = dismissed, सदर = upheld, उल्टी = reversed).</div>
        ${precList}
        <h3>Judges who heard its cases</h3><ul class="rows">${(rel.judge || []).slice(0, 6).map(([j, n]) => entLink("judge", j, n)).join("")}</ul>
        <h3>Laws in its cases</h3><ul class="rows">${(rel.act || []).slice(0, 6).map(([a, n]) => entLink("act", a, n)).join("")}</ul>${caseList}`;
    }
    showPanel(`
      <div class="nnhead"><span class="etag" style="--tc:${st.color}">${kindLabel(type, v)}</span><button class="btn small focusbtn" data-focus="${type}|${esc(v)}" title="Focus in graph: show it with its cases and related entities">◎ Focus</button><button class="btn small" data-filter="${type}" data-v="${esc(v)}" title="Make these cases the current topic (key precedents update)">Use as topic</button>${TOOLS.entityButtons ? TOOLS.entityButtons(type, v, cases.length) : ""}</div>
      <h2>${esc(v)}</h2>
      <div class="meta">${sub ? esc(sub) + " · " : ""}${cases.length} downloaded judgement(s)</div>${body}`);
  }

  // desktop: the closing panel slides off to the right like a drawer. It leaves the layout at once (fixed where it
  // was), so the map widens behind it and the camera hold / refit below work as before; it is hidden at the end.
  let drawerT = 0;
  function drawerEnd() {
    clearTimeout(drawerT);
    const P = $("panel");
    if (!P.classList.contains("closing")) return;
    P.classList.remove("closing", "out");
    for (const k of ["top", "left", "width", "minWidth", "height"]) P.style[k] = "";
  }
  function drawerOut() {
    const P = $("panel");
    drawerEnd();
    if (reduceMotion || isPhone() || P.classList.contains("hidden")) return;
    const r = P.getBoundingClientRect();
    if (r.width < 50) return;
    Object.assign(P.style, { top: r.top + "px", left: r.left + "px", width: r.width + "px", minWidth: r.width + "px", height: r.height + "px" });
    P.classList.add("closing");
    requestAnimationFrame(() => requestAnimationFrame(() => { if (P.classList.contains("closing")) P.classList.add("out"); }));
    drawerT = setTimeout(drawerEnd, 330);
  }
  $("close").onclick = () => {
    if (document.body.classList.contains("fs")) { showKeyInPanel(); return; }   // split view: back to the key list
    closePanel(true);
  };
  function rewind(k) { rewinding = true; setTimeout(() => { rewinding = false; }, 1500); window.history.go(-k); }
  // the pages closed in the panel have nothing left to undo
  function pagesClosed() { navKinds.forEach((k, i) => { navKinds[i] = k === "p" ? "s" : k === "gp" ? "g" : k; }); }
  // stepsBack: the browser goes back over the steps of the pages closed (×), so the next Back is the one before them.
  // forNew: another search is about to be drawn (true keeps the node of the page left in sight, as `cameFrom`)
  function closePanel(stepsBack, cameFrom) {
    const forNew = cameFrom !== undefined;
    const c0 = camState();   // before the drawer slides: that takes the panel out of the layout and widens the map
    drawerOut();
    $("panel").classList.add("hidden"); panelPage = null; if (!cameFrom) clearTrail(); showClusterKeys(null); select(null); panelStack.length = 0;
    let k = 0;
    while (stepsBack && !restoring && navKinds[navKinds.length - 1 - k] === "p") k++;
    if (k) rewind(k); else pagesClosed();
    if (forNew) { setTimeout(() => Graph.width(el.clientWidth), 0); return; }     // the new view is framed when it is drawn
    // the graph widens again: everything stays where it was on screen; then, if the reader hasn't panned or zoomed
    // since this view was framed, one smooth glide frames it for the wider area. Nothing moves if the width didn't
    // change (phones, where the case page covers the map).
    setTimeout(() => { Graph.width(el.clientWidth); if (holdView(c0) && userPannedAt <= fitSince) setTimeout(() => recentre(false, false, true), 60); }, 0);
  }

  // "where and how does this judgement cite this act / section?"
  async function openMentions(cid, type, v) {
    const c = byId.get(cid);
    const q = type === "prov" ? "section=" + encodeURIComponent(v) : "act=" + encodeURIComponent(v);
    // the Act or section stays picked on the graph (ringed, its links lit), as a judge or a case does when clicked;
    // the case is picked instead only when the law isn't on the graph (a law link in the case's own text)
    const eid = `e:${type}:${v}`, onGraph = Graph.graphData().nodes.some((x) => x.id === eid);
    mentionsSel = { cid, type, v, id: onGraph ? eid : cid };
    const seq = select(mentionsSel.id);
    const r = await fetch(`/api/case/${cid}/mentions?${q}`).then((x) => x.json());
    if (seq !== selSeq) return;
    const label = { headnote: "Headnote · सिद्धान्त", related: "Listed under सम्बद्ध कानून", text: "Judgement text" };
    const items = r.mentions.map((m) => `<div class="mention ${m.where}">
        <div class="mwhere">${label[m.where]}${m.para ? ` · प्रकरण ${NE(m.para)}` : ""}</div>
        <div class="mtext">${m.html}</div></div>`);
    const n = casesOfEntity(type, v).length;
    showPanel(`
      <div class="etype">How this judgement cites the ${type === "prov" ? "section" : "act"}</div>
      <h2>${esc(v)}</h2>
      <div class="meta">in <span class="clickable" data-case="${cid}">${c ? `${nn(c.decision_no)} ${esc(c.subject)}` : "this case"}</span> ·
        ${r.scan ? "scanned judgement" : `${r.mentions.length} passage(s)`}</div>
      <div class="actions">
        <button class="btn primary" data-ent="${type}" data-v="${esc(v)}">All ${n} case(s) citing this ${type === "prov" ? "section" : "act"} →</button>
        <button class="btn" data-focus="${type}|${esc(v)}">◎ Focus on it</button>
      </div>
      ${r.scan ? `<p class="cnote">A program read this citation from the court's scanned pages, so it isn't quoted here and may be wrong. <a href="${esc(r.scan)}#pdf" target="_blank" rel="noopener">Check the PDF ↗</a></p>` : items.join("") || `<div class="hint" style="margin-top:12px">No passage in the stored text mentions it under this spelling. It may be cited through a variant or an abbreviation — check the full text on the Summary tab.</div>`}`, false, null, "mentions");
    const top = panelStack[panelStack.length - 1];
    if (top && top.kind === "mentions") top.ms = mentionsSel;
  }

  // ------------------------------------------------------------------ citing a case
  // 'X वि. Y, ने.का.प. २०६५, अङ्क १, नि.नं. ७९२३'; a side named through a complaint ("…को जाहेरीले श्री 5 को…")
  // is cited by the State, as in the judgements
  const partySide = (s) => String(s || "").trim().replace(/^.*जाहेरीले\s+/, "");
  function citeOf(c) {
    const parties = (c.party_line || "").split(" वि. ").filter((x) => x.trim()).map(partySide).join(" वि. ");
    return (parties ? parties + ", " : "") + (c.sc ? "सर्वोच्च अदालत, " : "") + nkpRef(c);
  }
  // the strip under a case's title
  function citeBar(key, cite, dn) { return `<div class="citebar" data-key="${key}" data-cite="${esc(cite)}" data-dn="${dn || ""}"></div>`; }
  function drawCiteBar(bar) {
    // a judgement in NajirKosh ("c:<id>") also gets its own page: the judgement viewer (nkp/pages.py), easy to share
    const page = bar.dataset.key.startsWith("c:") ? `<a class="btn small" data-page="${bar.dataset.key.slice(2)}" href="/c/${bar.dataset.key.slice(2)}" target="_blank" rel="noopener" title="The whole judgement on a page of its own (annotated), to read, print or share">Read full judgement ↗</a>` : "";
    const lm = (window.NK_LATER || {})[bar.dataset.dn];
    bar.innerHTML = `<div class="citerow"><button class="btn small cite-copy" title="Copy: ${esc(bar.dataset.cite)}">Copy citation</button>${page}</div>${lm ? `<div class="citewarn lbm-${lm.s}">Before citing: ${esc(NE(lm.t.charAt(0).toLowerCase() + lm.t.slice(1)))}</div>` : ""}`;
    const b = bar.querySelector(".cite-copy");
    b.onclick = async () => {
      try { await navigator.clipboard.writeText(bar.dataset.cite); b.textContent = "Copied ✓"; } catch (e) { b.textContent = "Copy failed"; }
      setTimeout(() => { b.textContent = "Copy citation"; }, 1600);
    };
    if (EXT.drawCiteBar) EXT.drawCiteBar(bar);
  }
  // after judgements were added to the database
  async function reloadCases() {
    const data = await fetch("/api/cases").then((x) => x.json());
    setCases(data); ENTITIES = null; anchorCache.key = "";
    refresh();
  }
  // put a given set of cases on screen as the current topic
  function showSet(ids, label, info) {
    searchIds = new Set(ids); searchTerms = []; searchLabel = label; $("searchinfo").textContent = info;
  }

  // ------------------------------------------------------------------ add-ons
  // An optional script loaded before this one may set window.najirKoshExt = (core) => hooks.
  // The official statute text (static/statutes.js, loaded only when the laws are downloaded) uses the same parts.
  const CORE = {
    $, NE, esc, trunc, toast, nkpRef, nn, aboutLine, showPanel, select, saveHash, goTop, reloadCases, showSet,
    openCase, drawCiteBar, markKeyList, panelStack, FILTERS, openEntity, selCase,
    inPlace: () => { covered = selSeq + 1; },        // the page about to open takes the place of the one showing: no Back step of its own
    actCounts: () => counts((c) => c.acts),
    lawTest: (text) => { const ws = lawWords(ASCII(lawQuery(text))), t = lawTest(ws); return (act) => ws.length > 0 && t(ASCII(act)); },   // is this act the law the text names?
    // reloading the cases replaces these maps, so they are looked up through functions
    caseById: (i) => byId.get(i), caseByDecision: (d) => byDec.get(d), extRef: (d) => extRef.get(d),
    showAll: () => { mode = "all"; $("topn").value = "all"; },
    clusters: () => ({ CL, DRILL, G, FIELD_LABEL, describe, pct, topicActive, topicLabel }),
  };
  if (window.najirKoshTools) TOOLS = window.najirKoshTools({ ...CORE, caseRow, entLink, precRow, counts, casesOfEntity, notGeneric, rankPrecedents, openMentions, decYear, benchNe, benchUnc,
    kindOf, citedBy: (i) => citedBy.get(i) || [], citeCount: (dn) => citeAll.get(dn) || 0, matches, topicActive, topicLabel, goTop, full: () => FULL, unclear }) || {};
  if (window.najirKoshExt) EXT = window.najirKoshExt(CORE) || {};
  if (window.najirKoshBulletins) BUL = window.najirKoshBulletins({ ...CORE, refresh: () => refresh(), refreshIfSearched: () => { if (STACK.length) refresh(); } }) || {};
  if (window.najirKoshStatutes) LAWS = window.najirKoshStatutes(CORE) || {};

  // ------------------------------------------------------------------ the address keeps your place
  // The part after # holds the search, filters, view and what the panel shows, so a refresh, a bookmark or a
  // link you send yourself opens the same place. It is updated in place (no extra Back steps).
  function stateHash() {
    const p = new URLSearchParams();
    syncStack();
    // stacked topics, in order: q=<search> and t=<filter>:<value> (a cluster or other picked set isn't kept)
    // (an "or" topic: q= its first words, or= each other; "=" before words searched as typed)
    for (const pl of STACK) {
      if (pl.kind === "q") (pl.alts || [pl]).forEach((a, i) => p.append(i ? "or" : "q", (a.asTyped ? "=" : "") + a.q));
      else if (pl.kind === "f") p.append("t", pl.k + ":" + pl.v);
    }
    const lastQ = [...STACK].reverse().find((pl) => pl.kind === "q");
    if (lastQ) {
      if ($("q-principles").checked) p.set("scope", "p");
      if (searchDrop.q === lastQ.q && searchDrop.set.size) p.set("drop", [...searchDrop.set].join("|"));
    }
    for (const [k, f] of Object.entries(FILTERS)) if ($(f.el).value) p.set(k, $(f.el).value);
    if ($("f-prov").value) p.set("prov", $("f-prov").value);
    if ($("f-from").value) p.set("from", $("f-from").value);
    if ($("f-to").value) p.set("to", $("f-to").value);
    if (recentOn()) p.set("sort", "recent");
    else if (TOOLS.order && TOOLS.order()) p.set("sort", TOOLS.order());
    if ($("topn").value !== "15") p.set("n", $("topn").value);
    if (mode === "focus" && focus) p.set("focus", focus.type + ":" + focus.key);
    if (mentionsSel && mentionsSel.id === selected) { p.set("case", mentionsSel.cid); p.set("cites", mentionsSel.type + ":" + mentionsSel.v); }
    else if (typeof selected === "number") p.set("case", selected);
    else if (typeof selected === "string" && selected.startsWith("x:")) p.set("ext", selected.slice(2));
    else if (typeof selected === "string" && selected.startsWith("e:")) p.set("ent", selected.slice(2));
    else if (panelPage && TOOLS.pageHash && TOOLS.pageHash(panelPage, p)) { /* done */ }
    else if (panelPage && EXT.pageHash) EXT.pageHash(panelPage, p);
    return p.toString();
  }
  const PAGE_KEYS = new Set(["case", "cites", "ext", "ent", "page", "tab", "folder", "law", "wide", "section", "parts", "all", "judges", "only"]);
  const pagePart = (h) => new URLSearchParams([...new URLSearchParams(h)].filter(([k]) => PAGE_KEYS.has(k))).toString();   // what the panel shows
  const hashUrl = (h) => location.pathname + location.search + (h ? "#" + h : "");
  function saveHash() {
    if (restoring) return;
    clearTimeout(saveHash.t);
    saveHash.t = setTimeout(saveNow, 150);
  }
  function flushHash() { if (saveHash.t) saveNow(); }
  function saveNow() {
    clearTimeout(saveHash.t); saveHash.t = 0;
    if (restoring) return;
    const h = stateHash(), was = searchPart(location.hash.slice(1));
    // a different search is a step of its own, so the browser's Back (and Undo) returns to the one before; so is a
    // page of the panel (showPanel, or here when it is still loading). Anything else only updates the address
    const zero = navKinds[navKinds.length - 1] === "z" && !nothing;       // (the entry of a search that found nothing: this one takes its place)
    if ((was || zero) && was !== searchPart(h)) {
      navKinds.length = 0; window.history[zero ? "replaceState" : "pushState"](navState(), "", hashUrl(h)); covered = selSeq; return;
    }
    if (covered !== selSeq && shownSeq !== selSeq && pagePart(h) && pagePart(h) !== pagePart(location.hash.slice(1))) { navPush("p"); covered = selSeq; }
    if (hashUrl(h) !== hashUrl(location.hash.slice(1))) window.history.replaceState(navState(), "", hashUrl(h));
  }
  // an address typed or pasted into this tab: go there
  // (Back between our own views changes the address too; then the view already matches it and nothing more happens)
  const sameParams = (a, b) => { const s = (x) => [...new URLSearchParams(x)].map((kv) => kv.join("=")).sort().join("&"); return s(a) === s(b); };
  window.addEventListener("hashchange", () => setTimeout(() => {
    if (fullReady && !pageOnWay && location.hash.length > 1 && !sameParams(location.hash.slice(1), stateHash())) restoreHash();
  }, 60));
  function setSelect(sel, v) {
    sel.value = v;
    if (sel.value !== v) { sel.insertAdjacentHTML("beforeend", `<option value="${esc(v)}">${esc(v)}</option>`); sel.value = v; }
  }
  // the ⌖ at the start of the trail: back to the default map page (/search with nothing picked), in place
  function startOver() {
    window.history.replaceState(window.history.state, "", location.pathname);
    restoreHash();
  }
  let restoreOn = false, restoreAgain = false;      // Back or another address while one is still being opened: that one next
  async function restoreHash() {
    if (restoreOn) { restoreAgain = true; return; }
    restoreOn = true;
    do { restoreAgain = false; await restoreOnce(); } while (restoreAgain);
    restoreOn = false;
    saveHash();
  }
  async function restoreOnce() {
    const p = new URLSearchParams(location.hash.slice(1));
    restoring = true;
    clearTimeout(saveHash.t);    // a pending update of the address must not overwrite the one being opened
    try {
      // start from a clean slate, then apply what the address says
      for (const [k, f] of Object.entries(FILTERS)) { if (p.get(k)) setSelect($(f.el), p.get(k)); else $(f.el).value = ""; }
      $("f-prov").value = p.get("prov") || ""; $("f-from").value = p.get("from") || ""; $("f-to").value = p.get("to") || "";
      $("topn").value = p.get("n") || "15"; mode = p.get("n") === "all" ? "all" : "top"; focus = null; history.length = 0;
      if (clFocus && clFocus.rootPicked) { G.picked = new Set(clFocus.rootPicked); syncFactorBoxes(); saveGravity(); }   // out of any cluster
      clFocus = null; DRILL.length = 0;
      searchIds = null; searchTerms = []; searchLabel = ""; $("q").value = "";
      if (!p.get("case") && !p.get("ext") && !p.get("ent") && !p.get("page") && !$("panel").classList.contains("hidden")) $("close").click();
      $("q-principles").checked = p.get("scope") === "p"; $("byrecent").checked = p.get("sort") === "recent";
      if (TOOLS.setOrder) TOOLS.setOrder(p.get("sort") === "recent" ? "" : p.get("sort"));
      STACK = []; combineStack();
      const qs = p.getAll("q").filter(Boolean), anyMode = p.get("match") === "any";   // (older addresses: match=any)
      let searched = false;
      for (const [k, v] of [...p].filter(([k, v]) => (k === "q" || k === "or" || k === "t") && v)) {   // in their saved order
        if (k === "t") { const i = v.indexOf(":"); if (i > 0) { const s = stateNow(); addPill(s, { kind: "f", k: v.slice(0, i), v: v.slice(i + 1), label: `${(FILTERS[v.slice(0, i)] || {}).label}: ${trunc(v.slice(i + 1).split(" / ")[0], 30)}`, ids: new Set(CASES.filter((c) => FILTERS[v.slice(0, i)] && [].concat(FILTERS[v.slice(0, i)].get(c) || []).includes(v.slice(i + 1))).map((c) => c.id)), terms: [] }, "and"); setState(s); } continue; }
        $("q").value = v;
        if (p.get("drop") && v === qs[qs.length - 1]) searchDrop = { q: v.replace(/^=/, "").trim(), set: new Set(p.get("drop").split("|").filter(Boolean)) };
        await doSearch({ how: k === "or" || (anyMode && searched) ? "or" : "and" }); searched = true;
        if (restoreAgain) return;
      }
      if (!searched) $("searchinfo").textContent = "";
      if (!qs.length || STACK.length) endNothing();
      refresh();                 // once more with every pill in place (a picked topic may come after the last search)
      const pair = (v) => { const i = (v || "").indexOf(":"); return i < 0 ? [v, ""] : [v.slice(0, i), v.slice(i + 1)]; };
      if (p.get("focus")) {
        const [t, k] = pair(p.get("focus"));
        if ((t === "case" && byId.has(+k)) || (t === "ext" && +k)) enterFocus(t, +k);
        else if (ENT[t] && k) enterFocus(t, k);
      }
      if (p.get("case") && byId.has(+p.get("case")) && p.get("cites")) { const [t, v] = pair(p.get("cites")); if ((t === "act" || t === "prov") && v) openMentions(+p.get("case"), t, v); else openCase(+p.get("case")); }
      else if (p.get("case") && byId.has(+p.get("case"))) openCase(+p.get("case"));
      else if (p.get("ext") && +p.get("ext")) openExt(+p.get("ext"));
      else if (p.get("ent")) { const [t, v] = pair(p.get("ent")); if (ENT[t] && v) openEntity(t, v); }
      else if (p.get("page") && TOOLS.restorePage && await TOOLS.restorePage(p)) { /* done */ }
      else if (p.get("page") && EXT.restorePage) await EXT.restorePage(p);
    } catch (e) { refresh(); }
    finally { restoring = false; }
  }

  // ------------------------------------------------------------------ first-run guide
  // Shown once, the first time the app is opened in this browser; Skip (or Esc) ends it for good.
  // The "Guided tour" link at the bottom of the sidebar plays it again.
  const TOUR = [
    { el: "#q", title: "Search any way you like", text: "Type a topic, a section, a judge, a year or a decision number (नि.नं.), or all in one line: “rape by justice sapana malla after 2075”. Nepali, romanized Nepali and English all work. Every part of your search shows under the box, each with × to remove it; a new search asks whether to replace the topic, narrow or widen." },
    { el: "#keybox", title: "The key precedents", text: "The decisions your topic relies on most, ranked by how often they are cited. Click one to read its parties, ratio decidendi, judges, laws and citations." },
    { el: "#graphwrap", title: "The map", text: "Each circle is a judgement and the red arrows are citations. Hover for a summary, click to open a case, double-click to see it with everything around it." },
    // the details panel on the right: if no case is open yet, the guide opens the first key precedent to show it
    { el: "#panel", title: "A case's details", tab: "sum", text: "Opening a case shows its parties, bench and judges, the principle it decided (ratio decidendi), the laws it cites and where, and which judgements it cites and is cited by. Read full judgement opens the whole text, exactly as nkp.gov.np publishes it, on a page of its own." },
    { el: "#gravbox", title: "Group by · समूह", text: "Searches start as one map. Group by gathers the cases by judge, act, section, institution, principle or year, so patterns stand out; tick one or more. Clear puts them back." },
    { el: "#morebtn", title: "Your place is kept", text: "The address bar holds your search and the case you have open, so a refresh, a bookmark or Back brings you to the same place. This ⋯ menu has the Manual, and plays this guide again." },
  ];
  if (EXT.tourStep) TOUR.splice(TOUR.length - 1, 0, EXT.tourStep);
  if (EXT.tourSteps) TOUR.splice(TOUR.length - 1, 0, ...EXT.tourSteps);
  if (LAWS.tourSteps) TOUR.splice(TOUR.length - 1, 0, ...LAWS.tourSteps);
  // the dictionary loads after this file; its step is dropped when the page has no dictionary (no data, or switched off)
  TOUR.splice(TOUR.length - 1, 0, { el: "#dict-open", title: "Legal dictionary · कानूनी शब्दकोश", text: "Select any word in a judgement and press the शब्दकोश chip, or press D (or this श button), to look it up in the Law Commission's legal dictionary, shown exactly as printed." });
  // a step with `tab` shows the details panel on that tab (Summary, Laws, …), opening the first key precedent if no case is open
  function tourOpenCase(tab, tries = 12) {
    if (tries === 12 && $("panel").classList.contains("hidden")) {
      const li = [...$("keylist").children].find((x) => x.dataset.key && !x.dataset.key.startsWith("x:"));
      if (li) { li.click(); setTimeout(() => { if ($("tour")) tourOpenCase(tab, tries - 1); }, 150); return; }
    }
    const t = $("detail").querySelector(`.tab[data-tab="${tab}"]`);      // the case may still be loading
    if (t) {
      if (!t.classList.contains("on")) t.click();
      if (tab === "sum") $("panel").scrollTo?.({ top: 0, behavior: "instant" });
      else t.scrollIntoView({ block: "start", behavior: "instant" });      // the tab's list just below the spotlight
      tourPlace();
    }
    else if (tries > 0) setTimeout(() => { if ($("tour")) tourOpenCase(tab, tries - 1); }, 150);
  }
  const TOUR_KEY = "nkp-tour";
  let tourAt = -1;
  function tourKeys(e) {
    if (tourAt < 0) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); endTour(); }
    else if (e.key === "ArrowRight" || e.key === "Enter") { e.preventDefault(); e.stopImmediatePropagation(); tourStep(tourAt + 1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); e.stopImmediatePropagation(); tourStep(tourAt - 1); }
  }
  function startTour() {
    if ($("tour")) return;
    if ($("mtour")) $("mtour").remove();
    // a feature this page doesn't have (e.g. no dictionary on this plan) gets no step
    for (let i = TOUR.length - 1; i >= 0; i--) if (!document.querySelector(TOUR[i].el)) TOUR.splice(i, 1);
    document.body.insertAdjacentHTML("beforeend", `<div id="tour"><div class="tour-spot"></div>
      <div class="tour-card" role="dialog" aria-modal="true" aria-labelledby="tour-title"></div></div>`);
    document.addEventListener("keydown", tourKeys, true);
    window.addEventListener("resize", tourPlace);
    document.addEventListener("najirkosh:searched", () => setTimeout(tourPlace, 120));   // results move the sidebar's items
    tourStep(0);
  }
  function tourStep(i) {
    if (i >= TOUR.length) { endTour(); return; }
    tourAt = Math.max(0, i);
    const s = TOUR[tourAt], last = tourAt === TOUR.length - 1;
    try { phoneTourView(s); if (s.before) s.before(); else if (s.tab) tourOpenCase(s.tab); } catch (e) { /* the step still shows, centred */ }
    const card = $("tour").querySelector(".tour-card");
    card.innerHTML = `<div class="tour-n">${tourAt + 1} of ${TOUR.length} · Welcome to NajirKosh</div>
      <h3 id="tour-title">${esc(s.title)}</h3><p>${esc(s.text)}</p>
      <div class="tour-btns"><button class="linkbtn tour-skip">${last ? "" : "Skip the guide"}</button>
        <span>${tourAt ? `<button class="btn small tour-back">Back</button>` : ""}<button class="btn small primary tour-next">${last ? "Start exploring" : "Next"}</button></span></div>`;
    card.querySelector(".tour-next").onclick = () => tourStep(tourAt + 1);
    const b = card.querySelector(".tour-back"); if (b) b.onclick = () => tourStep(tourAt - 1);
    const k = card.querySelector(".tour-skip"); if (k && !last) k.onclick = endTour; else if (k) k.remove();
    tourPlace();
    if (s.before || s.tab || isPhone()) { const at = tourAt; for (const ms of [300, 900]) setTimeout(() => { if (tourAt === at) tourPlace(); }, ms); }   // the panel slides in
    card.querySelector(".tour-next").focus({ preventScroll: true });
  }
  function tourPlace() {
    if (tourAt < 0 || !$("tour")) return;
    const st = TOUR[tourAt], t = (st.spot && document.querySelector(st.spot)) || document.querySelector(st.el), spot = $("tour").querySelector(".tour-spot"), card = $("tour").querySelector(".tour-card");
    if (t && t.closest("#sidebar")) {
      // sidebar items: scroll them into the open part of the sidebar (below its sticky masthead)
      const sb = $("sidebar"), top = sb.querySelector(".masthead").offsetHeight + 12, rr = t.getBoundingClientRect();
      // (instant: the sidebar scrolls smoothly, and the spotlight must be measured where the item ends up)
      if (t.id === "q" || t.closest(".masthead")) sb.scrollTo({ top: 0, behavior: "instant" });
      else if (rr.top < top || rr.bottom > window.innerHeight - 12) sb.scrollTo({ top: sb.scrollTop + rr.top - top, behavior: "instant" });
    }
    const r = t && t.getBoundingClientRect();
    const W = window.innerWidth, H = window.innerHeight, cw = Math.min(360, W - 32), ch = card.offsetHeight || 200;
    card.style.width = cw + "px";
    if (!r || !r.width) { spot.style.display = "none"; card.style.left = (W - cw) / 2 + "px"; card.style.top = (H - ch) / 2 + "px"; return; }
    const pad = 6, big = r.width > W * 0.4 && r.height > H * 0.4 && !t.closest("#panel");   // the graph: spotlight its middle, not the whole screen
    const box = big ? { left: r.left + 24, top: r.top + 70, width: r.width - 48, height: r.height - 140 } : { left: r.left - pad, top: r.top - pad, width: r.width + 2 * pad, height: r.height + 2 * pad };
    Object.assign(spot.style, { display: "block", left: box.left + "px", top: box.top + "px", width: box.width + "px", height: box.height + "px" });
    let x, y;
    if (isPhone()) { x = (W - cw) / 2; y = box.top + box.height / 2 > H / 2 || big ? 12 : H - ch - 12 - 48; }   // phones: above or below the spotlight, never on it
    else if (big) { x = box.left + (box.width - cw) / 2; y = box.top + (box.height - ch) / 2; }
    else if (box.left + box.width + 16 + cw < W) { x = box.left + box.width + 16; y = box.top; }
    else if (box.left - 16 - cw > 0) { x = box.left - 16 - cw; y = box.top; }
    else { x = box.left; y = box.top + box.height + 12; }
    card.style.left = Math.max(12, Math.min(W - cw - 12, x)) + "px";
    card.style.top = Math.max(12, Math.min(H - ch - 12, y)) + "px";
  }
  function endTour() {
    localStorage.setItem(TOUR_KEY, "done");
    tourAt = -1;
    document.removeEventListener("keydown", tourKeys, true);
    window.removeEventListener("resize", tourPlace);
    if ($("tour")) $("tour").remove();
    if (topicActive() && mode !== "focus" && !G.picked.size) groupTip();   // the tip waited for the tour to finish
  }
  $("tourbtn").onclick = () => { closeMore(); if (!sidebarShown()) toggleSidebar(); startTour(); };
  // a phone arriving with a search or a saved place came to look something up: no tour over the answer, only a small
  // offer of it at the bottom (× hides it for good, like finishing the tour)
  function phoneTourOffer() {
    if ($("mtour")) return;
    document.body.insertAdjacentHTML("beforeend", `<div id="mtour" role="note"><button class="linkbtn" id="mtour-go">New here? Take the 1-minute guide</button><button id="mtour-x" aria-label="Hide this">×</button></div>`);
    $("mtour-go").onclick = () => { $("mtour").remove(); startTour(); };
    $("mtour-x").onclick = () => { $("mtour").remove(); localStorage.setItem(TOUR_KEY, "done"); };
  }
  if (!localStorage.getItem(TOUR_KEY) && !fromHome) setTimeout(() => {
    if (localStorage.getItem(TOUR_KEY)) return;
    if (PHONE0 && ARRIVING) { phoneTourOffer(); return; }
    if (!sidebarShown()) toggleSidebar(); startTour();
  }, 1200);
})();
