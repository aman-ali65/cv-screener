(() => {
  const emptyEl = document.getElementById("analytics-empty");
  const contentEl = document.getElementById("analytics-content");

  const COLORS = {
    cobalt: "#2e4bd8",
    cobaltDark: "#2339b0",
    cobaltSoft: "#e6eafc",
    go: "#14805e",
    goSoft: "#dff2ea",
    hold: "#9a5c06",
    holdSoft: "#fbecd3",
    stop: "#b23636",
    stopSoft: "#f9e2e0",
    ink: "#1a2233",
    muted: "#5b677b",
    line: "#e8ecf1",
    unreviewed: "#94a3b8",
  };

  function setupChartDefaults() {
    if (typeof Chart === "undefined") return;
    Chart.defaults.font.family = '"Schibsted Grotesk", system-ui, -apple-system, sans-serif';
    Chart.defaults.font.size = 12;
    Chart.defaults.color = COLORS.muted;
    Chart.defaults.borderColor = COLORS.line;
    Chart.defaults.plugins.tooltip.backgroundColor = COLORS.ink;
    Chart.defaults.plugins.tooltip.titleFont = { weight: "600", size: 12 };
    Chart.defaults.plugins.tooltip.bodyFont = { size: 12 };
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 6;
  }

  function renderKPIs(data) {
    const total = data.total_candidates ?? data.total ?? 0;
    const evaluated = data.evaluated_count ?? data.evaluated ?? 0;
    const pending = data.pending_processing_count ?? data.pending ?? 0;
    const decisions = data.decision_breakdown || data.decisions || {};
    const anomalies = data.anomalies || data.anomaly_counts || {};

    const accepted = decisions.accepted || 0;
    const review = decisions.review || 0;
    const rejected = decisions.rejected || 0;
    const anomalyCount =
      (anomalies.senior_sparse_projects || 0) +
      (anomalies.unbacked_ai_claims || 0) +
      (anomalies.prompt_injections || 0);

    const denom = evaluated > 0 ? evaluated : total;
    const shortlistRate = denom > 0 ? Math.round((accepted / denom) * 100) : 0;
    const reviewRate = denom > 0 ? Math.round((review / denom) * 100) : 0;
    const rejectRate = denom > 0 ? Math.round((rejected / denom) * 100) : 0;

    const elTotal = document.getElementById("kpi-total");
    const elTotalSub = document.getElementById("kpi-total-sub");
    const elShortlist = document.getElementById("kpi-shortlist");
    const elReview = document.getElementById("kpi-review");
    const elReject = document.getElementById("kpi-reject");
    const elAnomaly = document.getElementById("kpi-anomaly");

    if (elTotal) elTotal.textContent = String(evaluated);
    if (elTotalSub) {
      elTotalSub.textContent = pending > 0 ? `${total} total (${pending} in queue)` : `${total} total uploaded`;
    }
    if (elShortlist) elShortlist.textContent = `${shortlistRate}% (${accepted})`;
    if (elReview) elReview.textContent = `${reviewRate}% (${review})`;
    if (elReject) elReject.textContent = `${rejectRate}% (${rejected})`;
    if (elAnomaly) elAnomaly.textContent = String(anomalyCount);
  }

  function renderPipelineChart(decisions) {
    const ctx = document.getElementById("chart-pipeline");
    if (!ctx) return;

    const values = [
      decisions.accepted || 0,
      decisions.review || 0,
      decisions.rejected || 0,
      decisions.unreviewed || 0,
    ];

    new Chart(ctx, {
      type: "doughnut",
      data: {
        labels: ["Shortlist", "Review (Maybe)", "Reject", "Unreviewed"],
        datasets: [
          {
            data: values,
            backgroundColor: [COLORS.go, COLORS.hold, COLORS.stop, COLORS.unreviewed],
            borderWidth: 2,
            borderColor: "#ffffff",
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "64%",
        plugins: {
          legend: {
            position: "bottom",
            labels: { boxWidth: 12, padding: 14, font: { weight: "500" } },
          },
        },
      },
    });
  }

  function renderScoresChart(scores) {
    const ctx = document.getElementById("chart-scores");
    if (!ctx) return;

    const pBuckets = scores.passion_score || {};
    const mBuckets = scores.match_score || {};

    const labels = ["0-2 / 0-20%", "3-4 / 21-40%", "5-6 / 41-60%", "7-8 / 61-80%", "9-10 / 81-100%"];
    const pData = [
      pBuckets["0-2"] || 0,
      pBuckets["3-4"] || 0,
      pBuckets["5-6"] || 0,
      pBuckets["7-8"] || 0,
      pBuckets["9-10"] || 0,
    ];
    const mData = [
      mBuckets["0-20"] || 0,
      mBuckets["21-40"] || 0,
      mBuckets["41-60"] || 0,
      mBuckets["61-80"] || 0,
      mBuckets["81-100"] || 0,
    ];

    new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Passion Score (0-10)",
            data: pData,
            backgroundColor: COLORS.cobalt,
            borderRadius: 4,
          },
          {
            label: "GitHub Match (0-100%)",
            data: mData,
            backgroundColor: COLORS.go,
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: COLORS.line },
          },
          x: {
            grid: { display: false },
          },
        },
        plugins: {
          legend: { position: "top", labels: { boxWidth: 12, padding: 10 } },
        },
      },
    });
  }

  function renderSkillsChart(skillsList) {
    const ctx = document.getElementById("chart-skills");
    if (!ctx) return;

    const items = (skillsList || []).slice(0, 8);
    const labels = items.map((item) => {
      const name = item.skill || "";
      return name.length > 28 ? name.slice(0, 28) + "…" : name;
    });
    const data = items.map((item) => item.count || 0);

    new Chart(ctx, {
      type: "bar",
      data: {
        labels: labels.length ? labels : ["No skills recorded"],
        datasets: [
          {
            label: "Candidates with skill",
            data: data.length ? data : [0],
            backgroundColor: "#4f46e5",
            borderRadius: 4,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: COLORS.line },
          },
          y: {
            grid: { display: false },
          },
        },
        plugins: {
          legend: { display: false },
        },
      },
    });
  }

  function renderCohortsChart(cohortMap) {
    const ctx = document.getElementById("chart-cohorts");
    if (!ctx) return;

    const cohorts = cohortMap || {};
    const labels = ["2024", "2025 (Senior)", "2026", "2027", "Other"];
    const data = [
      cohorts["2024"] || 0,
      cohorts["2025"] || 0,
      cohorts["2026"] || 0,
      cohorts["2027"] || 0,
      cohorts["Other"] || 0,
    ];

    new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Candidate Count",
            data,
            backgroundColor: ["#0284c7", "#0ea5e9", "#38bdf8", "#7dd3fc", "#94a3b8"],
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: COLORS.line },
          },
          x: {
            grid: { display: false },
          },
        },
        plugins: {
          legend: { display: false },
        },
      },
    });
  }

  function renderAnomaliesChart(anomalies) {
    const ctx = document.getElementById("chart-anomalies");
    const pillsContainer = document.getElementById("anomaly-pills");
    if (!ctx) return;

    const seniorSparse = anomalies.senior_sparse_projects || 0;
    const unbackedAi = anomalies.unbacked_ai_claims || 0;
    const promptInjections = anomalies.prompt_injections || anomalies.detected_prompt_injections || 0;

    new Chart(ctx, {
      type: "bar",
      data: {
        labels: ["Senior Sparse Projects", "Unbacked AI Claims", "Prompt Injections"],
        datasets: [
          {
            label: "Incidents Detected",
            data: [seniorSparse, unbackedAi, promptInjections],
            backgroundColor: [COLORS.hold, COLORS.stop, "#7f1d1d"],
            borderRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: COLORS.line },
          },
          x: {
            grid: { display: false },
          },
        },
        plugins: {
          legend: { display: false },
        },
      },
    });

    if (pillsContainer) {
      pillsContainer.innerHTML = `
        <div class="anomaly-pill ${seniorSparse > 0 ? "alert" : ""}">
          <div>
            <strong>${seniorSparse}</strong>
            <span>Senior with Sparse Repos</span>
          </div>
          <span class="tiny muted">&le;1 public original repos</span>
        </div>
        <div class="anomaly-pill ${unbackedAi > 0 ? "alert" : ""}">
          <div>
            <strong>${unbackedAi}</strong>
            <span>Unbacked AI/ML Claims</span>
          </div>
          <span class="tiny muted">No matching repos found</span>
        </div>
        <div class="anomaly-pill ${promptInjections > 0 ? "alert" : ""}">
          <div>
            <strong>${promptInjections}</strong>
            <span>Prompt Injection Attempts</span>
          </div>
          <span class="tiny muted">Directives to bias score</span>
        </div>
      `;
    }
  }

  async function loadAnalytics() {
    setupChartDefaults();
    try {
      const res = await fetch("/api/analytics");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();

      const total = data.total_candidates ?? data.total ?? 0;
      if (total === 0) {
        if (emptyEl) emptyEl.hidden = false;
        if (contentEl) contentEl.hidden = true;
        return;
      }

      if (emptyEl) emptyEl.hidden = true;
      if (contentEl) contentEl.hidden = false;

      renderKPIs(data);
      renderPipelineChart(data.decision_breakdown || data.decisions || {});
      renderScoresChart(data.score_distribution || data.score_histogram || {});
      renderSkillsChart(data.top_skills || data.skills || []);
      renderCohortsChart(data.graduation_cohort || data.graduation_cohort_distribution || {});
      renderAnomaliesChart(data.anomalies || data.anomaly_counts || {});
    } catch (err) {
      console.error("Failed to load candidate analytics:", err);
      if (emptyEl) {
        emptyEl.hidden = false;
        emptyEl.innerHTML = `
          <h2>Unable to Load Analytics</h2>
          <p>An error occurred while loading real-time analytics. Please refresh or try again shortly.</p>
        `;
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadAnalytics);
  } else {
    loadAnalytics();
  }
})();
