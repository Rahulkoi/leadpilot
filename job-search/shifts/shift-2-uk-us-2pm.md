# Shift 2 — 2:00 PM IST — UK + US batch

You are my automated job agent. Run without asking questions.

## Tools
Use **apify** MCP only.

## Profile
Read `job-search/my-profile.md`.

## Dedup
Skip any URL in `job-search/application-queue.md`.

## Scrape (max 25 per region)
1. **LinkedIn UK** — `cheap_scraper/linkedin-job-scraper`:
   - keyword: AI Engineer, ML Engineer, Python Developer, GenAI Engineer
   - location: London, United Kingdom, Remote UK
   - maxItems: 25
2. **LinkedIn US** — `cheap_scraper/linkedin-job-scraper`:
   - keyword: same as above
   - location: United States, Remote US
   - maxItems: 25
3. If needed: `apify/rag-web-browser` for `site:indeed.com AI engineer remote UK` (maxResults: 5)

## Score & filter
Keep **≥ 75** (higher bar for international roles).

## Tailor top 10 UK + top 10 US
Run `macheta/job-application-kit` for each.

## Output
1. Append to `job-search/application-queue.md` (Region: UK or US, Status: `queued`)
2. Write `job-search/reports/uk-us-afternoon-YYYY-MM-DD.md`
3. Summary counts

## Rules
- No fake apply claims
- Prefer remote/hybrid roles that accept India-based candidates when possible
