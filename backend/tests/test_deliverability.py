"""Proof tests for the deliverability gate — pure logic, no DB/network."""
from app.services.deliverability import lint_content, warmup_cap


def test_clean_email_scores_high():
    r = lint_content(
        "Quick question about your Pune ops",
        "Saw you opened a new branch in Pune. We help manufacturers there cut logistics "
        "cost. Worth a 15-min chat next week?",
    )
    assert r["score"] >= 75
    assert r["verdict"] == "good"


def test_spammy_email_flagged_risky():
    r = lint_content(
        "CONGRATULATIONS!! FREE MONEY GUARANTEED!!!",
        "Act now! Click here http://x.com http://y.com http://z.com to claim your "
        "100% risk-free CASH PRIZE!!!",
    )
    assert r["verdict"] == "risky"
    assert r["score"] < 55
    assert r["spam_words"]


def test_empty_subject_penalised():
    r = lint_content("", "A normal short body about helping you grow your pipeline.")
    assert any("subject" in i.lower() for i in r["issues"])


def test_warmup_ramp_monotonic():
    cfg = {}
    d0 = warmup_cap(cfg, 0)
    d10 = warmup_cap(cfg, 10)
    d30 = warmup_cap(cfg, 30)
    assert d0 == 20
    assert d30 == 200
    assert d0 < d10 < d30  # strictly ramping


def test_warmup_respects_custom_caps():
    cfg = {"warmup_start_cap": 5, "warmup_max_cap": 50, "warmup_ramp_days": 10}
    assert warmup_cap(cfg, 0) == 5
    assert warmup_cap(cfg, 10) == 50
    assert warmup_cap(cfg, 100) == 50  # caps at max
