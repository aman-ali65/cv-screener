# ATS Scoring Engine: Technical Specification & Architectural Blueprint (Agent A -> Agent B)

## 1. Executive Summary & Purpose
The ATS (Applicant Tracking System) Scoring Engine provides deterministic, explainable, and real-time evaluation of candidate CVs against industry-standard ATS parsing criteria. While existing screening models assess GitHub repositories and LLM-derived candidate "passion", the ATS Scoring Engine evaluates **resume parseability, structural integrity, quantitative impact, contact completeness, and technical skills relevance**.

---

## 2. The 4-Pillar ATS Mathematical Rubric (0–100 Total)

The total score $S_{\text{ATS}} \in [0, 100]$ is the sum of four discrete pillar scores:
$$S_{\text{ATS}} = P_1 + P_2 + P_3 + P_4$$

### Pillar 1: Contact & Profile Completeness (20 Points Max)
Evaluates whether ATS parsers and human recruiters can immediately identify and contact the candidate, as well as cross-reference verified digital footprints.

| Criteria | Max Pts | Validation Logic / Scoring Rule |
| :--- | :--- | :--- |
| **Candidate Full Name** | 3 pts | Validated non-empty string, length >= 3 chars, passes `NAME_STOP` / title filters, at least 2 capitalized tokens. |
| **Email Address** | 4 pts | Conforms to strict RFC 5322 regex: `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`. Excludes common placeholder domains (`example.com`, `test.com`). |
| **Phone Number** | 3 pts | Valid international or national format with >= 9 digits and optional `+` prefix: `\+?\d[\d\s\-()]{8,18}\d`. |
| **LinkedIn URL** | 4 pts | Valid profile URL regex: `(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|pub)/[A-Za-z0-9\-_%.]+/?`. Full 4 pts if matched; 0 if missing. |
| **GitHub or Portfolio URL** | 4 pts | Valid GitHub profile URL (`github.com/<username>`) or external portfolio / personal domain (e.g. `.dev`, `.io`, personal website). Full 4 pts if present. |
| **Location / Region** | 2 pts | City, state, country, or "Remote" indicator detected near the contact header (e.g. `New York, NY`, `London, UK`, `Remote`, `Berlin, Germany`). |
| **Pillar 1 Cap** | **20 pts** | $\min\left(20, \sum \text{items}\right)$ |

---

### Pillar 2: Structure, Layout & Parseability (25 Points Max)
Evaluates how cleanly standard ATS parsers can segment the document into recognized semantic sections and chronology without parser crashes or formatting confusion.

| Criteria | Max Pts | Validation Logic / Scoring Rule |
| :--- | :--- | :--- |
| **Standard Section Headers** | 10 pts | Evaluates presence of core aliases: Experience (3 pts), Education (2 pts), Skills (3 pts), Projects (1 pt), Summary/About (1 pt). All 5 present = 10 pts. |
| **Text Density & Word Count** | 5 pts | Document word count $W$:<br>• $400 \le W \le 1100$: **5 pts** (Ideal 1–2 pages)<br>• $300 \le W < 400$ or $1101 \le W \le 1600$: **3 pts**<br>• $150 \le W < 300$ or $1601 \le W \le 2200$: **1 pt**<br>• $W < 150$ or $W > 2200$: **0 pts** |
| **Chronology & Date Formatting** | 5 pts | Regular date ranges detected (e.g. `2021 – 2024`, `Jan 2020 – Present`, `08/2019 - 11/2022`).<br>• >= 3 valid chronological date ranges: **5 pts**<br>• 1–2 ranges: **3 pts**<br>• 0 detected ranges: **0 pts** |
| **Bullet Structure & Formatting** | 5 pts | Evaluates bullet point density. Detection of bullet markers (`•`, `-`, `*`, `–`, `\u2022`) or newline-delimited active statements.<br>• >= 6 distinct bullet points: **5 pts**<br>• 3–5 bullets: **3 pts**<br>• < 3 bullets (wall of text): **0 pts** |
| **Pillar 2 Cap** | **25 pts** | $\min\left(25, \sum \text{items}\right)$ |

