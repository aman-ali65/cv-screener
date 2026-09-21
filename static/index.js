(() => {
  const state = {
    rows: [],
    pending: 0,
    tab: "all",
    q: "",
    verdict: "",
    minPassion: 0,
    archetype: "",
    sort: "passion",
    selected: new Set(),
  };
  let pollTimer = null;

  const tbody = $("#rows");

  // ---------------------------------------------------------------- data
  async function load() {
    const res = await fetch("/api/candidates");
    const data = await res.json();
    state.rows = data.candidates;
    state.pending = data.pending;
    state.selected = new Set([...state.selected].filter((id) => state.rows.some((r) => r.id === id)));
    render();
    schedulePoll();
  }

  function schedulePoll() {
    clearTimeout(pollTimer);
    if (state.pending > 0) pollTimer = setTimeout(load, 2500);
  }

  // ---------------------------------------------------------------- filtering
  function visibleRows() {
    const q = state.q.trim().toLowerCase();
    let rows = state.rows.filter((r) => {
      if (state.tab === "attention") {
        if (r.proc_state !== "error") return false;
      } else if (state.tab !== "all" && r.status !== state.tab) return false;
      if (state.verdict && r.verdict !== state.verdict) return false;
      if (state.minPassion && (r.passion ?? -1) < state.minPassion) return false;
      if (state.archetype) {
        const archIds = (r.archetypes || []).map((a) => a.id);
        if (!archIds.includes(state.archetype)) return false;
      }
      if (q) {
        const hay = [r.name, r.email, r.github_username, r.summary, ...(r.skills || [])].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const num = (v) => (v === null || v === undefined ? -1 : v);
    const sorters = {
      passion: (a, b) => num(b.passion) - num(a.passion) || num(b.match) - num(a.match),
      self_learner: (a, b) => num(b.self_learner_score) - num(a.self_learner_score) || num(b.passion) - num(a.passion),
      ats: (a, b) => num(b.ats_score) - num(a.ats_score) || num(b.passion) - num(a.passion),
      match: (a, b) => num(b.match) - num(a.match) || num(b.passion) - num(a.passion),
      name: (a, b) => a.name.localeCompare(b.name),
      newest: (a, b) => b.id - a.id,
    };
    return rows.sort(sorters[state.sort]);
  }

  // ---------------------------------------------------------------- rendering
  function renderPool() {
    const counts = { new: 0, shortlist: 0, maybe: 0, reject: 0 };
    state.rows.forEach((r) => (counts[r.status] = (counts[r.status] || 0) + 1));
    const total = state.rows.length || 1;
    $("#pool-bar").innerHTML = ["shortlist", "maybe", "reject", "new"]
      .map((s) => `<i class="seg seg-${s}" style="width:${(counts[s] / total) * 100}%"></i>`)
      .join("");

    const errors = state.rows.filter((r) => r.proc_state === "error").length;
    const tabs = [
      ["all", "All", state.rows.length],
      ["new", "New", counts.new],
      ["shortlist", "Shortlist", counts.shortlist],
      ["maybe", "Maybe", counts.maybe],
      ["reject", "Reject", counts.reject],
    ];
    if (errors) tabs.push(["attention", "Needs attention", errors]);
    $("#tabs").innerHTML = tabs
      .map(([key, label, n]) => `<button role="tab" class="tab tab-${key} ${state.tab === key ? "on" : ""}" data-tab="${key}" aria-selected="${state.tab === key}">${label}<span>${n}</span></button>`)
      .join("");
    $("#retry").hidden = errors === 0;
  }

  function atsCell(r) {
    if (r.ats_score === null || r.ats_score === undefined) return `<span class="muted">–</span>`;
    const grade = r.ats_grade || (r.ats_score >= 80 ? (r.ats_score >= 90 ? "A" : "B") : (r.ats_score >= 65 ? "C" : (r.ats_score >= 50 ? "D" : "F")));
    const tone = grade === "A" || grade === "B" ? "go" : (grade === "C" || grade === "D" ? "hold" : "stop");
    return `<div class="score"><b>${r.ats_score}</b><span class="badge badge-${tone}">${grade}</span></div>`;
  }

  function selfLearnerCell(r) {
    if (r.self_learner_score === null || r.self_learner_score === undefined) return `<span class="muted">–</span>`;
    const tone = r.self_learner_badge_tone || (r.self_learner_score >= 70 ? "go" : (r.self_learner_score >= 50 ? "hold" : "stop"));
    return `<div class="score"><b>${r.self_learner_score}</b><span class="badge badge-${tone}" title="${esc(r.self_learner_verdict || '')}">${r.self_learner_score >= 70 ? 'Self-Driven' : (r.self_learner_score >= 50 ? 'Guided' : 'Coursework')}</span></div>`;
  }

  function passionCell(r) {
    if (r.passion === null || r.passion === undefined) return `<span class="muted">–</span>`;
    const low = r.confidence === "low" ? `<div class="tiny muted">low confidence</div>` : "";
    return `<div class="score"><b>${r.passion}</b><span class="bar"><i style="width:${r.passion * 10}%"></i></span></div>${low}`;
  }

  function verdictCell(r) {
    const v = VERDICTS[r.verdict];
    if (!v) return `<span class="muted">–</span>`;
    const score = r.match !== null && r.match !== undefined ? `<span class="tiny muted">${r.match}/10</span>` : "";
    const flags = r.red_flags ? `<div class="tiny flag">${r.red_flags} red flag${r.red_flags > 1 ? "s" : ""}</div>` : "";
    return `<span class="badge badge-${v.tone}">${v.label}</span> ${score}${flags}`;
  }

  function githubCell(r) {
    if (!r.gh) return r.github_username ? `<span class="muted">${esc(r.github_username)}</span>` : `<span class="muted">–</span>`;
    const g = r.gh;
    return `<a class="ghlink" href="https://github.com/${esc(r.github_username)}" target="_blank" rel="noopener">${esc(r.github_username)}</a>
      <div class="tiny muted">${g.original_repos} original repo${g.original_repos === 1 ? "" : "s"} · pushed ${ago(g.days_since_last_push)}</div>
      <div class="tiny muted">active ${g.active_days_90d} of last 90 days</div>`;
  }

  function decisionCell(r) {
    const btn = (s, cls) => `<button class="dec dec-${cls} ${r.status === s ? "on" : ""}" data-set="${s}" aria-pressed="${r.status === s}">${STATUS_LABEL[s]}</button>`;
    const hint = r.status === "new" && r.suggested ? `<div class="tiny muted">AI suggests: ${STATUS_LABEL[r.suggested]}</div>` : "";
    return `<div class="decs">${btn("shortlist", "go")}${btn("maybe", "hold")}${btn("reject", "stop")}</div>${hint}`;
  }

  function rowHtml(r) {
    const checked = state.selected.has(r.id) ? "checked" : "";
    const head = `<td class="c-check"><input type="checkbox" class="pick" ${checked} aria-label="Select ${esc(r.name)}"></td>`;
    const chips = (r.skills || []).map((s) => `<span class="chip">${esc(s)}</span>`).join("");
    const archBadges = (r.archetypes || [])
      .map((a) => `<span class="badge badge-archetype-${esc(a.tone)}">${esc(a.label)}</span>`)
      .join(" ");
    const who = `<td><a class="name" href="/candidate/${r.id}">${esc(r.name)}</a>
        ${archBadges ? `<div class="row-archetypes">${archBadges}</div>` : ""}
        <div class="tiny muted">${esc(r.email || r.filename)}</div><div class="chips">${chips}</div></td>`;

    if (r.proc_state === "queued" || r.proc_state === "processing") {
      const msg = r.proc_state === "queued" ? "Waiting in the queue" : "Reading the CV and checking GitHub…";
      return `<tr class="row pending" data-id="${r.id}">${head}${who}<td colspan="7" class="muted"><span class="spin"></span>${msg}</td></tr>`;
    }
    if (r.proc_state === "error") {
      return `<tr class="row failed" data-id="${r.id}">${head}${who}<td colspan="6" class="err">${esc(r.proc_error || "Analysis failed")}</td>
        <td class="c-dec"><button class="btn btn-small" data-retry="1">Retry</button> <button class="btn btn-small btn-quiet" data-del="1">Remove</button></td></tr>`;
    }
    return `<tr class="row status-${r.status}" data-id="${r.id}">${head}${who}
      <td class="c-summary"><div class="clamp">${esc(r.summary)}</div></td>
      <td class="c-num">${atsCell(r)}</td>
      <td class="c-num">${selfLearnerCell(r)}</td>
      <td class="c-num">${passionCell(r)}</td><td>${verdictCell(r)}</td><td>${githubCell(r)}</td>
      <td class="c-dec">${decisionCell(r)}</td></tr>`;
  }

  function renderProgress() {
    const total = state.rows.length;
    const finished = state.rows.filter((r) => r.proc_state === "done" || r.proc_state === "error").length;
    const bar = $("#progress");
    const msg = $("#intake-msg");
    if (state.pending > 0) {
      bar.hidden = false;
      $("#progress-bar").style.width = `${total ? (finished / total) * 100 : 0}%`;
      msg.textContent = `Analysing… ${finished} of ${total} finished. You can start reviewing the ones that are done.`;
    } else {
      bar.hidden = true;
      msg.textContent = total
        ? "Drop more CVs here whenever you like."
        : "Drop CVs here (PDF, DOCX or TXT). Each one is read, checked against its GitHub, and scored.";
    }
  }

  function renderBulk() {
    const n = state.selected.size;
    $("#bulkbar").hidden = n === 0;
    $("#bulk-count").textContent = `${n} selected`;
    $("#bulk-compare").disabled = n < 2 || n > 4;
    $("#bulk-compare").title = n < 2 || n > 4 ? "Pick 2 to 4 candidates to compare" : "";
  }

  function render() {
    renderPool();
    renderProgress();
    const rows = visibleRows();
    tbody.innerHTML = rows.map(rowHtml).join("");
    const empty = $("#empty");
    if (!rows.length) {
      empty.hidden = false;
      empty.textContent = state.rows.length
        ? "No candidates match these filters."
        : new URLSearchParams(location.search).has("done")
          ? "Everyone has a decision."
          : "No CVs yet. Drop your PDFs anywhere on this page.";
    } else empty.hidden = true;
    $("#check-all").checked = rows.length > 0 && rows.every((r) => state.selected.has(r.id));
    renderBulk();
  }

  // ---------------------------------------------------------------- events
  $("#tabs").addEventListener("click", (e) => {
    const b = e.target.closest("[data-tab]");
    if (b) {
      state.tab = b.dataset.tab;
      render();
    }
  });
  $("#q").addEventListener("input", (e) => { state.q = e.target.value; render(); });
  $("#f-verdict").addEventListener("change", (e) => { state.verdict = e.target.value; render(); });
  $("#f-passion").addEventListener("change", (e) => { state.minPassion = Number(e.target.value); render(); });
  const fArch = $("#f-archetype");
  if (fArch) fArch.addEventListener("change", (e) => { state.archetype = e.target.value; render(); });
  $("#sort").addEventListener("change", (e) => { state.sort = e.target.value; render(); });

  $("#check-all").addEventListener("change", (e) => {
    visibleRows().forEach((r) => (e.target.checked ? state.selected.add(r.id) : state.selected.delete(r.id)));
    render();
  });

  tbody.addEventListener("click", async (e) => {
    const tr = e.target.closest("tr.row");
    if (!tr) return;
    const id = Number(tr.dataset.id);
    const row = state.rows.find((r) => r.id === id);

    if (e.target.classList.contains("pick")) {
      e.target.checked ? state.selected.add(id) : state.selected.delete(id);
      renderBulk();
      $("#check-all").checked = visibleRows().every((r) => state.selected.has(r.id));
      return;
    }
    const setBtn = e.target.closest("[data-set]");
    if (setBtn) {
      const next = row.status === setBtn.dataset.set ? "new" : setBtn.dataset.set;
      row.status = next;
      render();
      try { await api(`/api/candidate/${id}/status`, { status: next }); }
      catch { toast("Could not save that decision."); load(); }
      return;
    }
    if (e.target.closest("[data-retry]")) {
      await api(`/api/candidate/${id}/reanalyze`);
      return load();
    }
    if (e.target.closest("[data-del]")) {
      if (!confirm(`Remove ${row.name} and their CV file?`)) return;
      await api(`/api/candidate/${id}/delete`);
      return load();
    }
    if (!e.target.closest("a, button, input")) location.href = `/candidate/${id}`;
  });

  $("#bulkbar").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-bulk]");
    if (!b) return;
    const ids = [...state.selected];
    await api("/api/bulk_status", { ids, status: b.dataset.bulk });
    toast(`${ids.length} marked ${STATUS_LABEL[b.dataset.bulk]}.`);
    state.selected.clear();
    load();
  });
  $("#bulk-compare").addEventListener("click", () => {
    location.href = `/compare?ids=${[...state.selected].join(",")}`;
  });
  $("#retry").addEventListener("click", async () => {
    const r = await api("/api/retry_failed");
    toast(`${r.requeued} re-queued.`);
    load();
  });

  // ---------------------------------------------------------------- upload
  async function upload(files) {
    if (!files.length) return;
    const form = new FormData();
    Array.from(files).forEach((f) => form.append("files", f));
    $("#intake-msg").textContent = `Uploading ${files.length} file${files.length > 1 ? "s" : ""}…`;
    const res = await fetch("/api/upload", { method: "POST", body: form });
    const out = await res.json();
    const bits = [`${out.added} added`];
    if (out.duplicates.length) bits.push(`${out.duplicates.length} already uploaded`);
    if (out.rejected.length) bits.push(`${out.rejected.length} skipped (only PDF, DOCX, TXT)`);
    toast(bits.join(", ") + ".");
    load();
  }
  $("#file-input").addEventListener("change", (e) => { upload(e.target.files); e.target.value = ""; });

  const zone = $("#dropzone");
  let dragDepth = 0;
  window.addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; zone.classList.add("drag"); });
  window.addEventListener("dragleave", () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) zone.classList.remove("drag"); });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    zone.classList.remove("drag");
    upload(e.dataTransfer.files);
  });

  load();
})();
