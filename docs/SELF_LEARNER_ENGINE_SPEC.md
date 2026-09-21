# Self-Learner vs. Course / Tutorial Follower Evaluation Engine
## Technical Specification & Architectural Blueprint (Agent A -> Agent B)

---

## 1. Executive Summary & Purpose

In modern technical hiring, resumes frequently look identical on the surface: identical coursework lists, similar graduation years, and identical lists of buzzwords ("React, Python, Machine Learning"). However, candidate engineering depth diverges drastically into two distinct archetypes:

1. **The Pure Autodidact / Independent Builder**: Learns by building real things to solve personal or business problems. Experiments with modern technologies well beyond classroom curricula (e.g., Vector DBs, LangChain, MCP, Celery, Docker). Ships live demos, iterates across weeks and months with substantive Git commits, and writes original code.
2. **The Passive Tutorial & Coursework Follower**: Follows step-by-step YouTube or Udemy tutorials, building generic clone apps (`todo`, `weather-app`, `calculator`, `netflix-clone`). Dumps university lab assignments into GitHub as 1-commit repositories right before graduation. Hoards certificates from Coursera or Udemy while authoring zero independent, running software.

The **Self-Learner Evaluation Engine** provides a **deterministic, mathematically grounded, and explainable 0–100 score ($S_{\text{self}}$)** that separates genuine autodidacts from credential-driven tutorial followers.

---

## 2. Mathematical Scoring Rubric ($S_{\text{self}} \in [0, 100]$)

The score is computed by combining three positive capability pillars with a direct over-reliance penalty:

$$S_{\text{raw}} = P_A + P_B + P_C - P_D$$
$$S_{\text{self}} = \min\left(100, \max\left(0, \text{round}(S_{\text{raw}})\right)\right)$$

| Component | Category | Max Contribution | Description |
| :--- | :--- | :--- | :--- |
| **Pillar A** | Independent Initiative & Problem-Solving | **+35 pts** | Original custom projects, live deployment footprint, domain diversity. |
| **Pillar B** | Modern Tech Exploration Beyond Curriculum | **+30 pts** | Advanced modern stack tools (FAISS, RAG, MCP, Docker, Celery), manifest verification. |
| **Pillar C** | Iterative Code Craftsmanship | **+35 pts** | Sustained multi-week commit timelines, high authorship %, active commit cadence. |
| **Penalty D** | Tutorial & Coursework Over-reliance | **-40 pts** | Generic tutorial clones, 1-commit assignment dumps, certificate hoarding with no code, sole FYP. |

---

### Pillar A: Independent Initiative & Problem-Solving (35 Points Max)
Evaluates whether the candidate originates and completes non-trivial, original projects that solve distinct problems rather than following prescribed class instructions.

$$\begin{aligned}
P_A &= A_1 + A_2 + A_3 \\
P_A &= \min(35, A_1 + A_2 + A_3)
\end{aligned}$$

#### $A_1$: Original Problem-Solving Projects (Max 15 pts)
Non-fork, non-generic, non-assignment repositories that address a concrete problem (scrapers, bots, CLI tools, APIs, automation, niche apps, developer tools).
- $\ge 3$ distinct original problem-solving projects: **15 pts**
- 2 original problem-solving projects: **10 pts**
- 1 original problem-solving project: **5 pts**
- 0 original projects: **0 pts**

#### $A_2$: Verified Live Deployment Footprint (Max 10 pts)
Working deployments or public production endpoints detected in repository `homepage`, README markdown links, or CV project links (e.g. `*.vercel.app`, `*.netlify.app`, `*.render.com`, `*.fly.dev`, `*.huggingface.co`, `*.streamlit.app`, custom domain `.dev`/`.app`/`.io`, Chrome Web Store, PyPI, or Docker Hub).
- $\ge 2$ verified live deployments: **10 pts**
- 1 verified live deployment: **6 pts**
- 0 verified live deployments: **0 pts**