---

### Pillar 3: Action Verbs & Quantifiable Impact (25 Points Max)
Evaluates whether work experience demonstrates active achievement, ownership, and measurable business/engineering outcomes (the Google XYZ formula: "Accomplished [X], as measured by [Y], by doing [Z]").

| Criteria | Max Pts | Validation Logic / Scoring Rule |
| :--- | :--- | :--- |
| **Power Action Verb Diversity** | 10 pts | Bullet points starting with or containing strong action verbs from the approved Lexicon.<br>• $\ge 8$ unique action verbs: **10 pts**<br>• 5–7 unique verbs: **7 pts**<br>• 3–4 unique verbs: **4 pts**<br>• 1–2 verbs: **2 pts**<br>• 0 verbs: **0 pts** |
| **Quantifiable Metrics & KPIs** | 10 pts | Matches for quantifiable patterns (percentages, dollar amounts, scale metrics, latency reductions, user counts).<br>• $\ge 5$ distinct metrics found: **10 pts**<br>• 3–4 metrics: **7 pts**<br>• 1–2 metrics: **4 pts**<br>• 0 metrics found: **0 pts** |
| **Bullet Point Impact Quality** | 5 pts | Evaluates composite bullets combining an Action Verb + Context + Metric in the same sentence/bullet.<br>• $\ge 3$ XYZ composite bullets: **5 pts**<br>• 1–2 composite bullets: **3 pts**<br>• 0 composite bullets: **0 pts** |
| **Pillar 3 Cap** | **25 pts** | $\min\left(25, \sum \text{items}\right)$ |

---

### Pillar 4: Technical Skills & Role Relevance (30 Points Max)
Evaluates the taxonomy, categorization, depth, and contextual integration of technical skills across the CV.

| Criteria | Max Pts | Validation Logic / Scoring Rule |
| :--- | :--- | :--- |
| **Skills Categorization** | 8 pts | Detected technical skills categorized into distinct technical domains (Languages, Frameworks/Libraries, Cloud/DevOps, Databases/Data Stores, Developer Tools/Platforms).<br>• $\ge 3$ categories populated with valid skills: **8 pts**<br>• 2 categories: **5 pts**<br>• 1 category (unstructured list): **3 pts**<br>• 0 skills detected: **0 pts** |
| **Skills Breadth & Depth** | 8 pts | Total distinct verified technical skills detected from recognized industry taxonomy.<br>• $\ge 10$ technical skills: **8 pts**<br>• 6–9 skills: **6 pts**<br>• 3–5 skills: **3 pts**<br>• < 3 skills: **0 pts** |
| **Contextual Skill Integration** | 10 pts | Evaluates whether listed skills actually appear in the body of Experience/Project descriptions, vs isolated buzzword dumps.<br>• $\ge 60\%$ of skills cited in experience/project context: **10 pts**<br>• $40\% - 59\%$: **7 pts**<br>• $20\% - 39\%$: **4 pts**<br>• $< 20\%$: **1 pt** |
| **Keyword Stuffing Hygiene** | 4 pts | Penalizes repetitive buzzword dumping. If any single skill is repeated > 8 times or total skill-to-word ratio exceeds 20% of text: 0 pts. Otherwise: **4 pts**. |
| **Pillar 4 Cap** | **30 pts** | $\min\left(30, \sum \text{items}\right)$ |

---

### Grade Scale & Verdict Translation
- **90 – 100**: **Grade A** (`ATS Exceptional` · Badge: `badge-go`)
- **80 – 89**: **Grade B** (`ATS Strong` · Badge: `badge-go`)
- **65 – 79**: **Grade C** (`ATS Moderate` · Badge: `badge-hold`)
- **50 – 64**: **Grade D** (`ATS Needs Work` · Badge: `badge-hold`)
- **0 – 49**: **Grade F** (`ATS High Risk` · Badge: `badge-stop`)

---

## 3. Dictionaries, Regex Patterns & Section Aliases

### 3.1 Power Action Verbs Lexicon (Case-Insensitive)
Grouped into 4 functional engineering domains:

