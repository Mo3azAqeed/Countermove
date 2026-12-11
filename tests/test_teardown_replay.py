"""Replays the real 2026-12-11 test run (LMNT vs Liquid I.V. vs Nuun) from saved responses.
No network, no cost. If a provider changes its response shape, refresh a fixture and these fail."""
from datetime import date
from pathlib import Path

import pytest

from countermove.adapters import meta
from countermove.models import Brand
from countermove.pipeline import run
from countermove.report import render
from countermove.store import Store
from countermove.treg import ReplayClient
from countermove.util import find_code

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 11)


def brands():
    return [Brand("LMNT", "drinklmnt.com", is_own=True),
            Brand("Liquid I.V.", "liquid-iv.com"),
            Brand("Nuun Hydration", "nuunlife.com")]


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "t.db"
    return run(ReplayClient(FIX), brands(), Store(db), TODAY, category_keyword="electrolyte")


def test_resolver_picks_main_pages_not_lookalikes():
    c = ReplayClient(FIX)
    expect = {"LMNT": "2199140693704758", "Liquid I.V.": "609555915738248", "Nuun Hydration": "17776052341"}
    for b in brands():
        best, _ = meta.resolve_page(c, b)
        assert best["page_id"] == expect[b.name], b.name


def test_profiles_match_what_we_saw(result):
    p = {x.brand: x for x in result.profiles}
    assert p["LMNT"].meta_total == 262 and p["Liquid I.V."].meta_total == 153 and p["Nuun Hydration"].meta_total == 59
    assert p["Liquid I.V."].partnership_ads == 11
    assert p["Liquid I.V."].strategy.startswith("high-velocity")
    assert p["Nuun Hydration"].strategy.startswith("evergreen")
    assert p["Liquid I.V."].google_advertiser == "The Liv Group Inc."


def test_creators_are_people_not_the_brand(result):
    li = next(x for x in result.profiles if x.brand == "Liquid I.V.")
    names = {c.name for c in li.creators}
    assert "Dietitian Deanna" in names and "Liquid I.V." not in names
    codes = {c.discount_code for c in li.creators if c.discount_code}
    assert {"HYDRATE25", "KAMIE20", "WALLS20"} <= codes


def test_tiktok_posts_have_no_fake_run_length(result):
    li = next(x for x in result.profiles if x.brand == "Liquid I.V.")
    tt = [a for _, a in li.top if a.platform == "tiktok"]
    assert tt and all(a.days_active(TODAY) is None for a in tt)


def test_report_has_decisions_and_labels(result):
    md = render(result)
    assert "## What to test Monday" in md
    assert "Run creator partnership ads" in md and "INFERRED" in md and "SEEN" in md


def test_spend_is_a_range(result):
    for p in result.profiles:
        assert p.spend_low is not None and p.spend_low < p.spend_high


def test_second_snapshot_detects_stopped_ads(tmp_path):
    s = Store(tmp_path / "s.db")
    run(ReplayClient(FIX), brands()[:1], s, TODAY)
    # Next day nothing comes back for LMNT on Meta: everything should read as stopped.
    ch = s.snapshot("LMNT", "meta", [], date(2026, 12, 12))
    assert len(ch["stopped"]) == 30 and ch["active"] == 0


@pytest.mark.parametrize("text,code", [("use code HYDRATE25 for 25% off", "HYDRATE25"),
                                        ("promo code: WALLS20", "WALLS20"), ("code to save", None)])
def test_find_code(text, code):
    assert find_code(text) == code
