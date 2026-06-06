"""Deliverability + warmup gate.

Ava's strength is "the email actually lands." This is our version — every outbound
lead email passes a preflight gate before it's allowed to send:

1. Content lint   — spam-word / formatting heuristics → score 0-100
2. Domain auth    — SPF / DKIM / DMARC DNS checks for the sending domain
3. Warmup ramp    — per-workspace daily send cap that ramps up over the first weeks,
                    so a fresh domain doesn't blast and get flagged.

No new table: daily volume is counted from Message.sent_at. Config lives in
WorkspaceSettings['deliverability_config'] with safe defaults.
"""
import logging
import re
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Message, MessageStatus, WorkspaceSettings

logger = logging.getLogger(__name__)

DEFAULTS = {
    "enforce": True,                 # block sends below min_score / over cap
    "min_content_score": 55,         # 0-100; below this, block (or warn if enforce off)
    "warmup_start_cap": 20,          # day-1 max sends
    "warmup_max_cap": 200,           # ceiling once warmed
    "warmup_ramp_days": 21,          # days to ramp from start → max
    "require_domain_auth": False,    # if true, block when SPF+DKIM+DMARC not all present
}

# Common spam-trigger words/phrases (lightweight, India-B2B aware).
SPAM_WORDS = [
    "free", "guarantee", "guaranteed", "act now", "limited time", "urgent", "winner",
    "congratulations", "click here", "buy now", "cheap", "discount", "100%", "risk-free",
    "no obligation", "cash", "earn money", "make money", "income", "investment",
    "double your", "lowest price", "best price", "order now", "subscribe", "credit card",
    "this is not spam", "dear friend", "lottery", "prize", "bonus", "deal",
]

# A first-touch domain warmup schedule is per-workspace; tracked via sent_at counts.


async def get_config(db: AsyncSession, workspace_id: str) -> dict:
    row = (await db.execute(
        select(WorkspaceSettings).where(
            WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
            WorkspaceSettings.key == "deliverability_config",
        )
    )).scalar_one_or_none()
    stored = (row.value if row else {}) or {}
    return {**DEFAULTS, **(stored if isinstance(stored, dict) else {})}


async def set_config(db: AsyncSession, workspace_id: str, patch: dict) -> dict:
    row = (await db.execute(
        select(WorkspaceSettings).where(
            WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
            WorkspaceSettings.key == "deliverability_config",
        )
    )).scalar_one_or_none()
    allowed = set(DEFAULTS.keys())
    cleaned = {k: v for k, v in patch.items() if k in allowed}
    current = (row.value if row else {}) or {}
    merged = {**current, **cleaned}
    if row:
        row.value = merged
    else:
        db.add(WorkspaceSettings(
            id=uuid.uuid4(), workspace_id=uuid.UUID(workspace_id),
            key="deliverability_config", value=merged,
        ))
    await db.commit()
    return {**DEFAULTS, **merged}


# ---------- content lint (pure, no network) ----------

def lint_content(subject: str, body: str) -> dict:
    subject = subject or ""
    body = body or ""
    issues = []
    score = 100
    text = f"{subject}\n{body}".lower()

    found = sorted({w for w in SPAM_WORDS if w in text})
    if found:
        penalty = min(40, len(found) * 8)
        score -= penalty
        issues.append(f"Spam-trigger words: {', '.join(found[:8])}")

    # ALL CAPS words (>=3 letters)
    caps = re.findall(r"\b[A-Z]{3,}\b", f"{subject} {body}")
    if len(caps) >= 2:
        score -= 12
        issues.append(f"Too many ALL-CAPS words ({len(caps)}) — reads as shouting/spam.")

    # Excessive punctuation
    if re.search(r"[!?]{2,}", f"{subject} {body}"):
        score -= 10
        issues.append("Repeated !! / ?? punctuation hurts deliverability.")
    if subject.count("!") >= 1:
        score -= 8
        issues.append("Exclamation mark in subject line — common spam signal.")

    # Links
    links = re.findall(r"https?://", body)
    if len(links) >= 3:
        score -= 12
        issues.append(f"{len(links)} links — keep first-touch emails to ≤1 link.")

    # Length
    words = len(re.findall(r"\b\w+\b", body))
    if words > 200:
        score -= 8
        issues.append(f"Body is {words} words — short (<120) emails reply better and land better.")
    if words < 12:
        score -= 6
        issues.append("Body is very short — may look like a template stub.")

    # Subject length
    if len(subject) > 70:
        score -= 6
        issues.append(f"Subject is {len(subject)} chars — keep under 50 for inbox display.")
    if not subject.strip():
        score -= 15
        issues.append("Empty subject line.")

    # Spammy money symbols
    if re.search(r"(₹|\$|rs\.?)\s?\d", text):
        score -= 6
        issues.append("Currency amounts in first touch can trip filters.")

    score = max(0, min(100, score))
    verdict = "good" if score >= 75 else "ok" if score >= 55 else "risky"
    return {
        "score": score,
        "verdict": verdict,
        "issues": issues,
        "spam_words": found,
        "word_count": words,
    }