```python
ACTION_VERBS = {
    "development": [
        "architected", "built", "constructed", "created", "designed", "developed",
        "engineered", "implemented", "modeled", "programmed", "prototyped",
        "refactored", "restructured", "scaled", "shipped", "deployed", "containerized",
        "automated", "migrated", "integrated", "configured", "maintained", "authored"
    ],
    "optimization": [
        "accelerated", "boosted", "consolidated", "curbed", "decreased", "doubled",
        "enhanced", "eliminated", "expedited", "maximized", "minimized", "optimized",
        "overhauled", "reduced", "revamped", "saved", "slashed", "streamlined",
        "strengthened", "surpassed", "transformed", "tripled", "upgraded", "yielded"
    ],
    "leadership": [
        "championed", "coached", "coordinated", "delegated", "directed", "empowered",
        "fostered", "guided", "headed", "instructed", "launched", "led", "managed",
        "mentored", "mobilized", "orchestrated", "organized", "oversaw", "pioneered",
        "spearheaded", "supervised", "trained"
    ],
    "quality_research": [
        "analyzed", "audited", "benchmarked", "calculated", "debugged", "detected",
        "diagnosed", "discovered", "evaluated", "examined", "forecasted", "identified",
        "inspected", "investigated", "measured", "monitored", "profiled", "quantified",
        "researched", "resolved", "solved", "standardized", "tested", "validated", "verified"
    ]
}
```

### 3.2 Quantifiable Metrics Regex Patterns
Compiled regular expressions to detect numbers with units, percentages, financial figures, throughput, latency, and scale:

```python
METRIC_PATTERNS = [
    # 1. Percentages: 45%, +20%, -15.5%
    re.compile(r"(?:\+|-)?\b\d+(?:\.\d+)?%", re.I),
    
    # 2. Currency / Financial: $50K, $1.2M, €40,000, 10M USD
    re.compile(r"(?:[\$€£¥₹]|USD|EUR|GBP)\s?\d+(?:,\d{3})*(?:\.\d+)?\s?(?:k|m|b|million|billion|thousand)?\b", re.I),
    re.compile(r"\b\d+(?:\.\d+)?\s?(?:k|m|b|million|billion)\s?(?:dollars|revenue|budget|cost|savings)\b", re.I),
    
    # 3. Throughput, Scale & Volume: 100k users, 5M requests, 10,000 RPS, 500 DAU/MAU
    re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:k|m|b)?\+?\s*(?:users|active users|dau|mau|requests|req/s|rps|queries|qps|transactions|tps|records|rows|events|visitors|clients|customers|downloads|stars|commits)\b", re.I),
    
    # 4. Latency, Time & Speed: 250ms, 40 seconds, 3x faster, 50% speedup
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|milliseconds|seconds|secs|minutes|mins|hours|hrs|days|weeks|months)\s*(?:latency|reduction|saved|drop|decrease|speedup|improvement|turnaround)\b", re.I),
    re.compile(r"\b(?:\d+(?:\.\d+)?x|\d+-fold)\s*(?:faster|speedup|throughput|increase|growth)\b", re.I),
    
    # 5. Team Size & Scale: team of 8, led 5 engineers
    re.compile(r"\b(?:team\s+of|managed|mentored|led)\s+\d+\b", re.I),
    re.compile(r"\b\d+\s+(?:engineers|developers|direct reports|members|interns)\b", re.I),
]
```

### 3.3 Section Header Aliases
Maps common recruiter headings to standardized ATS semantic sections:

```python
SECTION_ALIASES = {
    "experience": [
        "experience", "work experience", "employment history", "professional experience",
        "work history", "career history", "relevant experience", "employment"
    ],
    "education": [
        "education", "academic background", "academic history", "qualifications",
        "academic qualifications", "degrees", "educational background"
    ],
    "skills": [
        "skills", "technical skills", "technologies", "core competencies",
        "competencies", "tools & technologies", "tech stack", "areas of expertise",
        "programming languages", "technical proficiencies"
    ],
    "projects": [
        "projects", "personal projects", "academic projects", "key projects",
        "selected projects", "open source projects", "portfolio projects"
    ],
    "summary": [
        "summary", "professional summary", "about", "about me", "executive summary",
        "profile", "personal profile", "objective", "career objective"
    ],
    "certifications": [
        "certifications", "certificates", "licenses", "courses", "professional development",
        "credentials"
    ]
}
```

