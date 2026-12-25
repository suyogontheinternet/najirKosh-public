/* NajirKosh — the search box's shared parts, used by both the search page (app.js) and the welcome page (home.js),
   so a query typed on either page is read the same way and gets the same suggestions:
     NKSuggest.parseYears(q, bounds)  the decision-year part of a query ("2079", "2060-2070", "since 2075", …)
     NKSuggest.thisYear()             the running BS year
     NKSuggest.yrLabel(from, to)      "Decided 2079" and the like
     NKSuggest.chipsHTML(r, raw, o)   the suggestion chips for an /api/suggest answer
   Each chip carries data-t (what it is) and data-v (its value); each page decides what a click does. */
(() => {
  const NE = (s) => String(s ?? "").replace(/[0-9]/g, (d) => "०१२३४५६७८९"[d]);
  const ASCII = (s) => String(s ?? "").replace(/[०-९]/g, (d) => "०१२३४५६७८९".indexOf(d));
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // a ruling that a later full or larger bench overruled or disagreed with says so beside its number (nkp/laterbench.py)
  const laterMark = (dn) => { const m = (window.NK_LATER || {})[dn]; return m ? `<span class="lbm lbm-${m.s}" title="${esc(NE(m.t))}">${esc(m.w)}</span>` : ""; };
  // a ruling whose headnote names a law since replaced: a grey mark, unlike the red one (nkp/oldlaws.py)
  const oldMark = (dn) => { const o = window.NK_OLD, m = o && o.t[o.of[dn]]; return m ? `<span class="lbm lbm-old" title="${esc(NE(m[1]))}">${esc(m[0])}</span>` : ""; };
  const nn = (dn, cls = "") => (dn ? `<span class="nn ${cls}">नि.नं. ${NE(dn)}</span>${laterMark(dn)}${oldMark(dn)}` : "");
  const trunc = (s, n) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s || "");

  // ---- decision-year filter (BS): "2079", "२०७९", "2060-2070", "२०६०–२०७०", "2060 to 2070", "२०६० देखि २०७० सम्म",
  // "since 2075", "before 2070", "year 2079 बलात्कार". A bare 4-digit number is read as a year only when it lies inside
  // `bounds` ({min, max} decision years of the data; null when not known yet) or is as late as the running year.
  const YW = "(?:year|years|yr|decided(?:\\s+in)?|in|साल|वर्ष|सन्|फैसला\\s*मिति)";
  const cut = (s, m) => (s.slice(0, m.index) + " " + s.slice(m.index + m[0].length)).replace(/\s+/g, " ").trim();
  // the running BS year, by Nepal's clock (the year turns around 14 April)
  function thisYear() {
    const d = new Date(Date.now() + 345 * 60000), m = d.getUTCMonth();      // UTC+5:45
    return d.getUTCFullYear() + (m > 3 || (m === 3 && d.getUTCDate() >= 14) ? 57 : 56);
  }
  function parseYears(q, b) {
    const s = ASCII(q).replace(/\s+/g, " ").trim();
    const ok = (y) => y >= 1990 && y <= 2100;
    let m = s.match(new RegExp(`(?:(?:^|\\s)(?:${YW}\\s*|from\\s+|between\\s+))?(?<![0-9/.])(\\d{4})\\s*(?:-|–|—|~|to|till|until|through|and|देखि|बाट)\\s*(?:साल\\s*)?(\\d{4})(?:\\s*(?:सम्म|samma))?(?=\\s|$)`, "i"));
    // ("and" only after "between": "2060 and 2070" alone is too loose)
    if (m && !(ok(+m[1]) && ok(+m[2]) && (!/\band\b/i.test(m[0]) || /between/i.test(m[0])))) m = null;
    if (m) { const [a, z] = [+m[1], +m[2]].sort((x, y) => x - y); return { from: a, to: z, rest: cut(s, m) }; }
    m = s.match(new RegExp(`(?:^|\\s)(?:since|after|from|onwards?\\s+from)\\s+(\\d{4})(?=\\s|$)|(?:^|\\s)(\\d{4})\\s*(?:देखि|बाट|onwards?|and\\s+later|\\+)(?=\\s|$)`, "i"));
    if (m && ok(+(m[1] || m[2]))) { const y = +(m[1] || m[2]); return { from: /after/i.test(m[0]) ? y + 1 : y, to: null, rest: cut(s, m) }; }
    m = s.match(new RegExp(`(?:^|\\s)(?:before|until|till|up\\s+to|upto)\\s+(\\d{4})(?=\\s|$)|(?:^|\\s)(\\d{4})\\s*(?:सम्म|samma|and\\s+earlier)(?=\\s|$)`, "i"));
    if (m && ok(+(m[1] || m[2]))) { const y = +(m[1] || m[2]); return { from: null, to: /before/i.test(m[0]) ? y - 1 : y, rest: cut(s, m) }; }
    m = s.match(new RegExp(`(?:^|\\s)${YW}\\s*(\\d{4})(?:\\s*(?:साल|को))?(?=\\s|$)`, "i"));
    if (m && ok(+m[1])) return { from: +m[1], to: +m[1], rest: cut(s, m) };
    m = s.match(/^(\d{4})\s*(?:साल|को\s*साल)?$/);
    if (m && b && +m[1] >= b.min && +m[1] <= Math.max(b.max, thisYear())) return { from: +m[1], to: +m[1], rest: "", bare: true };
    return null;
  }
  const isYearOnly = (v) => /^\d{4}$/.test(ASCII(v).trim());
  function yrLabel(f, t) {
    f = f ? String(f) : ""; t = t ? String(t) : "";
    if (!f && !t) return "";
    if (!(isYearOnly(f || "0000") && isYearOnly(t || "0000"))) return `Date: ${NE(f || "…")}–${NE(t || "…")}`;
    if (f && t) return f === t ? `Decided ${NE(f)}` : `Decided ${NE(f)}–${NE(t)}`;
    return f ? `Decided ${NE(f)} onward` : `Decided up to ${NE(t)}`;
  }

  // ---- the chips for one /api/suggest answer. raw: the box's text as typed; o.yr: parseYears(raw) (or null);
  // o.fetchButton: the premium "fetch from NKP" is on
  const LAB = { judge: "Judge", act: "Act", inst: "Institution", cat: "Topic", tag: "About" };
  function chipsHTML(r, raw, o = {}) {
    if (r.casenum) return caseNoChips(r.casenum);
    const x = r.exact, yr = o.yr || null, ent = yr ? "" : " <small>↵</small>";
    const yrChip = !yr ? "" : `<span class="chip exact" data-t="year" data-v="${esc(raw)}" title="Enter applies it; combines with your topics">Year filter: ${esc(yrLabel(yr.from, yr.to))}${yr.rest ? ` + “${esc(trunc(yr.rest, 24))}”` : ""} <small>↵</small></span>`;
    const exact = !x ? "" : x.type === "case"
      ? `<span class="chip exact" data-t="case" data-v="${x.id}" title="${yr ? "Open this case" : "Enter opens it"}">${nn(x.decision_no)} ${esc(trunc(x.subject, 30))}${ent}</span>`
      : `<span class="chip exact" data-t="ext" data-v="${x.decision_no}" title="${yr ? "Open this number" : "Enter opens it"}">${nn(x.decision_no)} ${x.cited ? `cited by ${NE(x.cited)} · not downloaded` : `not in the database${o.fetchButton ? " · fetch from NKP" : ""}`}${ent}</span>`;
    const issue = r.issue ? `<span class="chip exact" data-t="issue" data-v="${r.issue.year}|${r.issue.issue || ""}">ने.का.प. ${NE(r.issue.year)}${r.issue.issue ? ", अङ्क " + NE(r.issue.issue) : ""} <small>${NE(r.issue.n)} case(s) ↵</small></span>` : "";
    // cases by a party's name: the name that matched, then the case
    const parties = (r.parties || []).map((p) => `<span class="chip party" data-t="case" data-v="${p.id}" title="${esc(p.party_line)} · ${esc(p.subject)}"><i>Party</i>${esc(trunc(p.party, 30))} ${nn(p.decision_no)} <small>${esc(trunc(p.subject, 18))}</small></span>`).join("") +
      (r.parties_total > (r.parties || []).length ? `<span class="chip party" data-t="partyall" data-v="${esc(raw)}" title="Search: every case with a matching party first">all ${NE(r.parties_total)} cases with this party →</span>` : "");
    // people named in the judgements ("bishweshwor pra" -> विश्वेश्वरप्रसाद कोइराला): click searches the name
    const ppl = x ? [] : (r.people || []);
    const people = ppl.map((p) => `<span class="chip person" data-t="dev" data-v="${esc(p.v)}" title="Search the judgements that name ${esc(p.v)}"><i>Person</i>${esc(p.v)} <small>${p.n ? NE(p.n) + " judgements" : "↵"}</small></span>`).join("");
    const dev = r.dev && !x && !ppl.length ? `<span class="chip exact" data-t="dev" data-v="${esc(r.dev)}" title="Your romanized words in Nepali: Enter searches this"><i>नेपाली</i>${esc(r.dev)} <small>↵</small></span>` : "";
    return yrChip + exact + issue + people + dev + parties + (r.cases || []).map((c) => `<span class="chip" data-t="case" data-v="${c.id}">${nn(c.decision_no)} ${esc(trunc(c.subject, 26))}</span>`).join("") +
      (r.entities || []).map((e) => `<span class="chip" data-t="${e.type}" data-v="${esc(e.v)}"><i>${LAB[e.type] || e.type}</i>${esc(trunc(e.v, 40))} <small>${e.n}</small>${e.r ? `<small class="rom">${esc(trunc(e.r, 40))}</small>` : ""}</span>`).join("");
  }
  // दर्ता नं. / मुद्दा नं. / रिट नं. / र.नं. ("074-CI-0252", "सम्वत् २०५० सालको रिट नं. ३१८९", "र.नं. १९१५"): could this line
  // be one? Only a first look, the server decides (/api/casenum, nkp/casenum.py)
  const looksCaseNo = (raw) => {
    const s = ASCII(raw).trim();
    return s.length <= 70 && /\d/.test(s) && (/न(?:ं|ँ|म्|\s*[.:]?\s*\d)/.test(s) || /(?:^|[^a-z])(?:no|num|nam|number|n)(?![a-z])/i.test(s) ||
      /(?:^|[\d\s(/_.-])(?:c[rif]|w[ohfsc]|n[f]|r[bcfe]|df|ms|fn|ap)[\s(/_.-]*\d/i.test(s) || /\d\s*[-–—(/]?\s*[\u0900-\u0963.]{1,9}\s*[-–—(/]\s*\d/.test(s));
  };
  // the judgements found for one, each with the number as its page writes it; own: it is the judgement's own number
  const caseNoChips = (cn) => (cn.rows || []).slice(0, 6).map((r) => `<span class="chip" data-t="case" data-v="${r.id}" title="${esc((r.own ? "" : "Mentioned in the text: ") + r.before + r.as + r.after)}"><i>${r.own ? "Case no." : "Mentions"}</i>${esc(trunc(r.as, 44))} <small>${r.decision_no ? "नि.नं. " + NE(r.decision_no) + " · " : ""}${esc(trunc(r.subject, 24))}</small></span>`).join("") +
    (cn.own + cn.men > 6 ? `<span class="chip" data-t="dev" data-v="${esc(cn.q)}" title="Search: every judgement with this number">all ${NE(cn.own + cn.men)} →</span>` : "");

  // what is sent to /api/suggest for the box's text (Devanagari digits as ASCII, lower case); "" when too short to ask
  const suggestQuery = (raw) => { const q = ASCII(String(raw || "").trim()).toLowerCase(); return q.length < 2 ? "" : q; };

  window.NKSuggest = { parseYears, thisYear, yrLabel, chipsHTML, suggestQuery, looksCaseNo };
})();
