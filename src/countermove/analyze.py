"""Turn raw ads into answers: which ads are winning, what each brand's playbook is,
roughly what it spends (as an honest range), and who its creators are."""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .models import Ad, Creator
from .util import domain_of
from .verticals import Vertical, get as get_vertical



def winner_score(a: Ad, today: date) -> int:
    """0-100. Long-running + still live + duplicated + high in the impression order = winning.
    Advertisers kill losers fast, so survival is the strongest public signal."""
    if a.platform == "tiktok":
        # No run dates on TikTok in the US; reach is the signal.
        s = min(math.log10((a.plays or 0) + 1) / 7, 1) * 70
        s += min(math.log10((a.likes or 0) + 1) * 3, 15)
        return int(round(min(s, 100)))
    d = a.days_active(today) or 0
    s = min(d / 90, 1) * 45
    s += 10 if a.is_active else 0
    if a.duplicates and a.duplicates > 1:
        s += min(math.log2(a.duplicates) * 5, 15)
    if a.rank:
        s += max(0, 15 - (a.rank - 1) * 0.5)
    if a.variants and a.variants > 1:
        s += min(a.variants, 5)
    if a.plays:
        s += min(math.log10(a.plays + 1) * 1.5, 10)
    return int(round(min(s, 100)))


def tier(a: Ad, today: date) -> str:
    if a.platform == "tiktok":
        p = a.plays or 0
        return "winner" if p >= 1_000_000 else "proven" if p >= 100_000 else "testing"
    d = a.days_active(today) or 0
    if a.is_active and d >= 60:
        return "winner"
    if a.is_active and d >= 30:
        return "proven"
    if d <= 14 and (a.rank or 99) <= 10:
        return "rising"
    return "testing"




@dataclass
class Profile:
    brand: str
    is_own: bool = False
    meta_total: int | None = None
    meta_sampled: int = 0
    google_total: int | None = None
    google_advertiser: str | None = None
    tiktok_ads: int = 0
    formats: Counter = field(default_factory=Counter)
    median_days: float | None = None
    over30: int = 0
    over60: int = 0
    new14: int = 0
    tiers: Counter = field(default_factory=Counter)
    offers: Counter = field(default_factory=Counter)
    ctas: Counter = field(default_factory=Counter)
    landing: Counter = field(default_factory=Counter)
    partnership_ads: int = 0
    creators: list[Creator] = field(default_factory=list)
    top: list[tuple[int, Ad]] = field(default_factory=list)
    google_oldest: list[Ad] = field(default_factory=list)
    spend_low: int | None = None
    spend_high: int | None = None
    spend_note: str = ""

    @property
    def strategy(self) -> str:
        if self.median_days is None:
            return "unknown"
        if self.median_days < 21 and self.new14 >= max(5, self.meta_sampled * 0.4):
            return "high-velocity testing (many fresh creatives, few survivors)"
        if self.over60 >= max(3, self.meta_sampled * 0.3):
            return "evergreen winners (few creatives, kept running for months)"
        return "balanced (steady mix of new tests and proven ads)"


def profile(brand: str, ads: list[Ad], creators: list[Creator], today: date,
            meta_total: int | None = None, google_total: int | None = None, is_own=False,
            vertical: Vertical | None = None) -> Profile:
    vertical = vertical or get_vertical("ecommerce")
    p = Profile(brand=brand, is_own=is_own, meta_total=meta_total, google_total=google_total)
    meta = [a for a in ads if a.platform == "meta"]
    goog = [a for a in ads if a.platform == "google"]
    tt = [a for a in ads if a.platform == "tiktok"]
    p.meta_sampled, p.tiktok_ads = len(meta), len(tt)
    p.google_advertiser = goog[0].advertiser_name if goog else None
    days = [a.days_active(today) for a in meta if a.started]
    if days:
        p.median_days = statistics.median(days)
        p.over30 = sum(d >= 30 for d in days)
        p.over60 = sum(d >= 60 for d in days)
        p.new14 = sum(d <= 14 for d in days)
    for a in meta:
        p.formats[a.format or "?"] += 1
        p.tiers[tier(a, today)] += 1
        p.ctas[a.cta or "?"] += 1
        dom = domain_of(a.landing_url)
        if a.landing_url:
            path = re.sub(r"^https?://[^/]+", "", a.landing_url).split("?")[0] or "/"
            p.landing[f"{dom}{path}"] += 1
        if a.creator_name:
            p.partnership_ads += 1
    seen_text = set()
    for a in meta + tt:
        text = f"{a.headline or ''} {a.body or ''}".lower()
        if text in seen_text:
            continue
        seen_text.add(text)
        for name, pat in vertical.offer_patterns.items():
            if re.search(pat, text):
                p.offers[name] += 1
    def best(pool, n):
        return _dedupe(sorted(((winner_score(a, today), a) for a in pool if a.brand == brand),
                              key=lambda x: -x[0]))[:n]
    # Mix platforms so one channel cannot crowd out the other.
    p.top = sorted(best(meta, 4) + best(tt, 3), key=lambda x: -x[0])
    p.google_oldest = sorted([a for a in goog if a.started], key=lambda a: a.started)[:3]
    p.creators = creators
    _spend(p, meta, today, vertical.daily_band)
    return p


def _dedupe(scored):
    out, seen = [], set()
    for s, a in scored:
        k = (a.body or a.headline or a.ad_id)[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append((s, a))
    return out


def _spend(p: Profile, meta: list[Ad], today: date, band: dict):
    active = [a for a in meta if a.is_active]
    if not active:
        p.spend_note = "no active Meta ads sampled"
        return
    lo = sum(band[tier(a, today)][0] for a in active)
    hi = sum(band[tier(a, today)][1] for a in active)
    scale = (p.meta_total / len(meta)) if (p.meta_total and len(meta) and p.meta_total > len(meta)) else 1
    # The sample is the top of the impression order, so the unsampled tail spends less per ad:
    # count it at the testing band.
    if scale > 1:
        tail = p.meta_total - len(meta)
        lo += tail * band["testing"][0] * 0.5
        hi += tail * band["testing"][1] * 0.5
    p.spend_low, p.spend_high = int(round(lo * 30, -3)), int(round(hi * 30, -3))
    p.spend_note = (f"INFERRED from {len(active)} sampled active ads"
                    + (f" plus {p.meta_total - len(meta)} unsampled" if scale > 1 else "")
                    + "; daily bands per ad: " + ", ".join(f"{k} ${v[0]}-{v[1]}" for k, v in band.items()))
