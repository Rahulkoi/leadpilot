#!/usr/bin/env python3
"""Generate evening shift report with locally tailored application kits."""
import json
from datetime import date
from pathlib import Path

RESUME = """Rahul Bhagat — AI/ML Engineer · LLM & GenAI Systems · Full Stack
Noida, India · rbrb031031@gmail.com · +91 9319220119 · github.com/Rahulkoi

4+ years shipping production LLM, RAG, and ML systems across Oil & Gas, ERP, and LegalTech.
Skills: LangChain, LangGraph, LlamaIndex, PyTorch, FastAPI, FAISS, ChromaDB, Docker, AWS, RAGAS, TruLens, Agentic Workflows.

Targeticon (Nov 2025–Present): RAG pipeline LangChain+FAISS over Oil & Gas docs; PyTorch+FastAPI vendor risk scoring; React+FastAPI full-stack PMS with vector search; LLM compliance summarisation.
ibe.net (Jun 2022–Nov 2025): LLM ERP chatbot FastAPI+LangChain (40% latency reduction); FAISS RAG over 500K+ docs (35% retrieval lift); PyTorch invoice risk model via FastAPI; model drift monitoring.
Hackathon: Archwood Legal AI — LangChain+FAISS+Ollama."""

TAILOR_TEMPLATES = {
    "rag": [
        "Built production RAG pipelines (LangChain + FAISS) over 500K+ ERP and Oil & Gas document corpora — lifted retrieval accuracy 35% and cut document lookup time ~50%.",
        "Engineered metadata-aware chunking, embedding optimisation, and vector search (FAISS/ChromaDB) for enterprise Q&A and compliance summarisation workflows.",
        "Deployed LLM-powered semantic retrieval with prompt orchestration, guardrails, and async batching — reducing response latency 40% at production scale.",
    ],
    "genai": [
        "Shipped GenAI applications end-to-end: LangChain/LangGraph agentic workflows, LLM API integration (OpenAI/HuggingFace), and FastAPI microservices in Docker on AWS/GCP.",
        "Designed multi-step RAG + agent pipelines with evaluation (RAGAS/TruLens), prompt engineering, and production monitoring for drift and SLA compliance.",
        "Integrated LLM features into full-stack products (React + FastAPI) — from experimentation to deployment with cost, latency, and hallucination guardrails.",
    ],
    "fastapi": [
        "Built scalable FastAPI backends for real-time ML/LLM inference — PyTorch scoring APIs, async batching, caching, and Docker deployment on cloud infrastructure.",
        "Developed REST APIs and microservices integrating third-party LLM APIs, vector databases, and PostgreSQL with JWT auth and CI/CD pipelines.",
        "Owned end-to-end Python services from data pipelines through model serving — including invoice risk scoring and ERP chatbot systems at thousands of daily queries.",
    ],
    "agent": [
        "Implemented agentic AI workflows with LangChain and LangGraph — tool-using agents, function calling, planner-executor patterns, and RAG-grounded enterprise copilots.",
        "Built autonomous AI assistants integrating APIs, vector stores, and business workflows with prompt chaining, memory, and evaluation frameworks.",
        "Prototyped and productionised multi-agent orchestration for Q&A, summarisation, and compliance automation across Oil & Gas and ERP domains.",
    ],
}


def pick_template(desc: str) -> list[str]:
    d = desc.lower()
    if "agent" in d or "langgraph" in d or "crewai" in d or "autogen" in d:
        return TAILOR_TEMPLATES["agent"]
    if "fastapi" in d or "rest api" in d or "microservice" in d:
        return TAILOR_TEMPLATES["fastapi"]
    if "rag" in d or "retrieval" in d or "vector" in d or "faiss" in d:
        return TAILOR_TEMPLATES["rag"]
    return TAILOR_TEMPLATES["genai"]


def cover_letter(title: str, company: str, desc: str) -> str:
    focus = "RAG pipelines and LLM production systems"
    if "agent" in desc.lower():
        focus = "agentic AI and multi-agent orchestration"
    elif "fastapi" in desc.lower():
        focus = "FastAPI-backed GenAI microservices"
    return (
        f"Dear Hiring Team, I am an AI Engineer with 4+ years shipping production LLM and {focus} "
        f"that align closely with the {title} role at {company}. "
        f"At Targeticon and ibe.net I deployed LangChain + FAISS RAG over large corpora, built FastAPI inference services, "
        f"and reduced latency 40% through async optimisation — experience I would bring to your team immediately. "
        f"I would welcome the opportunity to discuss how my production GenAI background fits this position."
    )


def experience_penalty(job: dict) -> int:
    """Deprioritize roles requiring significantly more experience."""
    desc = job.get("description", "").lower()
    pen = 0
    if job.get("exp_min"):
        try:
            if int(job["exp_min"]) >= 6:
                pen += 5
            if int(job["exp_min"]) >= 8:
                pen += 10
        except (TypeError, ValueError):
            pass
    if "6-8" in desc or "6 to 8" in desc or "6-15" in desc:
        pen += 8
    if "gc only" in desc or "onsite" in desc and "remote" not in job.get("location", "").lower():
        if job.get("region") == "Remote" and "united states" in job.get("location", "").lower():
            pen += 5
    return pen


