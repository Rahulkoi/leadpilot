#!/usr/bin/env python3
"""Score, dedupe, and rank scraped jobs for evening shift."""
import json
import re
import sys
from pathlib import Path

TARGET_ROLES = [
    "ai engineer", "genai", "generative ai", "llm", "ml engineer",
    "python", "fastapi", "rag", "machine learning", "mlops", "ai/ml",
]
CORE_SKILLS = [
    "python", "fastapi", "langchain", "langgraph", "llama", "pytorch", "rag",
    "faiss", "chromadb", "llm", "genai", "generative", "docker", "postgresql",
    "agent", "huggingface", "embedding", "vector", "ml", "ai",
]
LOCATIONS_INDIA = [
    "noida", "bangalore", "bengaluru", "hyderabad", "gurugram", "gurgaon",
    "pune", "mumbai", "delhi", "ncr", "india", "remote", "chennai",
]
EXCLUDE_PATTERNS = [
    "intern", "fresher", "0-1 year", "0 to 1", "campus", "graduate trainee",
    "business development", "recruiter only", "non-tech", "java only",
    "only java", ".net developer", "php developer", "wordpress",
    "manual testing", "qa engineer only", "sales executive",
]
def normalize_url(url: str) -> str:
    if not url:
        return ""
    url = url.strip().split("?")[0].rstrip("/")
    url = url.replace("www.", "").replace("in.linkedin.com", "linkedin.com")
    return url.lower()


MORNING_URLS = {
    normalize_url(u)
    for u in re.findall(
        r"https?://[^\s\)|]+",
        Path("/workspace/job-search/report-TODAY.md").read_text(encoding="utf-8"),
    )
}


def score_job(title, company, location, description, salary, exp_min, exp_max, region):
    title_l = (title or "").lower()
    desc_l = (description or "").lower()[:8000]
    loc_l = (location or "").lower()
    combined = f"{title_l} {desc_l} {company or ''}".lower()
    score = 50

    role_hits = sum(1 for r in TARGET_ROLES if r in title_l)
    score += min(role_hits * 8, 24)

    skill_hits = sum(1 for s in CORE_SKILLS if s in combined)
    score += min(skill_hits * 3, 21)

    if exp_min is not None:
        try:
            emin = int(exp_min)
            if emin > 6:
                score -= 15
            elif emin <= 4:
                score += 5
        except (TypeError, ValueError):
            pass
    if exp_max is not None:
        try:
            emax = int(exp_max)
            if emax < 3:
                score -= 20
        except (TypeError, ValueError):
            pass

    if region == "India":
        if any(l in loc_l for l in LOCATIONS_INDIA) or "remote" in loc_l:
            score += 8
    elif region == "Remote":
        if "remote" in loc_l or "worldwide" in loc_l or "united states" in loc_l:
            score += 8

    sal = (str(salary) if salary else "").lower()
    if "lpa" in sal or "lacs" in sal or "lakhs" in sal:
        nums = re.findall(r"(\d+)\s*(?:-|to)\s*(\d+)", sal)
        if nums:
            lo, hi = map(int, nums[0])
            if hi >= 12:
                score += 5
            elif hi < 8:
                score -= 10

    for pat in EXCLUDE_PATTERNS:
        if pat in combined:
            score -= 12

    if any(x in title_l for x in ["genai", "generative ai", "llm", "rag", "ai engineer", "ai/ml"]):
        score += 6

    # Evening shift: boost jobs posted today (from scrape freshness filter)
    score += 3

    return max(0, min(100, score))


def parse_toon_items(text: str) -> list[dict]:
    """Parse Apify MCP TOON dataset output into list of dicts."""
    text = re.sub(r"^```toon\n|```$", "", text, flags=re.MULTILINE)
    chunks = re.split(r"\n(?=  - \w+:)", text)
    items = []
    for chunk in chunks:
        if not chunk.strip() or chunk.strip().startswith("datasetId:") or chunk.strip().startswith("items["):
            continue
        current = {}
        for line in chunk.splitlines():
            m = re.match(r"^\s+-\s+(\w+):\s*(.*)$", line)
            if not m:
                m = re.match(r"^\s+(\w+):\s*(.*)$", line)
            if not m:
                continue
            k, v = m.group(1), m.group(2).strip()
            if v.startswith('"') and v.endswith('"'):
                v = v[1:-1]
            if v == "[]":
                v = ""
            current[k] = v
        if current:
            items.append(current)
    return items


def load_jobs():
    base = Path("/workspace/job-search/data")
    base.mkdir(parents=True, exist_ok=True)
    jobs = []

    naukri_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    li_india_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    li_remote_path = Path(sys.argv[3]) if len(sys.argv) > 3 else None

    files = [
        (naukri_path, "Naukri", "India", "portalUrl", "title", "companyName"),
    ]
    # Fallback: read from stdin JSON if provided
    if not naukri_path:
        return []

    for path, source, region, url_key, title_key, company_key in files:
        text = path.read_text(encoding="utf-8")
        for it in parse_toon_items(text):
            url = it.get(url_key, "")
            if normalize_url(url) in MORNING_URLS:
                continue
            jobs.append({
                "title": it.get(title_key, ""),
                "company": it.get(company_key, ""),
                "location": it.get("location", ""),
                "salary": it.get("salary") or "Not disclosed",
                "url": url,
                "description": (it.get("description") or "")[:6000],
                "exp_min": it.get("minimumExperience"),
                "exp_max": it.get("maximumExperience"),
                "source": source,
                "region": region,
                "posted": it.get("createdDate", ""),
            })

    for path, region in [(li_india_path, "India"), (li_remote_path, "Remote")]:
        if not path:
            continue
        text = path.read_text(encoding="utf-8")
        for it in parse_toon_items(text):
            url = it.get("jobUrl", "")
            if normalize_url(url) in MORNING_URLS:
                continue
            sal = it.get("salaryInfo", "Not disclosed")
            if sal in ("[]", ""):
                sal = "Not disclosed"
            jobs.append({
                "title": it.get("jobTitle", ""),
                "company": it.get("companyName", ""),
                "location": it.get("location", ""),
                "salary": sal,
                "url": url,
                "description": (it.get("jobDescription") or "")[:6000],
                "exp_min": None,
                "exp_max": None,
                "source": "LinkedIn",
                "region": region,
                "posted": it.get("postedTime", ""),
            })
    return jobs


if __name__ == "__main__":
    jobs = load_jobs()
    seen = set()
    scored = []
    for j in jobs:
        nu = normalize_url(j["url"])
        if not nu or nu in seen:
            continue
        seen.add(nu)
        j["score"] = score_job(
            j["title"], j["company"], j["location"], j["description"],
            j["salary"], j.get("exp_min"), j.get("exp_max"), j["region"],
        )
        if j["score"] >= 72:
            scored.append(j)

    scored.sort(key=lambda x: (-x["score"], x["title"]))
    out = Path("/workspace/job-search/data/scored-evening.json")
    out.write_text(json.dumps(scored, indent=2), encoding="utf-8")
    print(f"Total raw: {len(jobs)}, unique: {len(seen)}, scored>=72: {len(scored)}")
    for j in scored[:25]:
        print(f"{j['score']:3d} | {j['title'][:50]:50s} | {j['company'][:25]:25s} | {j['region']}")