# ---------- domain auth (DNS) ----------

def check_domain_auth(domain: str) -> dict:
    """SPF / DKIM(common selectors) / DMARC presence. Degrades to unknown if dnspython
    is unavailable or DNS fails."""
    result = {"domain": domain, "spf": None, "dmarc": None, "dkim": None, "ok": None,
              "detail": None}
    if not domain:
        result["detail"] = "no domain"
        return result
    try:
        import dns.resolver  # type: ignore
    except Exception:
        result["detail"] = "dnspython not installed — domain auth skipped"
        return result

    def txt(name):
        try:
            answers = dns.resolver.resolve(name, "TXT", lifetime=5)
            return [b"".join(r.strings).decode("utf-8", "ignore") for r in answers]
        except Exception:
            return []

    spf_records = txt(domain)
    result["spf"] = any("v=spf1" in r.lower() for r in spf_records)

    dmarc_records = txt(f"_dmarc.{domain}")
    result["dmarc"] = any("v=dmarc1" in r.lower() for r in dmarc_records)

    # DKIM lives at <selector>._domainkey.<domain>; we probe common selectors.
    dkim_found = False
    for sel in ("google", "default", "selector1", "selector2", "s1", "k1", "mail"):
        if txt(f"{sel}._domainkey.{domain}"):
            dkim_found = True
            break
    result["dkim"] = dkim_found

    result["ok"] = bool(result["spf"] and result["dmarc"])
    return result


# ---------- warmup ----------

def warmup_cap(cfg: dict, account_age_days: int) -> int:
    start = cfg.get("warmup_start_cap", 20)
    mx = cfg.get("warmup_max_cap", 200)
    ramp = max(1, cfg.get("warmup_ramp_days", 21))
    if account_age_days >= ramp:
        return mx
    frac = account_age_days / ramp
    return int(start + (mx - start) * frac)


async def sends_today(db: AsyncSession, workspace_id: str) -> int:
    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == uuid.UUID(workspace_id),
            Message.sent_at.isnot(None),
            Message.sent_at >= start,
        )
    )).scalar() or 0


async def _account_age_days(db: AsyncSession, workspace_id: str) -> int:
    """Days since the first message was ever sent (proxy for domain warmup age)."""
    first = (await db.execute(
        select(func.min(Message.sent_at)).where(
            Message.workspace_id == uuid.UUID(workspace_id),
            Message.sent_at.isnot(None),
        )
    )).scalar()
    if not first:
        return 0
    return max(0, (datetime.utcnow() - first).days)


# ---------- the gate ----------

async def preflight(db: AsyncSession, workspace_id: str, subject: str, body: str,
                    from_domain: str | None = None) -> dict:
    """Decide if a message may send. Returns {allowed, blocked_reasons, ...}."""
    cfg = await get_config(db, workspace_id)
    lint = lint_content(subject, body)
    age = await _account_age_days(db, workspace_id)
    cap = warmup_cap(cfg, age)
    used = await sends_today(db, workspace_id)
    remaining = max(0, cap - used)

    blocked = []
    if lint["score"] < cfg.get("min_content_score", 55):
        blocked.append(f"Content score {lint['score']} below minimum {cfg['min_content_score']}.")
    if remaining <= 0:
        blocked.append(f"Daily warmup cap reached ({used}/{cap}). Resumes tomorrow.")

    domain_auth = None
    if from_domain:
        domain_auth = check_domain_auth(from_domain)
        if cfg.get("require_domain_auth") and domain_auth.get("ok") is False:
            blocked.append("Sending domain missing SPF/DMARC — required by your settings.")

    allowed = (not blocked) if cfg.get("enforce", True) else True
    return {
        "allowed": allowed,
        "enforced": cfg.get("enforce", True),
        "blocked_reasons": blocked,
        "content": lint,
        "domain_auth": domain_auth,
        "warmup": {"account_age_days": age, "daily_cap": cap, "used_today": used,
                   "remaining_today": remaining},
    }