#### $A_3$: Functional Domain & Utility Diversity (Max 10 pts)
Breadth of problem domains tackled across candidate projects (e.g., Web Automation/Scraper, Backend Microservice/API, AI/RAG Pipeline, Interactive Web App, CLI/Developer Tool, Mobile/Desktop App) vs. repetitive duplicates of the same assignment.
- $\ge 3$ distinct functional domains: **10 pts**
- 2 distinct functional domains: **6 pts**
- 1 functional domain: **3 pts**
- 0 domains: **0 pts**

---

### Pillar B: Modern Tech Exploration Beyond Curriculum (30 Points Max)
Standard CS university curricula teach baseline languages (C/C++, Java 8, basic SQL, vanilla HTML/CSS). This pillar rewards students and engineers who explore the frontier of software engineering independently.

$$\begin{aligned}
P_B &= B_1 + B_2 + B_3 \\
P_B &= \min(30, B_1 + B_2 + B_3)
\end{aligned}$$

#### $B_1$: Modern / Advanced Stack Signal Breadth (Max 15 pts)
Presence of advanced, modern engineering tools (FAISS, ChromaDB, LangChain, MCP, Qdrant, Celery, Redis Queues, GraphQL, Docker, Kubernetes, Next.js App Router, FastAPI, Tailwind, PyTorch/vLLM) identified across GitHub repositories, verified dependencies, and CV text.
- $\ge 4$ distinct modern stack tools: **15 pts**
- 2–3 modern stack tools: **10 pts**
- 1 modern stack tool: **5 pts**
- 0 modern stack tools: **0 pts**

#### $B_2$: Dependency Manifest Verification (Max 8 pts)
Validates that advanced tools appear in actual project dependency manifests (`requirements.txt`, `package.json`, `go.mod`, `Cargo.toml`, `Pipfile`, `pyproject.toml`) via deep audit, rather than just appearing as aspirational text buzzwords in a CV.
- $\ge 2$ advanced libraries verified in package manifests: **8 pts**
- 1 advanced library verified in package manifest: **5 pts**
- Advanced tools mentioned in CV text only (unverified in manifest): **2 pts**
- No advanced tools detected: **0 pts**

#### $B_3$: Multi-Tier Architectural Integration (Max 7 pts)
Evaluates whether modern tools are assembled into a cohesive multi-tier system (e.g., Vector DB + LLM framework + Containerization, or Backend API + Async Worker Queue + Cache):
- $\ge 2$ complementary modern architectural categories integrated: **7 pts**
- 1 modern category isolated: **4 pts**
- Only basic curriculum tech (vanilla HTML/CSS/PHP/basic SQL): **0 pts**

---

### Pillar C: Iterative Code Craftsmanship (35 Points Max)
Distinguishes organic software creation from instantaneous copy-pasting. Autodidacts build in iterations, fixing bugs, refactoring, and committing across days and weeks.

$$\begin{aligned}
P_C &= C_1 + C_2 + C_3 \\
P_C &= \min(35, C_1 + C_2 + C_3)
\end{aligned}$$

#### $C_1$: Sustained Commit Span & Timeline (Max 15 pts)
Calculated from candidate commit dates on their primary original repositories (`commit_span_days`):
- Multi-month development ($\text{span} \ge 30$ days on primary repo): **15 pts**
- Sustained multi-week development ($14 \le \text{span} < 30$ days): **10 pts**
- One to two weeks ($7 \le \text{span} < 14$ days): **6 pts**
- Multi-day burst ($2 \le \text{span} < 7$ days): **3 pts**
- Single-day dump / 1 day ($\text{span} < 2$ days): **0 pts**

#### $C_2$: Authorship Integrity (Max 10 pts)
Percentage of total commits actually authored by the candidate in their non-fork projects:
- $\ge 80\%$ authorship: **10 pts**
- $50\% - 79\%$ authorship: **6 pts**
- $25\% - 49\%$ authorship: **3 pts**
- $< 25\%$ authorship: **0 pts**

