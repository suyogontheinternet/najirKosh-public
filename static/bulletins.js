/* Summaries from the Supreme Court Bulletin (nkp/bulletins) beside the map: a list under the key precedents for what is
   searched, a page for each in the side panel, and small open squares on the map (a switch in Graph options hides them).
   They are the court's own short summaries, never counted as judgements. Loaded before app.js, which calls the hooks below. */
window.najirKoshBulletins = (core) => {
  const { $, NE, esc, trunc } = core;
  const ON = "nkp-bulletins", ROWS = 40, MAP_CAP = 20;
  let last = null, linked = [], years = null, key = "", got = null, ready = false, seq = 0, shown = 5, open = false, number = "", drawn = 0;
  const box = $("bulbox"), sw = $("e-bul");
  sw.checked = localStorage.getItem(ON) !== "0";
  sw.onchange = () => {
    localStorage.setItem(ON, sw.checked ? "1" : "0");
    core.refresh();
  };
  fetch("/api/bulletins?limit=1&linked=1").then((r) => r.json()).then((r) => { ready = !!r.ready; linked = r.linked || []; years = r.years; sw.closest("label").classList.toggle("hidden", !ready); if (ready) core.refreshIfSearched(); }).catch(() => {});

  const NOBY = { judge: "", from: "", to: "" };
  const byArgs = (by) => ["judge", "from", "to"].filter((k) => by[k]).map((k) => `&${k}=` + encodeURIComponent(by[k])).join("");
  const url = (parts, by, n) => "/api/bulletins?limit=" + n + parts.map((p) => "&q=" + encodeURIComponent(p.join("||"))).join("") + byArgs(by);
  const hit = (h) => (h ? `<span class="bulhit" lang="ne">${h.map(([t, on]) => (on ? `<mark>${esc(t)}</mark>` : esc(t))).join("")}</span>` : "");
  const digits = (s) => (String(s).replace(/[०-९]/g, (d) => "०१२३४५६७८९".indexOf(d)).match(/\d+/g) || []).map(Number).join("-");
  const line = (b) => [(b.case_numbers || []).join(", "), b.decided && "decided " + b.decided].filter(Boolean).join(" · ");
  function draw(parts, by, other) {
    box.classList.toggle("hidden", !(got && got.n));
    if (!got || !got.n) { box.innerHTML = ""; return; }
    const more = got.n - Math.min(shown, got.rows.length), one = parts.length < 2 && (parts[0] || [""]).length === 1;
    box.innerHTML = `<details${open ? " open" : ""}><summary>Bulletin summaries <span lang="ne">बुलेटिन सारांश</span> <b>${NE(got.n)}</b></summary>
      <p class="hint">The court's own short summaries of decisions, from its fortnightly bulletin${years ? ` (${NE(years[0])}–${NE(years[1])})` : ""}. Not full judgements${other ? "; of your filters, only the judge and the years apply to them" : ""}.</p>
      <ol>${got.rows.slice(0, shown).map((b) => `<li data-bul="${b.id}" tabindex="0"><b>${esc(b.subject || trunc(b.head, 80))}</b>${b.parties ? `<span>${esc(trunc(b.parties, 90))}</span>` : ""}${hit(b.hit)}<small>${esc(line(b))}${number && !b.case_numbers.some((c) => digits(c) === digits(number)) ? ` · names ${esc(number)} in its text` : ""}</small></li>`).join("")}</ol>
      ${more > 0 ? (shown < got.rows.length ? `<button class="linkbtn" data-more="1">Show more</button>` : "") + (one ? ` <a class="linkbtn" href="/bulletins?q=${encodeURIComponent((parts[0] || [""])[0])}${esc(byArgs(by))}">See all ${NE(got.n)}</a>` : "") : ""}</details>`;
    box.querySelector("details").ontoggle = (e) => { open = e.target.open; };
    for (const li of box.querySelectorAll("[data-bul]")) { li.onclick = () => openOne(+li.dataset.bul); li.onkeydown = (e) => { if (e.key === "Enter") li.click(); }; }
    const m = box.querySelector("[data-more]");
    if (m) m.onclick = () => { shown += 10; draw(parts, by, other); };
  }
  async function look(parts, by, other, redraw) {
    const k = JSON.stringify([parts, by]);
    if (redraw && k !== key) { open = false; number = ""; }
    if (k === key) { draw(parts, by, other); return; }
    key = k; got = null; shown = 5; draw(parts, by, other);
    if (!(parts.length || by.judge) || !ready) { if (!ready) key = ""; return; }
    const s = ++seq, r = await fetch(url(parts, by, ROWS)).then((x) => (x.ok ? x.json() : null)).catch(() => null);
    if (s !== seq || key !== k) return;
    got = r; draw(parts, by, other);
    if (redraw && sw.checked && got && got.n) core.refresh();
  }

  // a paragraph with its laws, sections and cited judgements linked, as in a judgement's own text (app.js wirePanel opens them)
  const marked = (p, row) => {
    let out = "", pos = 0;
    for (const m of row || []) {
      const txt = esc(p.slice(m.start, m.end)), tip = `title="${esc(m.title || "")}"`;
      out += esc(p.slice(pos, m.start));
      if (m.unclear) out += `<span class="ft-law sec unclear" ${tip}>${txt}</span>`;
      else if (m.t === "act" || m.t === "sec") out += `<span class="ft-law ${m.t}${m.guess ? " guess" : ""}" data-law="${m.t === "act" ? "act" : "prov"}" data-v="${esc(m.v)}"${m.guess ? ` data-guess="${esc(m.guess)}"` : ""} tabindex="0" role="button" ${tip}>${txt}</span>`;
      else if (m.t === "bul") out += `<a class="ft-cite bul" href="${esc(m.path)}" target="_blank" rel="noopener" ${tip}>${txt}</a>`;
      else out += `<a class="ft-cite${m.t === "case" && !m.sure ? " guess" : ""}" href="${esc(m.path || "#")}" ${m.t === "case" ? `data-full="${m.cid}"` : `data-cite="${m.dn}"`} ${tip}>${txt}</a>`;
      pos = m.end;
    }
    return out + esc(p.slice(pos));
  };
  async function openOne(id) {
    const b = await fetch("/api/bulletin/" + id).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!b) { core.toast("That summary couldn't be opened. Is the app still running?"); return; }
    core.select("b:" + id);
    const row = (t, v) => (v ? `<dt>${t}</dt><dd>${v}</dd>` : "");
    core.showPanel(`<div class="etype"><span class="scmark bulmark" title="From the Supreme Court Bulletin: the court's own short summary, not the full judgement. It has no नि.नं.">Bulletin summary</span></div>
      <h2>${esc(b.subject || b.head)}</h2>
      ${b.parties ? `<div class="parties">${esc(b.parties)}</div>` : ""}
      <div class="meta"><b>${esc(b.cite)}</b></div>
      <dl class="kv">${row("Case no.", esc(b.case_numbers.join(", ")))}${row("Decided", esc(b.decided))}${row("Judges", esc(b.judges))}${row("Bench", esc(b.bench))}
        ${row("Full judgement", b.full.map((c) => `<button class="linkbtn" data-full="${c.id}">${esc(c.label)}</button>`).join(" ") || "not in NajirKosh")}</dl>
      <div class="actions"><a class="btn primary" href="${esc(b.path)}">Read Bulletin</a> <a class="btn" href="${esc(b.url)}" target="_blank" rel="noopener">${b.page ? `Page ${esc(b.page)} in the` : "The"} court's PDF ↗</a></div>
      <h3>Summary, as printed</h3>
      <div class="bultext">${b.body.map((p, i) => `<p>${marked(p, (b.marks || [])[i])}</p>`).join("")}</div>`);
  }

  return {
    // each time the map is drawn: parts = the typed topics, each a list of alternatives; by = the judge and year filters, which
    // narrow the summaries too; other = a filter is on that can't; filtered = the map shows exact matches only, so no
    // summaries are added for the search itself. Adds the squares when they are switched on
    view(parts, by, other, filtered, data, mode) {
      last = [parts, by, other];
      look(parts, by, other, true);
      drawn = data.nodes.filter((n) => n.kind === "bul").length;       // (a judgement in focus brings its own, see ofCase)
      if (!sw.checked || mode === "focus") return;
      const have = new Set(data.nodes.filter((n) => n.kind === "case").map((n) => n.id)), put = new Map();
      for (const b of linked) if (b.cases.some((c) => have.has(c))) put.set(b.id, b);        // the summary of a judgement in view
      if (!filtered && got) for (const b of got.rows.slice(0, mode === "all" ? ROWS : MAP_CAP)) put.set(b.id, b);
      drawn = put.size;
      for (const b of put.values()) {
        data.nodes.push({ id: "b:" + b.id, kind: "bul", b });
        for (const c of b.cases) if (have.has(c)) data.links.push({ source: "b:" + b.id, target: c, type: "bul" });
      }
    },
    // a search no judgement answers: the summaries may still have it
    alone(q, byNumber) { open = true; number = byNumber ? q : ""; look([[q]], NOBY, false, false); },
    again() { if (last) look(...last, false); },       // back from a search that found nothing: the list of the one before
    clear() { seq++; key = ""; got = null; open = false; number = ""; draw([], NOBY, false); },      // a new search has started
    ofCase: (id) => (sw.checked ? linked.filter((b) => b.cases.includes(id)) : []),
    open: openOne,
    card: (n) => ({ title: n.b.subject || trunc(n.b.head || "", 80), parties: n.b.parties || "", meta: line(n.b), cite: n.b.cite, first: n.b.first || "" }),
    on: () => drawn > 0,
  };
};