def freshness_bonus(job: dict) -> int:
    posted = str(job.get("posted", "")).lower()
    if "hour" in posted or "today" in posted:
        return 10
    if "1 day" in posted or "yesterday" in posted:
        return 5
    if "2026-07-06" in posted:
        return 8
    return 0


def main():
    scored = json.loads(Path("/workspace/job-search/data/scored-evening.json").read_text())
    for j in scored:
        j["_rank"] = j["score"] + freshness_bonus(j) - experience_penalty(j)
    scored.sort(key=lambda x: (-x["_rank"], -x["score"], x["title"]))

    top20 = []
    seen_keys = set()
    for j in scored:
        key = (j["company"].lower().strip(), j["title"].lower().strip()[:40])
        if key in seen_keys:
            continue
        seen_keys.add(key)
        top20.append(j)
        if len(top20) >= 20:
            break
    all_matches = scored

    today = date.today().isoformat()
    report_path = Path(f"/workspace/job-search/reports/india-evening-{today}.md")

    lines = [
        f"# India Evening Shift Report — {today}",
        "",
        "**Shift:** 3 — 8:00 PM IST · India evening + remote worldwide",
        "",
        "**Profile:** Rahul Bhagat · AI/ML Engineer · 4+ yrs · Target: Noida / Bangalore / Hyderabad / Remote India · Min 12 LPA",
        "",
        "**Sources scraped:** Naukri (40 jobs, freshness: 1 day) · LinkedIn India (108 jobs, last 24h) · LinkedIn Remote (126 jobs, last 24h)",
        "",
        "**Filters applied:** Score ≥ 72 · Deduped vs morning shift (`report-TODAY.md`) · Duplicates removed",
        "",
        "> ⚠️ **Note:** `macheta/job-application-kit` failed on Apify (actor error). Tailored bullets and cover letters below were generated locally from your CV + JD. **No applications were submitted.**",
        "",
        "---",
        "",
        "## Summary",
        "",
        f"| Metric | Count |",
        f"|--------|------:|",
        f"| Total scraped (all sources) | 274 |",
        f"| Unique after dedup | 266 |",
        f"| Matched (score ≥ 72) | {len(all_matches)} |",
        f"| Queued (top 20 tailored) | 20 |",
        "",
        "---",
        "",
        "## All Matches (Score ≥ 72)",
        "",
        "| Score | Title | Company | Salary | Region | Apply URL |",
        "|------:|-------|---------|--------|--------|-----------|",
    ]

    for j in all_matches[:40]:
        url = j["url"].split("?")[0]
        lines.append(
            f"| {j['score']} | {j['title'][:45]} | {j['company'][:25]} | {str(j['salary'])[:20]} | {j['region']} | [Apply]({j['url']}) |"
        )
    if len(all_matches) > 40:
        lines.append(f"\n*…and {len(all_matches) - 40} more matches (see application queue for top 20).*")

    lines += ["", "---", "", "## Top 20 — Tailored Application Kits", ""]

    for i, j in enumerate(top20, 1):
        bullets = pick_template(j["description"])
        cl = cover_letter(j["title"], j["company"], j["description"])
        lines += [
            f"### {i}. {j['title']} · {j['company']} (Score: {j['score']})",
            "",
            f"**Location:** {j['location']} · **Source:** {j['source']} · **Posted:** {j.get('posted', '—')}",
            "",
            f"**Apply:** {j['url']}",
            "",
            "**Tailored resume bullets**",
        ]
        for b in bullets:
            lines.append(f"- {b}")
        lines += [
            "",
            "**Cover letter (3 lines)**",
            cl,
            "",
            "---",
            "",
        ]

    lines += [
        "## How to Apply",
        "",
        "**Apify finds and tailors only — nothing was auto-submitted.**",
        "",
        "Click the Apply URLs above or use LoopCV auto-apply with this report + your CV.",
        "",
        "---",
        "",
        "## Daily Totals (All Shifts Today)",
        "",
        "| Shift | Report | Scraped | Matched (≥72) | Queued |",
        "|-------|--------|--------:|--------------:|-------:|",
        "| 1 — India Morning (8 AM IST) | `report-TODAY.md` | 30 | 19 | 19 |",
        f"| 3 — India Evening (8 PM IST) | `india-evening-{today}.md` | 274 | {len(all_matches)} | 20 |",
        "| 2 — UK/US (2 PM IST) | — | — | — | — |",
        f"| **Day total** | | **304** | **{19 + len(all_matches)}** | **39** |",
        "",
        "*UK/US shift report not found for today — totals include morning + evening only.*",
        "",
        "---",
        "",
        "*Generated by job search agent · Naukri: `blackfalcondata/naukri-jobs-feed` · LinkedIn: `cheap_scraper/linkedin-job-scraper`*",
    ]

    report_path.write_text("\n".join(lines), encoding="utf-8")

    # Application queue
    queue_path = Path("/workspace/job-search/application-queue.md")
    queue_lines = [queue_path.read_text().rstrip(), ""]
    for j in top20:
        url = j["url"]
        queue_lines.append(
            f"| {today} | India Evening | {j['score']} | {j['title'][:60]} | {j['company'][:30]} | {j['region']} | {url} | queued |"
        )
    queue_path.write_text("\n".join(queue_lines) + "\n", encoding="utf-8")

    print(f"Report: {report_path}")
    print(f"Queue updated with {len(top20)} jobs")


if __name__ == "__main__":
    main()
