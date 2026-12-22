/* NajirKosh — the welcome page: suggestions, English/नेपाली, and the hand-off to the
   map (the search box glides into the map's search bar where the browser supports view transitions). */
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  const DIG = "०१२३४५६७८९";
  const ne = (x) => String(x).replace(/\d/g, (d) => DIG[d]);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ------------------------------------------------------------------ English / नेपाली
  const T = {
    en: {
      nav_search: "Search", nav_pricing: "Pricing", nav_signin: "Sign in", eyebrow: "Nepal Kanoon Patrika · Supreme Court of Nepal",
      h1: "Find Supreme Court precedents.", go: "Search", hint: "Nepali, romanized Nepali, English, or a number (नि.नं., दर्ता नं., र.नं.).",
      try: "Try one of these", explore: "Worth exploring", how: "How it helps",
      s1h: "Search your way", s1p: "Type a topic, a section, a judge or a नि.नं. in Nepali, romanized Nepali or English. All find the same judgements.",
      s2h: "See what the court relies on", s2p: "The map puts the most-cited precedents for your topic first, with the citations between them drawn as lines.",
      s3h: "Read the judgement itself", s3p: "Open any case for its parties, judges, the laws it cites and where, and the full text exactly as published.",
      trust: "Every word as published on nkp.gov.np.", judgements: "judgements", years: "NKP editions", updated: "last updated",
      plans: "Plans", allplans: "All plans and prices →", vat: "Prices in Nepali rupees, VAT included. Searching is always free.",
      about: "About", manual: "Manual", terms: "Terms", privacy: "Privacy", refunds: "Refunds", contact: "Contact", nav_account: "Account", nav_admin: "Admin", source: "Source: nkp.gov.np ↗",
      note: "A research tool, not legal advice",
      row_family: "Family and property", row_crime: "Crime", row_rights: "Rights and the State", row_business: "Business and compensation", row_direct: "Go straight to",
      k_most_cited: "Most-cited precedent", k_new: "New from NKP", k_bench: "Landmark bench", k_week: "Landmark of the week",
      cited: (n) => `cited by ${n} judgements`, newcount: (n, m) => `${n} decisions in ${m}`, benchcount: (n) => `${n} full and special bench decisions`,
      free: "Free", student: "Student", pro: "Pro", month: "/ month", start: "Start free", choose: "Choose",
      f_free: ["Search and the map", "Full texts as published", "Save 20 cases", "Reading progress, outline and resume"], f_student: ["Unlimited saved cases", "Export to Word and Excel", "Needs a student ID"],
      f_pro: ["Everything in Student", "Cluster tables as spreadsheets", "New Pro tools first"],
      soon: "Coming soon", f_laws: "Statute text and legal dictionary", vat_soon: "Student and Pro are coming soon. Searching is always free.",
    },
    ne: {
      nav_search: "खोज", nav_pricing: "मूल्य", nav_signin: "साइन इन", eyebrow: "नेपाल कानून पत्रिका · सर्वोच्च अदालत, नेपाल",
      h1: "सर्वोच्च अदालतका नजिर खोज्नुहोस्।", go: "खोज्नुहोस्", hint: "नेपाली, रोमन नेपाली, अंग्रेजी वा नम्बर (नि.नं., दर्ता नं., र.नं.)।",
      try: "यीमध्ये एउटा खोजेर हेर्नुहोस्", explore: "हेर्न लायक", how: "यसले कसरी मद्दत गर्छ",
      s1h: "आफ्नै तरिकाले खोज्नुहोस्", s1p: "विषय, दफा, न्यायाधीश वा नि.नं. नेपाली, रोमन वा अंग्रेजीमा लेख्नुहोस्। सबैले उही फैसला भेट्टाउँछन्।",
      s2h: "अदालत केमा भर पर्छ, हेर्नुहोस्", s2p: "नक्साले तपाईंको विषयका सबैभन्दा बढी उद्धृत नजिर अगाडि राख्छ, र तिनबीचका उद्धरण रेखाले देखाउँछ।",
      s3h: "फैसला आफैं पढ्नुहोस्", s3p: "कुनै पनि मुद्दा खोलेर पक्ष, न्यायाधीश, उद्धृत कानून र कहाँ उद्धृत भयो, र प्रकाशित पूर्ण पाठ हेर्नुहोस्।",
      trust: "nkp.gov.np मा प्रकाशित भए जस्तै, शब्दशः।", judgements: "फैसला", years: "ने.का.प. वर्ष", updated: "पछिल्लो अद्यावधिक",
      plans: "योजना", allplans: "सबै योजना र मूल्य →", vat: "मूल्य नेपाली रुपैयाँमा, मू.अ.क. सहित। खोज सधैं निःशुल्क।",
      about: "बारेमा", manual: "सहायता", terms: "सर्तहरू", privacy: "गोपनीयता", refunds: "फिर्ता", contact: "सम्पर्क", nav_account: "खाता", nav_admin: "एडमिन", source: "स्रोत: nkp.gov.np ↗",
      note: "अनुसन्धानको साधन, कानूनी सल्लाह होइन",
      row_family: "परिवार र सम्पत्ति", row_crime: "फौजदारी", row_rights: "हक र राज्य", row_business: "व्यापार र क्षतिपूर्ति", row_direct: "सिधै जानुहोस्",
      k_most_cited: "सबैभन्दा बढी उद्धृत नजिर", k_new: "ने.का.प.मा नयाँ", k_bench: "पूर्ण/विशेष इजलास", k_week: "यस हप्ताको नजिर",
      cited: (n) => `${ne(n)} फैसलामा उद्धृत`, newcount: (n, m) => `${m} मा ${ne(n)} निर्णय`, benchcount: (n) => `${ne(n)} पूर्ण र विशेष इजलासका निर्णय`,
      free: "निःशुल्क", student: "विद्यार्थी", pro: "प्रो", month: "/ महिना", start: "निःशुल्क सुरु गर्नुहोस्", choose: "छान्नुहोस्",
      f_free: ["खोज र नक्सा", "प्रकाशित पूर्ण पाठ", "२० मुद्दा सुरक्षित", "पढाइको प्रगति, विषयसूची र पढेको ठाउँबाट सुरु"], f_student: ["असीमित सुरक्षित मुद्दा", "Word र Excel मा निर्यात", "विद्यार्थी परिचयपत्र चाहिन्छ"],
      f_pro: ["विद्यार्थी योजनाका सबै", "क्लस्टर तालिका स्प्रेडसिटमा", "नयाँ प्रो सुविधा पहिले"],
      soon: "छिट्टै आउँदै", f_laws: "ऐनको आधिकारिक पाठ र कानूनी शब्दकोश", vat_soon: "विद्यार्थी र प्रो योजना छिट्टै आउँदैछन्। खोज सधैं निःशुल्क।",
    },
  };
  let lang = localStorage.getItem("najirkosh-lang") === "en" ? "en" : "ne";   // Nepali unless English was picked
  const t = (k) => T[lang][k];
  function applyLang() {
    document.documentElement.lang = lang;
    for (const el of document.querySelectorAll("[data-t]")) { const v = t(el.dataset.t); if (typeof v === "string") el.textContent = v; }
    for (const b of document.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", b.dataset.lang === lang);
    if (DATA) render(DATA);
  }
  for (const b of document.querySelectorAll("[data-lang]")) b.onclick = () => { lang = b.dataset.lang; localStorage.setItem("najirkosh-lang", lang); applyLang(); };
  $("themetoggle").onclick = () => {
    const ink = document.documentElement.dataset.theme !== "ink";
    document.documentElement.dataset.theme = ink ? "ink" : "paper";
    localStorage.setItem("nkp-theme", ink ? "ink" : "paper");
  };

  // ------------------------------------------------------------------ into the map, without a jolt
  // Where the browser can carry elements across pages (view transitions), the search box glides into the map's
  // search bar; elsewhere the page fades out first. Either way the map opens on the same query.
  const crossDocVT = "onpagereveal" in window && CSS.supports("view-transition-name: x");
  function go(url) {
    if (crossDocVT || reduced) { location.href = url; return; }
    document.body.classList.add("leaving");
    setTimeout(() => { location.href = url; }, 220);
  }
  const searchURL = (q) => "/search?q=" + encodeURIComponent(q) + "&from=home";
  $("hsearch").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("hq").value.trim();
    go(q ? searchURL(q) : "/search?from=home");        // an empty box simply opens the search page
  });

  // ------------------------------------------------------------------ suggestions while typing
  // The same chips as the search page (static/suggest.js builds both). A picked chip opens the search page and does
  // there exactly what the same chip does when clicked on it; Enter sends the typed words, as on the search page.
  let sugTimer = null, sugSeq = 0;
  $("hq").addEventListener("input", () => {
    clearTimeout(sugTimer);
    const raw = $("hq").value.trim(), q = NKSuggest.suggestQuery(raw);
    if (!q) { sugSeq++; $("hsuggest").innerHTML = ""; return; }
    sugTimer = setTimeout(async () => {
      const seq = ++sugSeq;
      const r = await fetch("/api/suggest?q=" + encodeURIComponent(q)).then((x) => x.json()).catch(() => null);
      if (!r || seq !== sugSeq) return;     // a newer keystroke already asked
      const bounds = DATA && DATA.years && DATA.years[0] ? { min: DATA.years[0], max: DATA.years[1] } : null;
      $("hsuggest").innerHTML = NKSuggest.chipsHTML(r, raw, { yr: NKSuggest.parseYears(raw, bounds) });
      for (const ch of $("hsuggest").children) { ch.tabIndex = 0; ch.setAttribute("role", "link"); }
    }, 160);
  });
  const pickURL = (t, v) => (["partyall", "year", "dev"].includes(t) ? searchURL(v)
    : "/search?pick=" + encodeURIComponent(t) + "&v=" + encodeURIComponent(v) + "&from=home");
  function pick(ch) { go(pickURL(ch.dataset.t, ch.dataset.v)); }
  $("hsuggest").addEventListener("click", (e) => { const ch = e.target.closest(".chip"); if (ch) pick(ch); });
  $("hsuggest").addEventListener("keydown", (e) => { const ch = e.target.closest(".chip"); if (ch && e.key === "Enter") { e.preventDefault(); pick(ch); } });
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-go]");
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    e.preventDefault();
    if (a.dataset.q) $("hq").value = a.dataset.q;       // the query lands in the box first, then travels with it
    go(a.getAttribute("href"));
  });

  // ------------------------------------------------------------------ the placeholder: examples in turn
  let examples = ["जबरजस्ती करणी", "jagga bikri", "natural justice", "नि.नं. 9925", "अंश मुद्दा", "habeas corpus"];
  let ex = 0, exTimer = null;
  function cycle() {
    const box = $("hq");
    if (document.activeElement === box || box.value) return;
    ex = (ex + 1) % examples.length;
    if (reduced) { box.placeholder = examples[ex]; return; }
    box.classList.add("swap");
    setTimeout(() => { box.placeholder = examples[ex]; box.classList.remove("swap"); }, 260);
  }
  $("hq").placeholder = examples[0];
  exTimer = setInterval(cycle, 3200);
  $("hq").addEventListener("focus", () => { clearInterval(exTimer); });
  $("hq").addEventListener("blur", () => { clearInterval(exTimer); exTimer = setInterval(cycle, 3200); });

  // ------------------------------------------------------------------ data
  let DATA = null;
  const fmt = (n) => (lang === "ne" ? ne(Number(n).toLocaleString("en-IN")) : Number(n).toLocaleString("en-IN"));
  function render(d) {
    const s = d.suggestions;
    const tr = $("try");
    for (const x of tr.querySelectorAll(".try-lab, .try-row")) x.remove();
    if (s && s.rows) {
      // one row for each area of law, the same in both page languages, with the number of judgements each search finds
      for (const row of s.rows) {
        const list = row.items || [];
        if (!list.length) continue;
        tr.insertAdjacentHTML("beforeend", `<div class="try-lab">${esc(t("row_" + row.key))}</div><div class="try-row">${list.map((x) => {
          const small = x.note ? esc(x.note) : x.n ? `${esc(fmt(x.n))}<span class="sr"> ${esc(t("judgements"))}</span>` : "";
          return `<a class="sug" data-go="1" data-q="${esc(x.q)}" href="${esc(searchURL(x.q))}"${x.n ? ` title="${esc(fmt(x.n) + " " + t("judgements"))}"` : ""}>${esc(x.show || x.q)}${small ? ` <small>${small}</small>` : ""}</a>`;
        }).join("")}</div>`);
      }
      if ((s.examples || []).length > 3) examples = s.examples;
    }
    tr.hidden = !tr.querySelector(".try-row");        // no examples (yet): no empty heading either
    $("t-count").textContent = fmt(d.count);
    $("t-years").textContent = d.years && d.years[0] ? `${lang === "ne" ? ne(d.years[0]) : d.years[0]}–${lang === "ne" ? ne(d.years[1]) : d.years[1]}` : "";
    $("t-upd").textContent = d.updated ? (lang === "ne" ? ne(d.updated) : d.updated) : "";
    $("t-upd-wrap").classList.toggle("hidden", !d.updated);
    const site = d.site || {};
    if (window.najirKoshContinue && !render.cont) { render.cont = true; window.najirKoshContinue($("continue"), { token: site.token, max: 4 }); savedCases(); }
    for (const el of document.querySelectorAll(".hosted")) el.classList.toggle("hidden", !site.hosted || (el.classList.contains("pricing") && !site.pricing));
    if (site.hosted) {
      if (site.signed_in) { $("signin").classList.add("hidden"); $("acct").classList.remove("hidden"); $("acct").textContent = t("nav_account"); $("acct").title = site.name || ""; $("adminlink").classList.toggle("hidden", !site.admin); }
      const p = site.prices || {};
      const plan = (k, price, feats, cta, href, feat) => `<div class="plan${feat ? " feat" : ""}"><h3>${esc(t(k))}</h3>
        <div class="price">Rs ${fmt(price)} ${price ? `<small>${esc(t("month"))}</small>` : ""}</div>
        <ul>${feats.map((f) => `<li>${esc(f)}</li>`).join("")}</ul><a class="btn${feat ? " primary" : ""}" href="${href}">${esc(cta)}</a></div>`;
      // paid plans not on sale yet (Admin > Settings > Paid plans): shown without a price or a button
      const soon = (k, feats) => `<div class="plan soon-plan"><h3>${esc(t(k))}</h3><div class="price"><span class="soon">${esc(t("soon"))}</span></div>
        <ul>${feats.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>`;
      const freeFeats = site.legal_texts ? [...t("f_free").slice(0, 2), t("f_laws"), ...t("f_free").slice(2)] : t("f_free");
      $("plancards").innerHTML = plan("free", 0, freeFeats, t("start"), site.signed_in ? "/search" : "/signup", !site.sales) +
        (site.sales ? plan("student", (p.student || {})["1m"] || 0, t("f_student"), t("choose"), "/pricing") +
          plan("pro", (p.pro || {})["1m"] || 0, t("f_pro"), t("choose"), "/pricing", true)
          : soon("student", t("f_student")) + soon("pro", t("f_pro")));
      const vat = document.querySelector('#plans [data-t="vat"]');
      if (vat) vat.textContent = t(site.sales ? "vat" : "vat_soon");
    }
  }
  // signed in (or a copy that keeps saved cases): the newest saved cases, how far each has been read, and a link to all of them
  async function savedCases() {
    const box = $("savedcases");
    let d = null;
    try { const r = await fetch("/api/saved-cases?n=5", { credentials: "same-origin" }); if (r.ok) d = await r.json(); } catch (e) { /* none */ }
    if (!d || !d.items || !d.items.length) return;          // free edition, signed out, or nothing saved
    const NUMS = "०१२३४५६७८९", NE = (x) => String(x ?? "").replace(/[0-9]/g, (c) => NUMS[c]);
    box.innerHTML = `<div class="cr-head"><span class="label">Saved cases · सुरक्षित मुद्दा</span>
        <a class="cr-all" href="/search#page=research">See all ${d.total} saved →</a></div>
      <ul class="cr-list">${d.items.map((x) => {
        const mark = x.read && x.read.done ? `<span class="sv-mark done">✓ Read</span>` : x.read && x.read.pct ? `<span class="sv-mark">${x.read.pct}% read</span>` : "";
        const inner = `<span class="cr-t" lang="ne">${esc(NE(x.title || x.ref))}</span><span class="cr-m"><span lang="ne">${esc(x.ref)}</span>${mark}</span>`;
        return `<li>${x.path ? `<a href="${esc(x.path)}">${inner}</a>` : `<a href="/search#page=research">${inner}</a>`}</li>`;
      }).join("")}</ul>`;
    box.classList.remove("hidden");
  }
  const load = (tries = 30) => fetch("/api/home").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { DATA = d; render(d); })
    .catch(() => { if (tries > 0) setTimeout(() => load(tries - 1), 1500); });   // the server may still be starting
  applyLang();
  load();
})();