#### $C_3$: Active Organic Cadence (Max 10 pts)
Active push rhythm in public repositories (recent active days in 90 days or total lifetime candidate commits):
- Consistent active rhythm ($\ge 8$ active days in 90d OR total candidate commits $\ge 25$): **10 pts**
- Moderate cadence ($3 - 7$ active days OR $10 - 24$ candidate commits): **6 pts**
- Low cadence ($1 - 2$ active days OR $3 - 9$ candidate commits): **3 pts**
- Zero active cadence (0 active days and $< 3$ candidate commits): **0 pts**

---

### Penalty D: Tutorial & Coursework Over-reliance (Deductions: 0 to 40 pts Max)
Direct point deductions subtracted from $P_A + P_B + P_C$.

$$P_D = \min(40, D_1 + D_2 + D_3 + D_4)$$

#### $D_1$: Generic Tutorial Clones (Deduct up to 15 pts)
Repositories matching generic tutorial archetypes (`todo`, `calculator`, `weather-app`, `tic-tac-toe`, `netflix-clone`, `spotify-clone`, `notes-app`, `counter`):
- $\ge 3$ tutorial clone repos: **-15 pts**
- 2 tutorial clone repos: **-10 pts**
- 1 tutorial clone repo: **-5 pts**
- 0 tutorial clones: **0 pts**

#### $D_2$: Single-Commit Assignment & Lab Dumps (Deduct up to 12 pts)
Repositories matching academic coursework indicators (`assignment`, `lab`, `homework`, `cs101`, `quiz`, `exam`, `coursework`) with $\le 2$ total commits:
- $\ge 2$ assignment dump repos: **-12 pts**
- 1 assignment dump repo: **-6 pts**
- 0 assignment dumps: **0 pts**

#### $D_3$: Certificate Hoarding with Zero/Minimal Original Code (Deduct up to 15 pts)
Candidate CV lists $\ge 3$ course certificates (`Coursera`, `Udemy`, `edX`, `DataCamp`, etc.), but candidate has authored $< 2$ original repositories or $< 5$ total commits:
- $\ge 3$ certificates AND 0 original repos: **-15 pts**
- $\ge 2$ certificates AND $< 5$ candidate commits: **-8 pts**
- *Exception*: If candidate has $\ge 2$ authentic original repos with $\ge 10$ commits, online courses are viewed as positive continuous learning and penalty is **0 pts**.

#### $D_4$: Sole FYP Across 4-Year Academic Tenure (Deduct up to 10 pts)
Candidate completed a 4-year degree (e.g. BSCS / B.Tech spanning 4 years) but exhibits strictly **one** singular project in their entire portfolio (their mandatory university Final Year Project), indicating zero independent development outside graduation requirements.
- 4-year degree with only 1 project (FYP only): **-10 pts**
- Otherwise: **0 pts**

---

## 3. Signal Dictionaries & Regex Compendium

### 3.1 Generic Tutorial Clone Lexicon
Case-insensitive regex matching repository names, descriptions, and CV project titles:

