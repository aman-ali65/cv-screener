(() => {
  const root = $("#detail");
  const id = Number(root.dataset.id);
  let status = root.dataset.status;

  // ---------------------------------------------------------------- live update while processing
  if (["queued", "processing"].includes(root.dataset.state)) {
    const timer = setInterval(async () => {
      try {
        const res = await fetch(`/api/candidate/${id}/state`);
        if (!res.ok) return;
        const data = await res.json();
        if (data && ["done", "error"].includes(data.proc_state)) {
          clearInterval(timer);
          location.reload();
        }
      } catch {
        // Network transient issue; continue polling
      }
    }, 2500);
  }

  // ---------------------------------------------------------------- decisions
  const autoNext = $("#auto-next");
  autoNext.checked = localStorage.getItem("autoNext") === "1";
  autoNext.addEventListener("change", () => localStorage.setItem("autoNext", autoNext.checked ? "1" : "0"));

  function paint() {
    $$("#decs .dec").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.set === status)));
  }

  async function decide(value) {
    const next = status === value ? "new" : value;
    status = next;
    paint();
    try {
      await api(`/api/candidate/${id}/status`, { status: next });
    } catch {
      return toast("Could not save that decision.");
    }
    if (next !== "new" && autoNext.checked) {
      location.href = `/next/${id}`;
    } else {
      toast(next === "new" ? "Decision cleared." : `Marked ${STATUS_LABEL[next]}.`);
    }
  }
  $$("#decs .dec").forEach((b) => b.addEventListener("click", () => decide(b.dataset.set)));

  function isEditingOrModalActive() {
    const el = document.activeElement;
    if (!el) return false;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) return true;
    if (el.isContentEditable || el.closest("[contenteditable='true']")) return true;
    if (el.closest("dialog, [role='dialog'], [aria-modal='true'], .modal")) return true;
    if (document.querySelector("dialog[open], [aria-modal='true']:not([aria-hidden='true']), .modal.show, .modal.open, .modal.is-active")) return true;
    return false;
  }

  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (isEditingOrModalActive()) return;
    const map = { 1: "shortlist", 2: "maybe", 3: "reject" };
    if (map[e.key]) decide(map[e.key]);
  });

  // ---------------------------------------------------------------- notes
  const notes = $("#notes");
  const notesState = $("#notes-state");
  let noteTimer;
  notes.addEventListener("input", () => {
    notesState.textContent = "Saving…";
    clearTimeout(noteTimer);
    noteTimer = setTimeout(async () => {
      try {
        await api(`/api/candidate/${id}/notes`, { notes: notes.value });
        notesState.textContent = "Saved automatically.";
      } catch {
        notesState.textContent = "Could not save. Your text is still here; try again.";
      }
    }, 600);
  });

  const li = $("#li-checked");
  if (li) li.addEventListener("change", () => api(`/api/candidate/${id}/notes`, { linkedin_checked: li.checked }));

  // ---------------------------------------------------------------- re-run / fix links / delete
  async function rerun() {
    await api(`/api/candidate/${id}/reanalyze`);
    location.reload();
  }
  ["#btn-reanalyze", "#btn-reanalyze2"].forEach((sel) => {
    const el = $(sel);
    if (el) el.addEventListener("click", rerun);
  });

  $("#btn-links").addEventListener("click", async () => {
    await api(`/api/candidate/${id}/links`, { github_username: $("#f-gh").value, linkedin_url: $("#f-li").value });
    location.reload();
  });

  $("#btn-delete").addEventListener("click", async () => {
    if (!confirm("Remove this candidate and their CV file? This can't be undone.")) return;
    await api(`/api/candidate/${id}/delete`);
    location.href = "/";
  });

  const copy = $("#copy-q");
  if (copy) {
    copy.addEventListener("click", async () => {
      const text = $$("#questions li").map((li) => `- ${li.textContent.trim()}`).join("\n");
      try {
        await navigator.clipboard.writeText(text);
        toast("Questions copied.");
      } catch {
        toast("Copy isn't available in this browser.");
      }
    });
  }
})();
