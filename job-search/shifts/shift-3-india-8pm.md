# Shift 3 — 8:00 PM IST — India evening + remote worldwide

You are my automated job agent. Run without asking questions.

## Tools
Use **apify** MCP only.

## Profile
Read `job-search/my-profile.md`.

## Dedup
Skip URLs in `job-search/application-queue.md`.

## Scrape
1. **Naukri** — fresh keywords + `freshness: 1` or last 24h if supported, maxJobs: 40
2. **LinkedIn India** — maxItems: 40, focus on jobs posted in last 24 hours
3. **LinkedIn Remote** — keyword: Remote AI Engineer Python, location: Worldwide, maxItems: 20

## Score & filter
Keep **≥ 72**. Prioritize jobs not seen in morning shift (new postings).

## Tailor top 20
`macheta/job-application-kit` for each.

## Output
1. Append to `job-search/application-queue.md`
2. Write `job-search/reports/india-evening-YYYY-MM-DD.md`
3. End with daily totals across all 3 shifts if prior reports exist today

## Rules
- No duplicate URLs
- Do not claim applications were submitted