```python
TUTORIAL_CLONE_PATTERNS = [
    # Basic beginner utilities
    r"\btodo\b|to-do|todo-?app|todo-?list",
    r"\bcalculator\b|calc-?app",
    r"\bweather\b|weather-?app|weather-?forecast",
    r"\btic-?tac-?toe\b",
    r"\bquiz-?app\b",
    r"\bcurrency-?converter\b",
    r"\bexpense-?tracker\b",
    r"\bnotes-?app\b|note-?taking",
    r"\bclock-?app\b|stopwatch|digital-?clock",
    r"\brandom-?quote|quote-?generator",
    r"\bpassword-?generator\b",
    r"\bbmi-?calculator\b",
    r"\bportfolio-?template\b",

    # Popular YouTube / Bootcamp full-stack clones
    r"\bnetflix-?clone\b",
    r"\bspotify-?clone\b",
    r"\byoutube-?clone\b",
    r"\binstagram-?clone\b|insta-?clone",
    r"\bamazon-?clone\b",
    r"\btwitter-?clone\b|x-?clone",
    r"\bairbnb-?clone\b",
    r"\bwhatsapp-?clone\b",
    r"\buber-?clone\b",
    r"\btinder-?clone\b",
    r"\bfacebook-?clone\b",
    r"\btrello-?clone\b",
    r"\bslack-?clone\b",
    r"\bzoom-?clone\b",
]

# Distinguish standalone tutorial clones from production systems:
# e.g., 'weather-app' matches, but 'weather-satellite-telemetry-engine' is excluded.
TUTORIAL_EXCLUSION_MODIFIERS = [
    r"telemetry", r"satellite", r"radar", r"enterprise", r"pipeline",
    r"distributed", r"microservice", r"sensor", r"iot"
]
```

### 3.2 Academic Coursework & Assignment Lexicon
Identifies classroom code dumps:

```python
COURSEWORK_PATTERNS = [
    r"\bassignment(?:s|\b|-|_|\d)",
    r"\blab(?:s|\b|-|_|\d)",
    r"\bhomework\b",
    r"\bcw\d+\b",
    r"\bcs\d{3,4}\b",          # e.g. cs101, cs50, cs224n
    r"\bcourse(?:work)?\b",
    r"\bclasswork\b",
    r"\blecture(?:s|\b|-|_|\d)",
    r"\bsemester(?:s|\b|-|_|\d)",
    r"\bpractice-?repo\b",
    r"\bhello-?world\b",
    r"\btest-?repo\b",
    r"\bmy-?first-?(?:repo|project|app)\b",
]
```

### 3.3 Course & Certificate Platforms Lexicon
Identifies passive certification programs in CV text:

```python
CERTIFICATE_PLATFORMS = [
    "coursera", "udemy", "edx", "udacity", "datacamp", "simplilearn",
    "freecodecamp", "codecademy", "pluralsight", "linkedin learning",
    "great learning", "upgrad", "alison", "futurelearn", "skillshare",
    "bootcamp", "certificate of completion", "verified certificate",
    "certified associate", "course certificate"
]
```

### 3.4 Modern & Advanced Self-Driven Tech Lexicon
Tools that signal autodidactic exploration beyond standard curricula, grouped by domain:

```python
ADVANCED_TECH_DOMAINS = {
    "vector_search_rag": [
        "faiss", "chromadb", "chroma", "pinecone", "weaviate", "qdrant", "milvus",
        "langchain", "llamaindex", "rag", "retrieval augmented generation",
        "sentence-transformers", "embedding", "vector search", "reranker", "bge"
    ],
    "agentic_modern_ai": [
        "mcp", "model context protocol", "crewai", "autogen", "langgraph",
        "vllm", "ollama", "huggingface", "transformers", "lora", "fine-tuning",
        "prompt engineering", "openai api", "anthropic api", "gemini api"
    ],
    "distributed_async_infra": [
        "celery", "redis", "rabbitmq", "kafka", "temporal", "bullmq",
        "grpc", "graphql", "websockets", "event-driven", "fastapi"
    ],
    "modern_devops_containers": [
        "docker", "docker-compose", "kubernetes", "k8s", "terraform",
        "helm", "github actions", "ci/cd pipeline", "ansible", "nginx reverse proxy"
    ],
    "modern_frontend_frameworks": [
        "next.js", "nextjs", "trpc", "tailwind", "tailwindcss",
        "zustand", "tanstack query", "shadcn", "svelte", "sveltekit"
    ]
}
```

### 3.5 Live Deployment Host Providers
Regex patterns to verify live production URLs:

```python
LIVE_HOST_REGEX = re.compile(
    r"(?:https?://)?(?:[a-zA-Z0-9-]+\.)*(?:"
    r"vercel\.app|netlify\.app|render\.com|fly\.dev|railway\.app|"
    r"huggingface\.co/spaces|streamlit\.app|herokuapp\.com|pages\.dev|"
    r"github\.io|awsapprunner\.com|run\.app|"
    r"[a-zA-Z0-9-]+\.(?:dev|app|io|ai|tech|me|org|com)"
    r")(?:/[^\s)>\]\"']*)?",
    re.I
)
```

---

## 4. Verdict Labels & Badge Tiering

The final score $S_{\text{self}}$ maps to five descriptive verdicts and badge tones:

| Score Range | Verdict Label | Badge CSS Class | Candidate Reality Description |
| :---: | :--- | :---: | :--- |
| **85 – 100** | **Pure Autodidact / Independent Builder** | `badge-go` | Ships custom, original software. Independent explorer of modern stacks (RAG, Docker, FAISS, Next.js). Sustained iterative commit histories with live URLs. |
| **70 – 84** | **Strong Self-Learner** | `badge-go` | Proactive engineer with authentic non-tutorial projects. Actively explores tools outside traditional syllabus with organic commit frequency. |
| **50 – 69** | **Guided Learner / Course-Assisted** | `badge-hold` | Mixes course tutorials with some custom experiments. Relies moderately on structured curricula but demonstrates emerging problem-solving initiative. |
| **30 – 49** | **Tutorial / Coursework Dependent** | `badge-stop` | Portfolio dominated by clone apps (`todo`, `weather`, `netflix-clone`) and single-commit school homework dumps. Minimal self-driven exploration. |
| **0 – 29** | **Passive Certificate Collector / No Independent Output** | `badge-stop` | Hoards certificates from Coursera/Udemy/bootcamps with zero authentic runnable projects, or strictly a single mandatory school FYP across 4 years. |

---

## 5. Schema Contract & Database Migration

### 5.1 SQLite Columns
Add to `candidates` table:
- `self_learner_score INTEGER DEFAULT NULL`: Indexed for fast sorting and filtering.
- `self_learner_json TEXT DEFAULT NULL`: JSON-serialized dictionary detailing the 4-pillar breakdown, signals, and evidence.

```sql
ALTER TABLE candidates ADD COLUMN self_learner_score INTEGER DEFAULT NULL;
ALTER TABLE candidates ADD COLUMN self_learner_json TEXT DEFAULT NULL;
CREATE INDEX IF NOT EXISTS idx_candidates_self_learner_score ON candidates(self_learner_score);
```

### 5.2 JSON Output Schema (`self_learner_json`)
Agent B must ensure `calculate_self_learner_score()` returns a dictionary matching this strict JSON schema:

```json
{
  "total": 88,
  "verdict_label": "Pure Autodidact / Independent Builder",
  "badge_tone": "go",
  "summary_headline": "Exceptional self-directed builder with 3 original projects and verified FAISS/Celery stack.",
  "pillars": {
    "initiative": {
      "score": 32,
      "max": 35,
      "original_projects_count": 3,
      "live_demos_count": 2,
      "domain_diversity_count": 3,
      "details": [
        "Found 3 authentic original problem-solving projects: discord-bot, linkedin-scraper, rag-search",
        "Detected 2 verified live demo deployments: rag-search.vercel.app, bot.fly.dev"
      ]
    },
    "tech_exploration": {
      "score": 28,
      "max": 30,
      "modern_tools_found": ["faiss", "langchain", "celery", "docker", "fastapi"],
      "manifest_verified_tools": ["faiss-cpu", "celery", "fastapi"],
      "details": [
        "4+ modern engineering tools detected across projects",
        "Manifest verification confirmed: faiss-cpu, celery, fastapi"
      ]
    },
    "craftsmanship": {
      "score": 30,
      "max": 35,
      "max_commit_span_days": 48,
      "authorship_pct": 92.5,
      "active_cadence_level": "high",
      "details": [
        "Sustained 48-day commit span on primary repository",
        "92.5% candidate authorship across audited projects"
      ]
    },
    "overreliance_penalty": {
      "deduction": 2,
      "max_penalty": 40,
      "tutorial_repos_count": 0,
      "assignment_dumps_count": 0,
      "certificates_count": 1,
      "sole_fyp_penalty": false,
      "details": [
        "No tutorial clones or coursework dumps detected"
      ]
    }
  },
  "detected_signals": {
    "tutorial_clones": [],
    "coursework_indicators": [],
    "certificates_in_cv": ["Coursera Python Specialization"],
    "advanced_modern_stack": ["faiss", "celery", "langchain", "docker"],
    "live_deployments": ["https://rag-search.vercel.app"],
    "original_projects": ["discord-bot", "linkedin-scraper", "rag-search"]
  },
  "strengths": [
    "Independent initiative: author of 3 custom problem-solving projects.",
    "Verified modern stack: FAISS, Celery, and Docker verified in repository manifests.",
    "Iterative craftsmanship: sustained commit history across 48 days."
  ],
  "red_flags": []
}
```

---

## 6. UI Presentation Contract

### 6.1 Candidate Detail Page (`templates/candidate.html`)
Positioned prominently below the ATS Scorecard:

```html
{% set sl = c.self_learner %}
{% if sl %}
<section class="panel self-learner-panel">
  <header class="panel-head">
    <div>
      <h2>Self-Learner vs. Tutorial Follower Scorecard</h2>
      <p class="tiny muted" style="margin: 2px 0 0;">Autodidact index, independent problem-solving &amp; modern tech exploration</p>
    </div>
    <div>
      <span class="badge badge-{{ sl.badge_tone }}">{{ sl.verdict_label }}</span>
    </div>
  </header>

  <!-- Hero Score & Pillars Grid -->
  <div class="ats-hero-row">
    <div class="ats-gauge-box">
      <div class="ats-total-score">
        <span class="ats-big-num">{{ sl.total }}</span>
        <span class="ats-max-num">/ 100</span>
      </div>
      <div class="tiny muted">{{ sl.summary_headline }}</div>
    </div>

    <!-- 4 Pillars Bars -->
    <div class="ats-pillars-grid">
      <div class="ats-pillar-card">
        <div class="pillar-label-row">
          <span class="pillar-name">1. Independent Initiative</span>
          <span class="pillar-score"><strong>{{ sl.pillars.initiative.score }}</strong> / 35</span>
        </div>
        <div class="pillar-bar"><i class="pbar-fill pbar-go" style="width: {{ (sl.pillars.initiative.score / 35) * 100 }}%;"></i></div>
      </div>

      <div class="ats-pillar-card">
        <div class="pillar-label-row">
          <span class="pillar-name">2. Modern Tech Frontier</span>
          <span class="pillar-score"><strong>{{ sl.pillars.tech_exploration.score }}</strong> / 30</span>
        </div>
        <div class="pillar-bar"><i class="pbar-fill pbar-go" style="width: {{ (sl.pillars.tech_exploration.score / 30) * 100 }}%;"></i></div>
      </div>

      <div class="ats-pillar-card">
        <div class="pillar-label-row">
          <span class="pillar-name">3. Iterative Craftsmanship</span>
          <span class="pillar-score"><strong>{{ sl.pillars.craftsmanship.score }}</strong> / 35</span>
        </div>
        <div class="pillar-bar"><i class="pbar-fill pbar-go" style="width: {{ (sl.pillars.craftsmanship.score / 35) * 100 }}%;"></i></div>
      </div>

      <div class="ats-pillar-card">
        <div class="pillar-label-row">
          <span class="pillar-name">4. Tutorial Penalty</span>
          <span class="pillar-score"><strong>-{{ sl.pillars.overreliance_penalty.deduction }}</strong> / 40</span>
        </div>
        <div class="pillar-bar"><i class="pbar-fill pbar-stop" style="width: {{ (sl.pillars.overreliance_penalty.deduction / 40) * 100 }}%;"></i></div>
      </div>
    </div>
  </div>

  <!-- Signal Badges Row -->
  <div class="sl-signals-row" style="margin-top: 14px; display: flex; flex-wrap: wrap; gap: 6px;">
    {% for proj in sl.detected_signals.original_projects %}
      <span class="chip" title="Original Problem Project">🚀 {{ proj }}</span>
    {% endfor %}
    {% for live in sl.detected_signals.live_deployments %}
      <span class="chip chip-live" title="Live Deployment">🌐 {{ live }}</span>
    {% endfor %}
    {% for tech in sl.detected_signals.advanced_modern_stack %}
      <span class="chip chip-tech" title="Modern Stack Exploration">⚡ {{ tech }}</span>
    {% endfor %}
    {% for tut in sl.detected_signals.tutorial_clones %}
      <span class="chip chip-tut" style="background:#fef2f2; color:#b91c1c;" title="Tutorial Clone Detected">⚠️ {{ tut }}</span>
    {% endfor %}
  </div>
</section>
{% endif %}
```

