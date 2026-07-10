#!/usr/bin/env python3
"""Score scraped jobs for India evening shift."""
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path("/home/ubuntu/.cursor/projects/workspace/agent-tools")


def parse_value(v: str):
    if v.startswith('"') and v.endswith('"'):
        return v[1:-1]
    if v.isdigit():
        return int(v)
    return v


def parse_toon_file(path: Path) -> list[dict]:
    text = path.read_text()
    text = re.sub(r"^```toon\n", "", text)
    text = re.sub(r"\n```$", "", text)
    items, current = [], None
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("datasetId:") or re.match(r"items\[\d+\]:", line.strip()):
            i += 1
            continue
        if line.startswith("  - "):
            if current:
                items.append(current)
            current = {}
            rest = line[4:]
            if ":" in rest:
                k, v = rest.split(":", 1)
                current[k.strip()] = parse_value(v.strip())
            i += 1
            continue
        if line.startswith("    ") and current is not None:
            rest = line.strip()
            if rest.endswith(":"):
                list_key = rest[:-1]
                list_items = []
                current[list_key] = list_items
                i += 1
                while i < len(lines) and lines[i].startswith("      - "):
                    list_items.append(parse_value(lines[i][8:].strip()))
                    i += 1
                continue
            if ":" in rest:
                k, v = rest.split(":", 1)
                current[k.strip()] = parse_value(v.strip())
            i += 1
            continue
        i += 1
    if current:
        items.append(current)
    return items


def norm_naukri(j: dict) -> dict:
    skills = j.get("skills", []) or []
    skills_text = " ".join(skills) if isinstance(skills, list) else str(skills)
    desc = j.get("description", "") or ""
    return {
        "source": "Naukri",
        "title": j.get("title", ""),
        "company": j.get("companyName", ""),
        "location": j.get("location", ""),
        "salary": j.get("salary", "") or "Not disclosed",
        "experience": j.get("experienceText", ""),
        "url": j.get("portalUrl", ""),
        "description": desc,
        "posted": j.get("createdDate", ""),
        "region": "India",
        "text": f"{j.get('title', '')} {desc} {skills_text}".lower(),
    }


def norm_li(j: dict, region: str) -> dict:
    desc = j.get("jobDescription", "") or ""
    sal = j.get("salaryInfo")
    return {
        "source": "LinkedIn",
        "title": j.get("jobTitle", ""),
        "company": j.get("companyName", ""),
        "location": j.get("location", ""),
        "salary": sal if isinstance(sal, str) and sal else "Not disclosed",
        "experience": str(j.get("yearsOfExperience", "")),
        "url": j.get("applyUrl") or j.get("jobUrl", ""),
        "description": desc,
        "posted": j.get("postedTime") or j.get("publishedAt", ""),
        "region": region,
        "text": f"{j.get('jobTitle', '')} {desc}".lower(),
    }


CORE_SKILLS = {
    "python": 8,
    "fastapi": 10,
    "langchain": 10,
    "langgraph": 10,
    "rag": 10,
    "llm": 8,
    "genai": 10,
    "generative ai": 10,
    "pytorch": 8,
    "faiss": 8,
    "vector": 6,
    "embedding": 6,
    "docker": 5,
    "postgresql": 4,
    "agent": 8,
    "agentic": 10,
    "huggingface": 6,
    "ollama": 5,
    "mlops": 6,
    "fine-tun": 6,
    "lora": 5,
    "retrieval": 7,
    "prompt": 5,
    "fast api": 10,
    "ai engineer": 8,
    "gen ai": 8,
    "machine learning": 5,
    "nlp": 5,
    "transformer": 5,
    "mcp": 6,
    "langfuse": 5,
}
TARGET_ROLES = [
    "ai engineer",
    "genai",
    "gen ai",
    "ml engineer",
    "python",
    "fastapi",
    "llm",
    "rag",
    "agentic",
    "agent developer",
]
NEGATIVE = [
    "salesforce",
    "sap abap",
    ".net only",
    "php only",
    "wordpress",
    "data entry",
    "manual testing only",
    "freshers only",
    "intern only",
    "gtm engineer",
    "business development",
    "recruiter",
    "angular only",
    "react native only",
]
SALARY_RE = re.compile(r"(\d+)\s*(?:-|to)\s*(\d+)\s*lpa", re.I)


def parse_exp(text: str):
    m = re.search(r"(\d+)\s*(?:to|-)\s*(\d+)\s*years?", text, re.I)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+)\+?\s*years?", text, re.I)
    if m:
        v = int(m.group(1))
        return v, v
    return None, None


