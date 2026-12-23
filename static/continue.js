/* NajirKosh: "Continue reading" on the welcome page and the map. The judgements the reader has started and not
   finished, newest first, each opening the judgement where they stopped (the viewer offers "Continue").
   The places come from this browser (static/viewer.js keeps them under najirkosh-read:<case id>) and, for a
   signed-in account or the local app, from the server (nkp/reading.py), so they follow the reader to any device.
   Places this browser has that the account lacks (read before signing in) are sent up when possible.
   Usage: najirKoshContinue(element, { token, max }) */
(() => {
  const NUMS = "०१२३४५६७८९";
  const NE = (x) => String(x ?? "").replace(/[0-9]/g, (d) => NUMS[d]);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const DONE = 0.985;

  function local() {
    const out = {};
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (!k || !k.startsWith("najirkosh-read:")) continue;
      try {
        const v = JSON.parse(localStorage.getItem(k));
        const id = +k.slice(15);
        if (id && v && v.updated) out[id] = Object.assign({ case_id: id }, v);
      } catch (e) { /* skip */ }
    }
    return out;
  }

  async function draw(box, opts = {}) {
    if (!box) return;
    const max = opts.max || 5;
    const mine = local();
    let server = null;
    try {
      const r = await fetch("/api/reading?n=30", { credentials: "same-origin" });
      if (r.status === 401 || r.status === 403) { box.classList.add("hidden"); return; }   // the website, signed out: resuming needs an account
      if (r.ok) server = (await r.json()).items || [];
    } catch (e) { /* offline: this browser's places only */ }
    const all = {};
    for (const s of server || []) all[s.case_id] = s;
    for (const [id, v] of Object.entries(mine)) {
      const s = all[id];
      if (!s || v.updated > s.updated) {
        all[id] = Object.assign({}, s || {}, v, { furthest: Math.max(v.furthest || 0, (s && s.furthest) || 0) });
        if (server && v.pos != null) {          // signed in (or the local app): keep the account up to date
          fetch("/api/reading/" + id, { method: "PUT", credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": opts.token || "" },
            body: JSON.stringify({ pos: v.pos, furthest: v.furthest, section: v.section, updated: v.updated }) }).catch(() => {});
        }
      }
    }
    const list = Object.values(all).filter((x) => x.pos > 0.01 && (x.furthest || 0) < DONE && (x.path || x.u))
      .sort((a, b) => b.updated - a.updated).slice(0, max);
    if (!list.length) { box.classList.add("hidden"); box.innerHTML = ""; return; }
    box.classList.remove("hidden");
    box.innerHTML = `<div class="cr-head"><span class="label">Continue reading · पढ्दै गरेका</span></div><ul class="cr-list">${list.map((x) => {
      const pct = Math.round(x.pos * 100);
      const title = x.title || x.t || "";
      const ref = x.ref || x.r || "";
      return `<li><a href="${esc(x.path || x.u)}"><span class="cr-t" lang="ne">${esc(NE(title))}</span>
        <span class="cr-m"><span lang="ne">${esc(ref)}</span>${x.later ? ` <span class="lbm lbm-${x.later.s}" title="${esc(NE(x.later.t))}">${esc(x.later.w)}</span>` : ""}${x.section ? ` · <span lang="ne">${esc(x.section)}</span>` : ""} · ${pct}%</span>
        <span class="cr-bar" aria-hidden="true"><i style="width:${pct}%"></i></span></a>
        <button type="button" class="cr-x" data-id="${x.case_id}" title="Remove from this list" aria-label="Remove from this list">×</button></li>`;
    }).join("")}</ul>`;
    box.querySelectorAll(".cr-x").forEach((b) => {
      b.onclick = (e) => {
        e.preventDefault();
        const id = b.dataset.id;
        try { localStorage.removeItem("najirkosh-read:" + id); } catch (err) { /* ignore */ }
        if (server) fetch("/api/reading/" + id, { method: "DELETE", credentials: "same-origin", headers: { "X-CSRFToken": opts.token || "" } }).catch(() => {});
        b.closest("li").remove();
        if (!box.querySelector("li")) box.classList.add("hidden");
      };
    });
  }

  if (!document.getElementById("cr-style")) {
    const st = document.createElement("style");
    st.id = "cr-style";
    st.textContent = `
.cr-head .label { font-family: var(--grotesk); font-size: 12px; letter-spacing: .04em; color: var(--ink-3); }
.cr-list { list-style: none; margin: 6px 0 0; padding: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }   /* minmax(0): a long title is cut with …, not allowed to widen the list */
.cr-list li { position: relative; }
.cr-list a { display: block; padding: 9px 34px 9px 12px; border: 1px solid var(--rule); background: var(--surface); color: var(--ink); text-decoration: none; }
.cr-list a:hover { border-color: var(--ink); }
.cr-t { display: block; font-family: var(--serif); font-size: 15px; line-height: 1.4; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cr-m { display: block; overflow-wrap: anywhere; font-family: var(--grotesk); font-size: 12px; color: var(--ink-3); margin-top: 2px; }
.cr-bar { display: block; height: 3px; background: var(--rule); margin-top: 7px; }
.cr-bar i { display: block; height: 100%; background: var(--ink); }
.cr-x { position: absolute; top: 6px; right: 6px; background: none; border: 0; color: var(--ink-3); font-size: 18px; line-height: 1; cursor: pointer; padding: 2px 6px; }
.cr-x:hover { color: var(--ink); }`;
    document.head.append(st);
  }
  window.najirKoshContinue = draw;
})();