### 6.2 Candidate Index Dashboard (`templates/index.html` & `static/index.js`)
- Table Header: Add `<th class="c-num">Self-Learner</th>` or combine into quick score badge.
- Sorting: Add `<option value="self_learner">Sort: self-learner score</option>`.
- Cell Renderer:
```javascript
function selfLearnerCell(r) {
  if (r.self_learner_score === null || r.self_learner_score === undefined) return `<span class="muted">–</span>`;
  const tone = r.self_learner_score >= 70 ? "go" : (r.self_learner_score >= 50 ? "hold" : "stop");
  return `<div class="score"><b>${r.self_learner_score}</b><span class="badge badge-${tone}">${r.self_learner_score >= 85 ? "Autodidact" : (r.self_learner_score >= 70 ? "Self-Learner" : (r.self_learner_score >= 50 ? "Guided" : "Tutorial"))}</span></div>`;
}
```

---

## 7. Edge Cases Matrix (EC-01 to EC-10)

| ID | Scenario / Edge Case | Condition Trigger | Expected Deterministic Handling | Engineering Rationale |
| :---: | :--- | :--- | :--- | :--- |
| **EC-01** | **No GitHub / Profile Not Found** | Candidate provided no GitHub link or GitHub handle returns 404. | Evaluates purely on CV text projects, verified live URLs, and certificates. Caps total score at 35 max ("Guided" / "Tutorial Dependent") because independent code craftsmanship cannot be publicly verified. Flags notice: *"No public git audit available."* | Cannot award autodidact craftsmanship without evidence. Safe fallback, no crash. |
| **EC-02** | **The 10-Certificate Collector with 0 Code** | CV contains $\ge 3$ course certificates (Coursera, Udemy, edX) with 0 original repos or $< 5$ commits. | Pillar A, B, C score 0. Penalty D fires certificate hoarding penalty (-15). Final score clamped between 0–15: `"Passive Certificate Collector / No Independent Output"` (`badge-stop`). | Directly addresses credential inflation without actual code authorship. |
| **EC-03** | **Single-Day 4-Year Academic Code Dump** | Candidate has 10+ repos, but all created/pushed on the same single date or within 24 hours (`commit_span_days <= 1`). | Pillar C awards 0 pts for commit span. Repos with names like `lab1`, `assignment2` penalized under $D_2$. Score clamped $\le 30$ pts (`badge-stop`). | Detects graduation-eve bulk upload of school homework. |
| **EC-04** | **Generic Tutorial Clone Arsenal** | GitHub has `my-todo-app`, `weather-app`, `calculator`, and `netflix-clone`. | Matches generic tutorial clone patterns. $D_1$ applies maximum -15 penalty. Pillar A original project count is 0. Score clamped $\le 35$ pts. | Clones do not indicate problem-solving ability. |
| **EC-05** | **Fork Hoarder / Zero Authorship** | 20+ public repositories, but 19 are forks and candidate authorship is $< 10\%$. | Forks are strictly excluded from Pillar A. Low authorship gives 0 pts in Pillar C ($C_2$). Score drops to $\le 25$ pts. | Merely clicking "Fork" does not make a candidate an engineer. |
| **EC-06** | **Sole FYP Across 4-Year University Tenure** | 4-year degree (e.g. 2020–2024 BSCS), but candidate portfolio shows exactly 1 project total (their mandatory Final Year Project). | $D_4$ applies -10 pt penalty for zero independent projects throughout 4 years of education. | Differentiates students who build things on weekends from students doing bare minimum graduation requirements. |
| **EC-07** | **Self-Taught Builder Without CS Degree** | Candidate has no CS degree (bootcamp or non-tech major), but has 3 original projects, verified FAISS/LangChain dependencies, live deployments, and 60 days commit span. | Receives full points for Pillars A, B, C. Zero penalties. Achieves score 88–95: `"Pure Autodidact / Independent Builder"` (`badge-go`). | Evaluates code reality over formal university pedagogy. |
| **EC-08** | **False Positive Avoidance on Legitimate Production Apps** | Candidate repo is named `weather-satellite-telemetry-engine` or `enterprise-todo-audit-service`. | Exclusion regex modifiers (`telemetry`, `enterprise`, `distributed`, `pipeline`) prevent false positive penalization as a beginner tutorial. | Prevents penalizing advanced domain tools that happen to contain root words like 'weather'. |
| **EC-09** | **Deep Manifest Verification vs. Text Buzzword Dumping** | Candidate writes "LangChain, FAISS, Docker, Kubernetes" in CV summary, but audited repos contain none of these dependencies. | Awards only 2 pts for unverified text claims. Manifest verification requires verified package entries in `requirements.txt` or `package.json`. | Prevents candidates from gaming the system by keyword stuffing their CV. |
| **EC-10** | **Live Deployment Link Extraction from Markdown** | CV mentions no URL, but repository README contains markdown links `[Live Demo](https://myapp.vercel.app)`. | Regex scans repo README excerpt and homepage for verified live hosting domains (`vercel.app`, `render.com`, `fly.dev`). Successfully awards live deployment points in $A_2$. | Rewards candidates who document and deploy their work properly. |

---

## 8. Handoff Checklist for Agent B (Developer/Coder)

1. **New Module**: Create `self_learner.py` implementing `score_self_learner(cv_text, cv_repo_links, github_json, education_tenure=None, cv_project_count=None)`.
2. **Database Migration**: In `db.py`:
   - Add `self_learner_score` and `self_learner_json` to schema and `COLUMNS`.
   - Add automated migration in `init()`.
   - Index `idx_candidates_self_learner_score`.
3. **Pipeline Integration**: In `pipeline.py`:
   - After `ats_engine` and GitHub deep audit, invoke `self_learner.score_self_learner(...)`.
   - Store `self_learner_score` and `self_learner_json` in `db.update(...)`.
4. **API & Serialization**: In `app.py`:
   - Pass `self_learner` dict parsed from `self_learner_json` into candidate detail template.
   - Include `self_learner_score` in table JSON (`_light` serializer).
5. **UI Updates**:
   - Update `templates/candidate.html` with the Self-Learner panel.
   - Update `templates/index.html` and `static/index.js` to render the score badge and sort options.
6. **Testing Suite**: Create `tests/test_self_learner.py` testing all 10 edge cases (EC-01 to EC-10) with 100% assertion coverage.
