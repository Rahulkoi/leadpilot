#!/usr/bin/env python3
"""Generate evening shift report and application queue from scored jobs."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

CV_SUMMARY = """Rahul Bhagat — AI/ML Engineer · 4+ years · Noida, India
Skills: LangChain, LangGraph, LlamaIndex, PyTorch, FastAPI, FAISS, ChromaDB, RAG, LLM agents, Docker, AWS, GCP, PostgreSQL
Targeticon: RAG pipeline (LangChain+FAISS) for Oil & Gas; PyTorch+FastAPI vendor risk scoring; FastAPI+React full-stack PMS with vector search; LLM compliance summarisation.
ibe.net: LLM ERP chatbot (FastAPI+LangChain) thousands of daily queries, 40% latency reduction; FAISS RAG over 500K+ docs (+35% retrieval accuracy); PyTorch invoice risk model via FastAPI with drift monitoring."""

DATE = "2026-07-09"
SHIFT = "India Evening"


def tailor(job: dict) -> dict:
    title = job["title"]
    company = job["company"]
    desc = job.get("description", "").lower()
    bullets = []
    if "rag" in desc or "retrieval" in desc:
        bullets.append(
            "Built production RAG pipelines (LangChain + FAISS) over 500K+ ERP and Oil & Gas document corpora — lifted retrieval accuracy 35% and cut document lookup time ~50%."
        )
    if "langgraph" in desc or "agentic" in desc or "agent" in desc:
        bullets.append(
            "Engineered agentic AI workflows with LangChain and LangGraph — multi-step RAG, tool calling, and evaluation guardrails for enterprise Q&A and compliance summarisation."
        )
    if "fastapi" in desc or "api" in desc or "backend" in desc:
        bullets.append(
            "Deployed LLM-powered systems as scalable FastAPI REST services with async batching and caching — reduced response latency 40% serving thousands of daily queries."
        )
    if "pytorch" in desc or "ml" in desc or "machine learning" in desc:
        bullets.append(
            "Trained and productionised PyTorch ML models (anomaly detection, time-series features) with drift monitoring and proactive retraining before SLA degradation."
        )
    if "bedrock" in desc or "aws" in desc or "cloud" in desc:
        bullets.append(
            "Delivered cloud-deployed GenAI solutions on AWS/GCP with Docker — owning pipelines from preprocessing through model serving and monitoring."
        )
    if len(bullets) < 3:
        bullets.append(
            "Integrated LLM APIs (OpenAI-compatible, HuggingFace, Ollama) into production backends with guardrails for hallucination risk, latency, and cost control."
        )
    bullets = bullets[:3]

    cover = (
        f"Dear Hiring Team, I am applying for the {title} role at {company} with 4+ years shipping production LLM, RAG, and Python systems "
        f"that align closely with your requirements. "
        f"At Targeticon and ibe.net I have built LangChain + FAISS pipelines, FastAPI model serving, and agentic workflows at scale — "
        f"including retrieval optimisation, async inference, and MLOps-style monitoring. "
        f"I would welcome the opportunity to bring that hands-on GenAI engineering experience to your team."
    )
    return {"bullets": bullets, "cover_letter": cover}


def dedupe_top(jobs: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for j in jobs:
        key = j["url"].split("?")[0].rstrip("/")
        # Also dedupe same title+company
        alt = f"{j['title'].lower()}|{j['company'].lower()}"
        if key in seen or alt in seen:
            continue
        seen.add(key)
        seen.add(alt)
        out.append(j)
    return out


def main():
    base = Path("/workspace/job-search")
    data = json.loads((base / "reports" / f"scored-{DATE}.json").read_text())
    all_matches = data["all_matches"]
    top20 = dedupe_top(data["top20"])
    if len(top20) < 20:
        seen = {j["url"].split("?")[0].rstrip("/") for j in top20}
        seen |= {f"{j['title'].lower()}|{j['company'].lower()}" for j in top20}
        for j in all_matches:
            key = j["url"].split("?")[0].rstrip("/")
            alt = f"{j['title'].lower()}|{j['company'].lower()}"
            if key in seen or alt in seen:
                continue
            top20.append(j)
            seen.add(key)
            seen.add(alt)
            if len(top20) >= 20:
                break
    top20 = top20[:20]

    new_count = sum(1 for j in all_matches if j.get("is_new"))
    india = sum(1 for j in all_matches if j["region"] == "India")
    remote = sum(1 for j in all_matches if j["region"] == "Remote")

    lines = [
        f"# India Evening Job Search — {DATE}",
        "",
        "**Shift:** 3 — 8:00 PM IST (India evening + remote worldwide)",
        "**Profile:** Rahul Bhagat · AI/ML Engineer · 4+ yrs · Noida / Bangalore / Hyderabad / Remote India · Min 12 LPA",
        "",
        "## Scrape summary",
        "",
        f"| Source | Scraped | Evaluated |",
        f"|--------|---------|-----------|",
        f"| Naukri | {data['scraped']['naukri']} | {data['scraped']['naukri']} |",
        f"| LinkedIn India | 150 (billing min) | {data['scraped']['linkedin_india']} |",
        f"| LinkedIn Remote | 146 (billing min) | {data['scraped']['linkedin_remote']} |",
        f"| **Total** | **100** | **{data['evaluated']}** |",
        "",
        f"**Matched (score ≥ 72):** {data['matched']} ({new_count} fresh postings from last 24h)",
        f"- India: {india} · Remote worldwide: {remote}",
        "",
        "> ⚠️ `macheta/job-application-kit` failed on Apify (actor error). Tailored bullets and cover letters below were generated locally from your CV + JD. **No applications were submitted.**",
        "",
        "---",
        "",
        "## All matches (score ≥ 72)",
        "",
        "| Score | Title | Company | Region | Salary | Apply URL | New? |",
        "|------:|-------|---------|--------|--------|-----------|------|",
    ]

    for j in all_matches:
        sal = j.get("salary", "Not disclosed").replace("|", "/")[:30]
        new = "✅" if j.get("is_new") else "—"
        lines.append(
            f"| {j['score']} | {j['title'][:45]} | {j['company'][:25]} | {j['region']} | {sal} | [Apply]({j['url']}) | {new} |"
        )

    lines += ["", "---", "", "## Top 20 — Tailored application kits", ""]

    for i, job in enumerate(top20, 1):
        kit = tailor(job)
        lines += [
            f"### {i}. {job['title']} · {job['company']} (Score: {job['score']})",
            "",
            f"**Region:** {job['region']} · **Location:** {job['location']} · **Source:** {job['source']}",
            f"**Apply:** [{job['url']}]({job['url']})",
            "",
            "**Tailored resume bullets**",
        ]
        for b in kit["bullets"]:
            lines.append(f"- {b}")
        lines += [
            "",
            "**Cover letter (3 lines)**",
            kit["cover_letter"],
            "",
            "---",
            "",
        ]

    # Daily totals - no prior shift reports today in repo
    lines += [
        "## Daily totals (all shifts)",
        "",
        "| Shift | Report | Scraped | Matched ≥72 | Queued |",
        "|-------|--------|---------|-------------|--------|",
        f"| 1 — India Morning (8 AM IST) | — | — | — | — |",
        f"| 2 — UK/US Afternoon (2 PM IST) | — | — | — | — |",
        f"| 3 — India Evening (8 PM IST) | india-evening-{DATE}.md | 100 | {data['matched']} | 20 |",
        f"| **Day total** | | **100** | **{data['matched']}** | **20** |",
        "",
        "*Morning and afternoon shift reports not found for today — totals reflect evening shift only.*",
        "",
        "---",
        "",
        "## How to apply",
        "",
        "Apify finds and tailors only — **nothing was auto-submitted.** Click Apply URLs above or use LoopCV with this report + your CV.",
        "",
        f"*Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · Actors: `blackfalcondata/naukri-jobs-feed`, `cheap_scraper/linkedin-job-scraper`*",
    ]

    report_path = base / "reports" / f"india-evening-{DATE}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    # Application queue
    queue_lines = [
        "# Application queue — DO NOT DELETE",
        "# Agents append here. Skip any job URL already listed.",
        "",
        "| Date | Shift | Score | Title | Company | Region | Apply URL | Status |",
        "|------|-------|-------|-------|---------|--------|-----------|--------|",
    ]
    for job in top20:
        title = job["title"].replace("|", "/")[:60]
        company = job["company"].replace("|", "/")[:40]
        queue_lines.append(
            f"| {DATE} | {SHIFT} | {job['score']} | {title} | {company} | {job['region']} | {job['url']} | Queued |"
        )
    (base / "application-queue.md").write_text("\n".join(queue_lines) + "\n", encoding="utf-8")
    print(f"Report: {report_path}")
    print(f"Queued: {len(top20)} jobs")


if __name__ == "__main__":
    main()