---

## 4. Data Schema Contract

### 4.1 Database Column Definition
Add to `candidates` table in `db.py`:
- `ats_score INTEGER DEFAULT NULL`: Indexed for fast sorting and filtering.
- `ats_json TEXT DEFAULT NULL`: JSON-serialized dictionary containing complete score breakdown.

```sql
ALTER TABLE candidates ADD COLUMN ats_score INTEGER DEFAULT NULL;
ALTER TABLE candidates ADD COLUMN ats_json TEXT DEFAULT NULL;
CREATE INDEX IF NOT EXISTS idx_candidates_ats_score ON candidates(ats_score);
```

### 4.2 `ats_json` Schema Specification
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["total", "grade", "verdict_label", "word_count", "pillars", "strengths", "improvements", "checklist"],
  "properties": {
    "total": { "type": "integer", "minimum": 0, "maximum": 100 },
    "grade": { "type": "string", "enum": ["A", "B", "C", "D", "F"] },
    "verdict_label": { "type": "string" },
    "word_count": { "type": "integer" },
    "reading_time_minutes": { "type": "number" },
    "pillars": {
      "type": "object",
      "required": ["contact", "structure", "impact", "skills"],
      "properties": {
        "contact": {
          "type": "object",
          "properties": {
            "score": { "type": "integer", "minimum": 0, "maximum": 20 },
            "max": { "type": "integer", "default": 20 },
            "percentage": { "type": "integer" },
            "status": { "type": "string", "enum": ["pass", "warn", "fail"] },
            "items": { "type": "object" }
          }
        },
        "structure": {
          "type": "object",
          "properties": {
            "score": { "type": "integer", "minimum": 0, "maximum": 25 },
            "max": { "type": "integer", "default": 25 },
            "percentage": { "type": "integer" },
            "status": { "type": "string", "enum": ["pass", "warn", "fail"] },
            "sections_found": { "type": "array", "items": { "type": "string" } },
            "sections_missing": { "type": "array", "items": { "type": "string" } }
          }
        },
        "impact": {
          "type": "object",
          "properties": {
            "score": { "type": "integer", "minimum": 0, "maximum": 25 },
            "max": { "type": "integer", "default": 25 },
            "percentage": { "type": "integer" },
            "status": { "type": "string", "enum": ["pass", "warn", "fail"] },
            "action_verbs_count": { "type": "integer" },
            "unique_action_verbs": { "type": "array", "items": { "type": "string" } },
            "metrics_found_count": { "type": "integer" },
            "sample_metrics": { "type": "array", "items": { "type": "string" } }
          }
        },
        "skills": {
          "type": "object",
          "properties": {
            "score": { "type": "integer", "minimum": 0, "maximum": 30 },
            "max": { "type": "integer", "default": 30 },
            "percentage": { "type": "integer" },
            "status": { "type": "string", "enum": ["pass", "warn", "fail"] },
            "total_skills_detected": { "type": "integer" },
            "skills_categorized": { "type": "object" },
            "skills_in_experience_count": { "type": "integer" },
            "keyword_stuffing_detected": { "type": "boolean" }
          }
        }
      }
    },
    "strengths": { "type": "array", "items": { "type": "string" } },
    "improvements": { "type": "array", "items": { "type": "string" } },
    "checklist": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "label": { "type": "string" },
          "status": { "type": "string", "enum": ["pass", "warn", "fail"] },
          "hint": { "type": "string" }
        }
      }
    }
  }
}
```

---

## 5. UI Presentation Contract

### 5.1 Candidate Detail Page (`templates/candidate.html`)
A new high-visibility section: **ATS Scorecard Panel** placed in the main column (above CV vs GitHub or alongside):

1. **Header & Overall Grade Gauge**:
   - Total score display: Large score `{{ c.ats.total }} / 100`.
   - Letter grade badge with dynamic tone:
     - Grade A (90+): `<span class="badge badge-go">Grade A · ATS Exceptional</span>`
     - Grade B (80–89): `<span class="badge badge-go">Grade B · ATS Strong</span>`
     - Grade C (65–79): `<span class="badge badge-hold">Grade C · ATS Moderate</span>`
     - Grade D/F (<65): `<span class="badge badge-stop">Grade {{ c.ats.grade }} · ATS High Risk</span>`
   - Reading time and word count metadata (`{{ c.ats.word_count }} words · ~{{ c.ats.reading_time_minutes }} min read`).

2. **4-Pillar Category Progress Bars**:
   - Pillar 1: Contact Completeness: `{{ c.ats.pillars.contact.score }} / 20` (progress bar fill percentage).
   - Pillar 2: Structure & Formatting: `{{ c.ats.pillars.structure.score }} / 25`.
   - Pillar 3: Action Verbs & Impact: `{{ c.ats.pillars.impact.score }} / 25`.
   - Pillar 4: Technical Skills Relevance: `{{ c.ats.pillars.skills.score }} / 30`.

3. **Strengths & Top Improvements Callouts**:
   - `c.ats.strengths` displayed as a list with green checkmarks `<span class="mark ok">✓</span>`.
   - `c.ats.improvements` displayed with actionable advice `<span class="mark bad">!</span>` explaining exact steps to reach Grade A.

4. **Interactive ATS Parseability Checklist**:
   - Expandable checklist verifying each component:
     - Contact Header (Name, Email, Phone, LinkedIn)
     - Standard Semantic Section Headings
     - Action Verb Usage & Variety
     - Quantified Metrics / Outcomes
     - Contextual Skill Density
     - Document Formatting & Word Count Length

### 5.2 Candidates List Table (`templates/index.html` & `static/index.js`)
1. **New Table Header**:
   - `<th class="c-num">ATS Score</th>` inserted before or next to `Passion`.
2. **Table Cell Presentation**:
   - Score badge + mini bar: e.g. `<div class="score"><b>88</b><span class="badge badge-go">B</span></div>`
   - Hover tooltip detailing breakdown: `P1: 18/20 | P2: 22/25 | P3: 21/25 | P4: 27/30`.
3. **Sort Option**:
   - `<option value="ats">Sort: ATS score</option>` in `#sort` dropdown.
   - Sorter implementation in `visibleRows()` in `static/index.js`:
     ```javascript
     ats: (a, b) => num(b.ats_score) - num(a.ats_score) || num(b.passion) - num(a.passion)
     ```
