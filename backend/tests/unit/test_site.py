"""The landing page says the same as the app: prices, Free limits, legal links, no trackers."""

import re
from pathlib import Path

from app.billing.plans import PRICES
from app.core.config import Settings

SITE = Path(__file__).resolve().parents[3] / "site" / "index.html"


def html() -> str:
    return SITE.read_text()


def test_prices_match_the_app() -> None:
    page = html()
    for price in PRICES.values():
        assert price in page


def test_free_limits_match_the_defaults() -> None:
    fields = Settings.model_fields
    page = html()
    assert f"{fields['plan_free_open_goals'].default} open goals" in page
    assert f"{fields['plan_free_history_days'].default} days of insight history" in page
    assert f"{fields['plan_free_storage_mb'].default} MB of files" in page
    assert f"{fields['billing_trial_days'].default}-day" in page


def test_links_to_the_app_and_its_legal_pages() -> None:
    page = html()
    for path in ("/register", "/login", "/terms", "/privacy"):
        assert f'href="%VITE_APP_URL%{path}"' in page


def test_no_third_party_scripts_or_styles() -> None:
    page = html()
    sources = re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"', page)
    external = [s for s in sources if s.startswith(("http:", "https:", "//"))]
    assert external == []


def test_basics() -> None:
    page = html()
    assert '<html lang="en">' in page
    assert '<meta name="description"' in page
    assert "AGPL" in page
    assert "Find out what actually moves your goals" in page