def is_fresh(posted: str) -> bool:
    p = str(posted).lower()
    if "2026-07-10" in p or "2026-07-09" in p:
        return True
    return any(x in p for x in ["hour", "today", "1 day", "just now", "few hours", "24"])


def score_job(j: dict) -> int:
    text = j["text"]
    title = j["title"].lower()
    score = 42

    ai_title = any(
        r in title
        for r in [
            "ai ",
            " ai",
            "genai",
            "gen ai",
            "llm",
            "ml engineer",
            "machine learning",
            "agent",
            "rag ",
            "python",
            "fastapi",
        ]
    )
    if not ai_title:
        score -= 18

    role_hits = sum(1 for r in TARGET_ROLES if r in title or r in text[:600])
    score += min(role_hits * 3, 12)

    skill_pts = sum(pts for skill, pts in CORE_SKILLS.items() if skill in text)
    score += min(skill_pts, 24)

    loc = j["location"].lower()
    if any(
        x in loc
        for x in [
            "noida",
            "bangalore",
            "bengaluru",
            "hyderabad",
            "remote",
            "india",
            "gurugram",
            "gurgaon",
            "pune",
        ]
    ):
        score += 4
    if j["region"] == "Remote" and "remote" in text:
        score += 2

    emin, emax = parse_exp(f"{j.get('experience', '')} {text[:400]}")
    if emin is not None:
        if emin <= 4 <= (emax or emin):
            score += 8
        elif emin <= 5 and (emax or emin) >= 3:
            score += 4
        elif emin > 7:
            score -= 14
        elif (emax or emin) < 2 and emin == 0:
            score -= 3

    m = SALARY_RE.search(str(j.get("salary", "")).lower())
    if m:
        low = int(m.group(1))
        score += 5 if low >= 12 else (-8 if low < 8 else 0)

    off_target_title = [
        "devops",
        "quality engineer",
        "qa ",
        "site reliability",
        "sre",
        "dotnet",
        ".net",
        "angular",
        "cloud trainer",
        "trainer",
        "manager -",
        "business analyst",
        "data analyst",
        "frontend only",
        "android",
        "ios ",
    ]
    for bad in off_target_title:
        if bad in title and not any(x in title for x in ["ai", "ml", "gen", "llm", "agent"]):
            score -= 20

    for neg in NEGATIVE:
        if neg in text:
            score -= 6

    if is_fresh(j.get("posted", "")):
        score += 3

    if ai_title and skill_pts >= 20:
        score += 6

    return max(0, min(100, score))


def load_queue_urls() -> set[str]:
    urls = set()
    q = ROOT / "application-queue.md"
    if not q.exists():
        return urls
    for line in q.read_text().splitlines():
        if "http" in line:
            for m in re.findall(r"https?://[^\s|)]+", line):
                urls.add(m.split("?")[0].rstrip("/"))
    return urls


def main():
    naukri = parse_toon_file(TOOLS / "d1c6bc45-8344-4f1a-87c6-765747dff168.txt")
    li_india = parse_toon_file(TOOLS / "9ee846d9-5fec-41b8-8737-d14480f5eaf1.txt")
    li_remote = parse_toon_file(TOOLS / "84ec5b38-deac-42aa-8d17-4f936da3e271.txt")

    jobs = [norm_naukri(j) for j in naukri]
    jobs += [norm_li(j, "India") for j in li_india]
    jobs += [norm_li(j, "Remote") for j in li_remote]

    queue_urls = load_queue_urls()
    seen: set[str] = set()
    seen_title_co: set[str] = set()
    unique = []
    for j in jobs:
        u = j["url"].split("?")[0].rstrip("/")
        tc = f"{j['title'].lower()}|{j['company'].lower()}"
        if not u or u in seen or u in queue_urls or tc in seen_title_co:
            continue
        seen.add(u)
        seen_title_co.add(tc)
        j["url"] = u
        j["score"] = score_job(j)
        j["fresh"] = is_fresh(j.get("posted", ""))
        unique.append(j)

    matched = [j for j in unique if j["score"] >= 72]
    matched.sort(key=lambda x: (-x["fresh"], -x["score"], x["source"]))
    top20 = matched[:20]

    out = {
        "date": str(date.today()),
        "scraped": len(unique),
        "matched": len(matched),
        "fresh_matched": sum(1 for j in matched if j["fresh"]),
        "top20": top20,
        "all_matched": matched,
        "stats": {
            "naukri": len(naukri),
            "li_india": len(li_india),
            "li_remote": len(li_remote),
        },
    }
    out_path = ROOT / "scripts" / "scored_jobs.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(json.dumps({"scraped": out["scraped"], "matched": out["matched"], "top20": len(top20)}, indent=2))


if __name__ == "__main__":
    main()