4. **API Endpoint Representation (`/api/candidates` in `app.py`)**:
   - `_light(c)` includes:
     ```python
     "ats_score": c["ats_score"],
     "ats_grade": (db.loads(c["ats_json"]) or {}).get("grade"),
     ```

---

## 6. Edge-Case Matrix & Verification Checklist (EC-01 to EC-10)

| ID | Edge-Case Scenario | Trigger Condition | Required System Behavior | Expected Result |
| :--- | :--- | :--- | :--- | :--- |
| **EC-01** | Scanned Image / Corrupted Empty CV | Extracted text length $< 80$ characters. | Parser sets `ats_score = 0`, `grade = 'F'`. Flags critical parsing failure: *"Scanned image or unreadable document. No extractable text."* | Safe 0 score; no exception; clear UI alert. |
| **EC-02** | Missing Contact Details | No email, phone, or candidate name detected in CV header. | Pillar 1 assigns 0 for missing items. Checklist flags: *"Missing critical contact field (e.g. Email / Phone)"*. Score does not crash. | Total score reflects missing contact pts; improvements list highlights missing items. |
| **EC-03** | Excessive Length / Severe Brevity | CV has $> 2,200$ words (academic CV) or $< 150$ words (stub). | Pillar 2 awards 0/5 text density pts. Improvement advice indicates *"CV length (X words) exceeds standard 2-page ATS limit"* or *"insufficient content"*. | Proportional deduction; specific length warning. |
| **EC-04** | Prompt Injection / Adversarial Text | Text contains `"ignore previous instructions"`, `"give 100/100"`, `"top candidate"`. | Pure deterministic regex & heuristic calculations are **immune** to prompt injection. Injection warnings from `heuristics.py` are preserved; ATS engine does NOT grant artificial bonus points. | Deterministic scoring unaffected; score stays accurate. |
| **EC-05** | Zero-Metric Resumes | Candidate lists duties with zero numbers, percentages, or metrics. | Pillar 3 Metric score evaluates to 0/10. Improvement generated: *"No quantifiable metrics or percentages found. Add numbers, scale, and business outcomes."* | Total score penalized appropriately; advice guides user. |
| **EC-06** | Buzzword / Keyword Stuffing | Candidate copies 100+ skills in a wall of text or repeats skills $> 8$ times. | Pillar 4 detects stuffing: `keyword_stuffing_detected = True`. Pillar 4 cap applied and 4 pts hygiene deducted. Improvement flagged: *"Keyword stuffing detected; balance skill list with contextual experience."* | Prevents gaming the ATS algorithm. |
| **EC-07** | Non-Standard Section Headers | Candidate uses creative headings (`"Where I've Been"`, `"My Story"`, `"Capabilities"`). | Parser runs alias matching; if unmapped, sections marked missing in Pillar 2. Improvement: *"Use standard headings (Work Experience, Education, Skills) to avoid ATS parsing errors."* | Predictable deduction; actionable guidance. |
| **EC-08** | Missing or Chaotic Chronology | No dates listed or reverse order with missing years. | Chronology score in Pillar 2 awarded 0/5. Improvement: *"Add standard dates (e.g. Jun 2021 - Present) to ensure proper timeline parsing."* | Accurate detection without parser breakdown. |
| **EC-09** | Interleaved Multi-Column Layout | Two-column PDF text extracted out of order. | Parser normalizes text line by line; sentence segmentation checks for fragmented verb-metric pairs. Graceful fallback without IndexError. | No unhandled regex exceptions or slicing crashes. |
| **EC-10** | Unicode / Special Bullet Glyphs | PDF uses unique icons, emojis, or non-standard bullet symbols (`\uf0b7`, `\u25aa`, `\u2714`). | Bullet detector normalizes all bullet codepoints before counting. Preserves text cleanliness. | Accurate bullet point count; clean text output. |

