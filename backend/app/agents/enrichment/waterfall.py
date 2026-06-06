"""Waterfall contact enrichment — our quality-first answer to Ava's 15-provider waterfall.

Instead of buying a stack of paid data vendors, we run a deterministic cascade of FREE,
clean steps and attach a CONFIDENCE score to every field. The Conviction Engine only
trusts fields above a threshold — so this raises lead-survival without lowering quality.

Cascade (stops early once contact is confidently filled):
  1. Seed        — fields already on the lead
  2. Website     — fetch homepage + /contact + /about, regex emails & phones
  3. Pattern     — infer email from name + company domain, verify the domain has MX
  4. (caller can add LLM web-search fill as a final step — kept out of here so this
     module stays pure/testable and free)

Returns: {fields: {field: {value, confidence, source}}, best: {flat dict}, steps: [...]}
"""
import logging
import re

import httpx

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Indian + intl phone-ish: +91 98765 43210, 09876543210, etc.
PHONE_RE = re.compile(r"(?:(?:\+91|0)?[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}")
GENERIC_LOCALPARTS = {"info", "contact", "support", "sales", "hello", "admin", "office",
                      "enquiry", "enquiries", "care", "help"}


async def enrich_contact(*, full_name: str | None, company_name: str | None,
                         company_domain: str | None, existing_email: str | None = None,
                         existing_phone: str | None = None,
                         fetch_website: bool = True) -> dict:
    fields: dict[str, dict] = {}
    steps: list[dict] = []

    def put(field, value, confidence, source):
        if not value:
            return
        cur = fields.get(field)
        if cur is None or confidence > cur["confidence"]:
            fields[field] = {"value": value, "confidence": confidence, "source": source}

    # 1. seed
    if existing_email:
        put("email", existing_email.strip().lower(), 0.6, "seed")
    if existing_phone:
        put("phone", existing_phone.strip(), 0.6, "seed")
    steps.append({"step": "seed", "filled": list(fields.keys())})

    domain = _clean_domain(company_domain) or _domain_from_email(existing_email)

    # 2. website scrape
    if fetch_website and domain:
        site = await _scrape_site(domain)
        if site["emails"]:
            best_email = _pick_best_email(site["emails"], domain, full_name)
            if best_email:
                # personal-looking email > generic mailbox
                conf = 0.85 if not _is_generic(best_email) else 0.55
                put("email", best_email, conf, "website")
        if site["phones"]:
            put("phone", site["phones"][0], 0.7, "website")
        steps.append({"step": "website", "domain": domain,
                      "emails_found": len(site["emails"]), "phones_found": len(site["phones"])})

    # 3. email-pattern inference (only if we still lack a confident email)
    have_email = fields.get("email", {}).get("confidence", 0) >= 0.8
    if not have_email and full_name and domain:
        guesses = _email_guesses(full_name, domain)
        mx_ok = _domain_has_mx(domain)
        if guesses:
            # pattern guess: medium confidence, boosted if domain accepts mail (MX)
            conf = 0.55 if mx_ok else 0.35
            put("email", guesses[0], conf, "pattern_guess")
        steps.append({"step": "pattern", "guesses": guesses[:3], "mx": mx_ok})

    best = {k: v["value"] for k, v in fields.items()}
    overall = round(
        (sum(v["confidence"] for v in fields.values()) / len(fields)) if fields else 0.0, 2
    )
    return {"fields": fields, "best": best, "overall_confidence": overall, "steps": steps}


# ---------- website ----------

async def _scrape_site(domain: str) -> dict:
    emails, phones = set(), []
    urls = [f"https://{domain}", f"https://{domain}/contact",
            f"https://{domain}/contact-us", f"https://{domain}/about"]
    async with httpx.AsyncClient(timeout=12, follow_redirects=True,
                                 headers={"User-Agent": "Mozilla/5.0 LeadPilot"}) as client:
        for u in urls:
            try:
                r = await client.get(u)
                if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
                    continue
                html = r.text[:400_000]
                for m in EMAIL_RE.findall(html):
                    if domain.split(".")[0] in m.split("@")[-1] or m.split("@")[-1] == domain:
                        emails.add(m.strip().lower())
                    else:
                        emails.add(m.strip().lower())
                for p in PHONE_RE.findall(html):
                    pd = re.sub(r"[\s\-]", "", p)
                    if 10 <= len(re.sub(r"\D", "", pd)) <= 13 and pd not in phones:
                        phones.append(pd)
            except Exception:
                continue
    # prefer on-domain emails
    on = [e for e in emails if e.endswith("@" + domain) or domain.split(".")[0] in e]
    ranked = on + [e for e in emails if e not in on]
    return {"emails": ranked[:10], "phones": phones[:5]}


def _pick_best_email(emails: list[str], domain: str, full_name: str | None) -> str | None:
    if not emails:
        return None
    # 1) try to match the person's name
    if full_name:
        parts = [p.lower() for p in re.findall(r"[A-Za-z]+", full_name)]
        for e in emails:
            local = e.split("@")[0].lower()
            if any(p in local for p in parts if len(p) > 2):
                return e
    # 2) prefer a non-generic on-domain email
    for e in emails:
        if e.endswith("@" + domain) and not _is_generic(e):
            return e
    # 3) fall back to first on-domain, else first
    for e in emails:
        if e.endswith("@" + domain):
            return e
    return emails[0]


def _is_generic(email: str) -> bool:
    return email.split("@")[0].lower() in GENERIC_LOCALPARTS


# ---------- email pattern inference ----------

def _email_guesses(full_name: str, domain: str) -> list[str]:
    names = [p.lower() for p in re.findall(r"[A-Za-z]+", full_name)]
    if not names:
        return []
    first = names[0]
    last = names[-1] if len(names) > 1 else ""
    out = []
    if last:
        out += [f"{first}.{last}@{domain}", f"{first}{last}@{domain}",
                f"{first[0]}{last}@{domain}", f"{first}@{domain}",
                f"{first}_{last}@{domain}"]
    else:
        out += [f"{first}@{domain}"]
    # dedupe preserving order
    seen, uniq = set(), []
    for e in out:
        if e not in seen:
            seen.add(e); uniq.append(e)
    return uniq


def _domain_has_mx(domain: str) -> bool:
    try:
        import dns.resolver  # type: ignore
        ans = dns.resolver.resolve(domain, "MX", lifetime=5)
        return len(list(ans)) > 0
    except Exception:
        return False


# ---------- helpers ----------

def _clean_domain(d: str | None) -> str | None:
    if not d:
        return None
    d = d.strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = d.split("/")[0]
    d = re.sub(r"^www\.", "", d)
    return d or None


def _domain_from_email(email: str | None) -> str | None:
    if email and "@" in email:
        return email.split("@")[-1].strip().lower()
    return None
