#!/usr/bin/env python3
"""Score scraped jobs vs profile and emit ranked results."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

PROFILE_SKILLS = [
    "python", "fastapi", "langchain", "langgraph", "llm", "genai", "generative ai",
    "rag", "retrieval", "pytorch", "docker", "postgresql", "faiss", "chromadb",
    "huggingface", "llamaindex", "agentic", "mlops", "prompt", "embedding",
    "vector", "rest api", "aws", "gcp", "react", "streamlit", "scikit",
]

TARGET_TITLES = [
    "ai engineer", "genai", "generative ai", "llm", "ml engineer", "python",
    "fastapi", "backend", "applied ai", "agentic", "mlops", "ai ops",
    "artificial intelligence", "machine learning engineer",
]

EXCLUDE_TITLE = [
    "sap", "abap", "powerbi", "autosar", "javascript developer", "z3_fs",
    "flexplm", "telecom", "c++", "3d modeling", "virtual reality", "dsp",
    "data scientist - natural language", "manager", "architect", "lead technical",
    "staff software", "development manager", "executive", "consultant-aI integration",
    "ai training", "ai gtm", "marketing",
]

INDIA_LOCATIONS = ["bengaluru", "bangalore", "hyderabad", "noida", "delhi", "gurugram", "pune", "remote", "india"]
MIN_SALARY_LPA = 12


def parse_toon_jobs(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    # Strip markdown fence if present
    text = re.sub(r"^```toon\n", "", text)
    text = re.sub(r"\n```\s*$", "", text)
    items = []
    current = None
    for line in text.splitlines():
        if line.startswith("  - jobId:"):
            if current:
                items.append(current)
            current = {"jobId": line.split(":", 1)[1].strip().strip('"')}
        elif current is not None and line.startswith("    "):
            key, _, val = line.strip().partition(":")
            val = val.strip()
            if key.endswith("[") or re.match(r".+\[\d+\]$", key):
                key = re.sub(r"\[\d+\]$", "", key)
                current[key] = [x.strip() for x in val.split(",") if x.strip()]
            elif val.startswith('"') and val.endswith('"'):
                current[key] = val[1:-1]
            elif val in ("true", "false"):
                current[key] = val == "true"
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1]
                current[key] = [x.strip() for x in inner.split(",") if x.strip()]
            else:
                try:
                    if "." in val:
                        current[key] = float(val)
                    else:
                        current[key] = int(val)
                except ValueError:
                    current[key] = val.strip('"')
    if current:
        items.append(current)
    return items


def normalize_naukri(job: dict) -> dict:
    skills = job.get("skills", [])
    if isinstance(skills, str):
        skills = [skills]
    desc = job.get("description", "")
    text = " ".join([
        job.get("title", ""),
        job.get("companyName", ""),
        job.get("location", ""),
        job.get("experienceText", ""),
        job.get("salary", ""),
        " ".join(skills),
        desc,
    ]).lower()
    return {
        "source": "Naukri",
        "region": "India",
        "title": job.get("title", ""),
        "company": job.get("companyName", ""),
        "location": job.get("location", ""),
        "salary": job.get("salary", "Not disclosed"),
        "url": job.get("portalUrl", ""),
        "posted": job.get("createdDate", ""),
        "experience": job.get("experienceText", ""),
        "description": desc[:4000],
        "text": text,
        "skills": skills,
    }


def normalize_linkedin(job: dict, region: str) -> dict:
    desc = job.get("jobDescription", "")
    text = " ".join([
        job.get("jobTitle", ""),
        job.get("companyName", ""),
        job.get("location", ""),
        job.get("experienceLevel", ""),
        job.get("contractType", ""),
        str(job.get("salaryInfo", "")),
        desc,
    ]).lower()
    return {
        "source": "LinkedIn",
        "region": region,
        "title": job.get("jobTitle", ""),
        "company": job.get("companyName", ""),
        "location": job.get("location", ""),
        "salary": ", ".join(job.get("salaryInfo", [])) if job.get("salaryInfo") else "Not disclosed",
        "url": job.get("jobUrl", ""),
        "posted": job.get("publishedAt", job.get("postedTime", "")),
        "experience": job.get("experienceLevel", ""),
        "description": desc[:4000],
        "text": text,
        "skills": [],
    }


def parse_experience_years(exp_text: str) -> tuple[int | None, int | None]:
    if not exp_text:
        return None, None
    exp = exp_text.lower()
    m = re.search(r"(\d+)\s*[-–to]+\s*(\d+)", exp)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+)\+", exp)
    if m:
        return int(m.group(1)), None
    m = re.search(r"(\d+)", exp)
    if m:
        v = int(m.group(1))
        return v, v
    return None, None


def parse_salary_lpa(salary: str) -> float | None:
    if not salary or "not disclosed" in salary.lower():
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)", salary.lower())
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)", salary.lower())
    if m and "lac" in salary.lower():
        return float(m.group(1))
    return None


def score_job(job: dict) -> tuple[int, list[str], bool]:
    """Return score, reasons, is_new_today."""
    title = job["title"].lower()
    text = job["text"]
    reasons = []
    score = 50

    # Title relevance
    if any(t in title for t in TARGET_TITLES):
        score += 18
        reasons.append("target role title")
    if any(x in title for x in EXCLUDE_TITLE):
        score -= 35
        reasons.append("excluded role type")

    # Skill matches
    hits = [s for s in PROFILE_SKILLS if s in text]
    score += min(len(hits) * 3, 24)
    if hits:
        reasons.append(f"skills: {', '.join(hits[:6])}")

    # Strong AI signals
    for kw, pts in [
        ("langchain", 4), ("langgraph", 4), ("rag", 4), ("fastapi", 4),
        ("agentic", 3), ("llm", 3), ("genai", 3), ("pytorch", 2),
        ("faiss", 2), ("mlops", 2),
    ]:
        if kw in text:
            score += pts

    # Experience fit (4 years)
    emin, emax = parse_experience_years(str(job.get("experience", "")))
    if emin is not None:
        if emin <= 4 and (emax is None or emax >= 3):
            score += 8
            reasons.append("experience fit")
        elif emin > 8:
            score -= 12
            reasons.append("seniority gap")
        elif emax is not None and emax < 3:
            score -= 5

    # Location
    loc = job.get("location", "").lower()
    if job["region"] == "India" and any(c in loc for c in INDIA_LOCATIONS):
        score += 6
        reasons.append("India location")
    elif job["region"] == "Remote":
        if "remote" in text or "remote" in loc:
            score += 5
            reasons.append("remote")
        if "united states" in loc or ", us" in loc or "usa" in loc:
            score += 3

    # Salary floor (India)
    if job["region"] == "India":
        sal = parse_salary_lpa(str(job.get("salary", "")))
        if sal is not None:
            if sal >= MIN_SALARY_LPA:
                score += 4
            elif sal < MIN_SALARY_LPA:
                score -= 8
                reasons.append("below min salary")

    # Penalties
    if "contract" in text and job["region"] == "Remote" and "ai training" in title:
        score -= 15
    if job["company"].lower() == "alignerr":
        score -= 20
        reasons.append("contract AI training gig")

    # Freshness bonus
    posted = str(job.get("posted", ""))
    is_new = False
    if "2026-07-09" in posted or "2026-07-08" in posted or "hour" in posted.lower():
        score += 5
        is_new = True
        reasons.append("fresh posting")

    score = max(0, min(100, score))
    return score, reasons, is_new


def dedupe_jobs(jobs: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for j in jobs:
        url = j["url"].split("?")[0].rstrip("/")
        key = url or f"{j['title']}|{j['company']}"
        if key in seen:
            continue
        seen.add(key)
        out.append(j)
    return out


def load_existing_urls(queue_path: Path) -> set[str]:
    if not queue_path.exists():
        return set()
    urls = set()
    for line in queue_path.read_text().splitlines():
        m = re.search(r"https?://[^\s|]+", line)
        if m:
            urls.add(m.group(0).split("?")[0].rstrip("/"))
    return urls


def main():
    base = Path("/workspace/job-search")
    data_dir = base / "data"
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    naukri = json.loads((data_dir / f"naukri-{date}.json").read_text())
    li_india = json.loads((data_dir / f"linkedin_india-{date}.json").read_text())
    li_remote = json.loads((data_dir / f"linkedin_remote-{date}.json").read_text())

    jobs = [normalize_naukri(j) for j in naukri]
    jobs += [normalize_linkedin(j, "India") for j in li_india]
    jobs += [normalize_linkedin(j, "Remote") for j in li_remote]
    jobs = dedupe_jobs(jobs)

    existing = load_existing_urls(base / "application-queue.md")
    scored = []
    for j in jobs:
        url = j["url"].split("?")[0].rstrip("/")
        if url in existing:
            continue
        s, reasons, is_new = score_job(j)
        if s >= 72:
            scored.append({**j, "score": s, "reasons": reasons, "is_new": is_new})

  # Prioritize new postings, then score
    scored.sort(key=lambda x: (x["is_new"], x["score"]), reverse=True)

    out = {
        "scraped": {"naukri": len(naukri), "linkedin_india": len(li_india), "linkedin_remote": len(li_remote)},
        "evaluated": len(jobs),
        "matched": len(scored),
        "top20": scored[:20],
        "all_matches": scored,
    }
    out_path = base / "reports" / f"scored-{date}.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"evaluated": out["evaluated"], "matched": out["matched"], "top_score": scored[0]["score"] if scored else 0}, indent=2))


if __name__ == "__main__":
    main()