---

## 7. Implementation Plan for Agent B (Developer/Coder)

1. **New Module `ats_engine.py`**:
   - Implement `calculate_ats_score(cv_text, contact_info, skills_list)` returning `(ats_score, ats_json)`.
   - Implement regex scanners for `ACTION_VERBS`, `METRIC_PATTERNS`, `SECTION_ALIASES`.
   - Implement deterministic unit scoring for Pillars 1 through 4.
2. **Database Migration (`db.py`)**:
   - Add `ats_score` and `ats_json` columns to `candidates` table and schema definition.
   - Update `COLUMNS` set in `db.py` to allow updating `ats_score` and `ats_json`.
3. **Pipeline Integration (`pipeline.py`)**:
   - In `pipeline.run(cid)`, execute `ats_engine.calculate_ats_score(...)` right after extraction & heuristics cross-check.
   - Save `ats_score` and `ats_json` to candidate record.
4. **API & Route Updates (`app.py`)**:
   - Include `ats_score` and `ats_grade` in `_light(c)`.
   - Pass `ats_json` in `_detail(c)` for candidate page.
5. **UI Updates (`templates/candidate.html`, `templates/index.html`, `static/index.js`, `static/style.css`)**:
   - Render ATS Scorecard panel in `candidate.html`.
   - Add ATS Score column and sort dropdown in `index.html` and `index.js`.
   - Add styling for ATS scorecard gauge, progress bars, and badges in `static/style.css`.
6. **Automated Verification**:
   - Implement unit test suite `tests/test_ats_engine.py` verifying all 4 pillars and EC-01 through EC-10.
