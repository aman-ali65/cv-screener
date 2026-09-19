const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function api(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (!res.ok) throw new Error(`Request failed (${res.status})`);
  return res.json();
}

let toastTimer;
function toast(message) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

const VERDICTS = {
  strong_match: { label: "Matches", tone: "go" },
  partial_match: { label: "Partly matches", tone: "hold" },
  mismatch: { label: "Doesn't match", tone: "stop" },
  insufficient_data: { label: "Too little to check", tone: "quiet" },
  no_github: { label: "No GitHub link", tone: "quiet" },
  not_found: { label: "GitHub not found", tone: "stop" },
};

const STATUS_LABEL = { new: "New", shortlist: "Shortlist", maybe: "Maybe", reject: "Reject" };

function ago(days) {
  if (days === null || days === undefined) return "unknown";
  if (days < 1) return "today";
  if (days < 30) return `${days}d ago`;
  if (days < 365) return `${Math.round(days / 30)}mo ago`;
  return `${(days / 365).toFixed(1).replace(/\.0$/, "")}y ago`;
}
