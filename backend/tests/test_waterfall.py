"""Proof tests for waterfall enrichment — pure logic (no network)."""
from app.agents.enrichment.waterfall import (
    _email_guesses, _clean_domain, _is_generic, _pick_best_email, _domain_from_email,
)


def test_email_guess_order():
    g = _email_guesses("Rajesh Kumar", "acme.in")
    assert g[0] == "rajesh.kumar@acme.in"
    assert "rkumar@acme.in" in g


def test_single_name_guess():
    g = _email_guesses("Priya", "acme.in")
    assert g == ["priya@acme.in"]


def test_clean_domain():
    assert _clean_domain("https://www.Acme.IN/contact") == "acme.in"
    assert _clean_domain("acme.in") == "acme.in"
    assert _clean_domain(None) is None


def test_generic_detection():
    assert _is_generic("info@acme.in")
    assert _is_generic("sales@acme.in")
    assert not _is_generic("rajesh@acme.in")


def test_pick_best_email_prefers_name_match():
    emails = ["info@acme.in", "rajesh.kumar@acme.in", "sales@acme.in"]
    assert _pick_best_email(emails, "acme.in", "Rajesh Kumar") == "rajesh.kumar@acme.in"


def test_pick_best_email_avoids_generic_when_possible():
    emails = ["info@acme.in", "anita@acme.in"]
    assert _pick_best_email(emails, "acme.in", None) == "anita@acme.in"


def test_domain_from_email():
    assert _domain_from_email("a@b.com") == "b.com"
    assert _domain_from_email(None) is None
