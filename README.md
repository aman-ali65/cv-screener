# CV Screener

Drop in a pile of CVs. For each one the app:

1. reads the CV (PDF, DOCX, TXT) and pulls out the GitHub and LinkedIn links, including links that are only clickable text in the PDF,
2. fetches the candidate's real GitHub activity (original repos vs forks, last push, active days, READMEs, live demos),
3. checks what the CV **claims** against what GitHub **shows** (skills, linked repos, name, email) in plain code, no AI,
4. asks Gemini for a CV summary, a "passion for building" score, a CV-vs-GitHub verdict, red flags and interview questions,
5. lets you decide (Shortlist / Maybe / Reject), take notes, compare candidates and export to CSV.

LinkedIn cannot be read automatically (it blocks scraping), so each profile opens in your browser for a manual look.
There is an "I've looked at it" tick so you can track which ones you checked.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then fill in the two keys
python app.py
```

Open http://127.0.0.1:5000

| Key | Why |
| --- | --- |
| `GEMINI_API_KEY` | Needed for summaries, scoring and the verdict. Get one at [Google AI Studio](https://aistudio.google.com/). |
| `GITHUB_TOKEN` | Strongly recommended. Without it GitHub allows 60 requests/hour (about 6 candidates). With it, 5,000/hour. A token with no scopes is enough. |
| `GEMINI_MODEL` | Optional. Defaults to `gemini-2.5-flash`. |

## How to use it well

- Write a few lines under **Role & setup** about what you want (team, stack, what "passion" means to you). It is sent with every CV.
- Sort by passion, then read the **CV vs GitHub** panel on each candidate. A green tick means GitHub backs the claim up. No evidence is **not** proof of lying: work can be private or hosted elsewhere.
- Use keys `1` / `2` / `3` on a candidate page to shortlist / maybe / reject, and tick "Go to the next candidate after deciding" to move quickly through the pile.
- If the GitHub username was missed or wrong, fix it in the right-hand panel and press **Save and re-run**.
- The AI's suggested decision is only a hint. You make the call, especially on borderline CVs.

## Notes

- Everything is stored locally in `data/` (SQLite database plus the uploaded CV files). Delete the folder to start fresh.
- CV text and GitHub data are sent to the Google Gemini API for analysis. Tell candidates if your policy requires it.
- The app checks CVs for text aimed at AI screeners (for example hidden "ignore previous instructions") and warns you on that candidate's page.
- It only listens on `127.0.0.1`, so it is not reachable from other machines.

## Files

```
app.py            Flask routes, background worker, JSON API
pipeline.py       Per-candidate pipeline (extract -> GitHub -> cross-check -> Gemini)
extract.py        CV text and link extraction
github_client.py  GitHub API profile builder
analyzer.py       Plain-code cross-check + structured Gemini evaluation
db.py             SQLite storage
templates/, static/   UI
```
