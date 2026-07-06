# ONE prompt — paste into Cursor Agent (after filling my-profile.md)

You are my job search agent. Use **apify-jobs** MCP tools only.

## Step 1 — Read my profile
Open `@job-search/my-profile.md` for CV, roles, cities, and filters.

## Step 2 — Scrape jobs (free tier: max 15 per board)
1. **Naukri** — actor `blackfalcondata/naukri-jobs-feed`:
   - keyword from my profile
   - location: Bangalore (or my cities)
   - max 15 jobs
2. **LinkedIn** — actor `cheap_scraper/linkedin-job-scraper`:
   - keyword array from my profile
   - location: Bangalore, India
   - max 15 jobs

## Step 3 — Score each job vs my CV (0–100)
Keep only score ≥ 70. Remove duplicates.

## Step 4 — Tailor top 5
Actor `macheta/job-application-kit` for each:
- resumeText = my CV
- jobDescription = full JD
- targetRole = job title

## Step 5 — Save report
Write `job-search/report-TODAY.md` with table:

| Score | Title | Company | Salary | Apply URL | Ready? |

For top 5 include tailored bullets + 3-line cover letter.

## Rules
- Max 15 jobs per board (save Apify credits)
- Do NOT claim you submitted applications — Apify finds and tailors only
- Tell me to apply via LoopCV auto-apply or click the links myself
