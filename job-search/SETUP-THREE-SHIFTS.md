# 3-shift daily automation setup

Create **3 separate automations** in Cursor (Automations UI). Each runs on a schedule and uses the Apify MCP + shift prompt file.

---

## Before you start (one time)

1. **Apify** — green in Settings → Tools & MCP
2. **LoopCV** — [app.loopcv.pro](https://app.loopcv.pro) → Loop created → **Auto-Apply ON** (handles real clicking Apply on supported boards)
3. **CV** — already in `job-search/my-profile.md`
4. **Cloud agents** — Cursor → [cursor.com/dashboard](https://cursor.com/dashboard) → Cloud Agents enabled (scheduled runs use cloud, not your laptop)

---

## Create automation 1 — India morning

1. Cursor menu → **Automations** → **New automation**
2. **Name:** `Job Hunt — India 8am`
3. **Trigger:** Schedule → **Every day at 8:00 AM** (your local IST time)
4. **Tools:** enable **Use MCP server** → select **apify**
5. **Repository:** connect `sales_agent` repo (or wherever these files live)
6. **Instructions / prompt:** paste entire contents of `job-search/shifts/shift-1-india-8am.md`
7. **Save** → turn **ON**

Repeat for automation 2 and 3:

| Automation | Schedule | Prompt file |
|------------|----------|-------------|
| Job Hunt — UK/US 2pm | Daily 2:00 PM | `shifts/shift-2-uk-us-2pm.md` |
| Job Hunt — India 8pm | Daily 8:00 PM | `shifts/shift-3-india-8pm.md` |

---

## What runs automatically (realistic daily output)

| Shift | Scrapes | Tailored & queued |
|-------|---------|-------------------|
| 8am India | ~80 jobs | ~20 |
| 2pm UK/US | ~50 jobs | ~20 |
| 8pm India | ~100 jobs | ~20 |
| **Total** | **~230/day** | **~60/day** |

**LoopCV** (parallel, 24/7) applies on LinkedIn/Indeed/ATS within your free plan limits.

---

## Why not 500 + 100 + 100 applies/day?

| Limit | Reason |
|-------|--------|
| Free Apify | ~$5/month credit — 700 scrapes/day burns it in days |
| Naukri/LinkedIn | Mass apply = account ban within 1–2 days |
| Cursor/Apify | Finds and tailors — **does not click Apply** on Naukri |
| LoopCV free | ~tens of applies/month, not hundreds/day |

To scale beyond ~60/day you need **paid LoopCV + paid Apify + multiple accounts** — still risky.

---

## After first week

Check `job-search/application-queue.md` and `job-search/reports/` for queued jobs. LoopCV dashboard shows what was actually applied.
