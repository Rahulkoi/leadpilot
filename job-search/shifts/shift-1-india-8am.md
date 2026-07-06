# Shift 1 — 8:00 AM IST — India batch

You are my automated job agent. Run without asking questions.

## Tools
Use **apify** MCP only (`call-actor`, `get-dataset-items`).

## Profile
Read `job-search/my-profile.md` for CV and keywords.

## Dedup
Read `job-search/application-queue.md`. **Never** process a job whose Apply URL is already listed.

## Scrape (India — max 40 per source to save credits)
1. **Naukri** — `blackfalcondata/naukri-jobs-feed`:
   - searchQueries: all keywords from profile
   - location: Noida, Bangalore, Hyderabad, Remote
   - maxJobs: 40
2. **LinkedIn India** — `cheap_scraper/linkedin-job-scraper`:
   - keyword: profile keywords
   - location: India, Noida, Bangalore
   - maxItems: 40

## Score & filter
- Score 0–100 vs my CV. Keep **≥ 72** only.
- Remove duplicates and jobs already in application-queue.

## Tailor top 20
For top 20 by score, run `macheta/job-application-kit` (resumeText + jobDescription + targetRole).

## Output
1. Append new rows to `job-search/application-queue.md` (Status: `queued`)
2. Write `job-search/reports/india-morning-YYYY-MM-DD.md` with tailored bullets + cover lines + apply URLs
3. Summary: scraped / matched / queued counts

## Rules
- Do not claim you clicked Apply on Naukri/LinkedIn
- If Apify credits low, reduce to 20 per source and note in report
- Commit nothing to git
