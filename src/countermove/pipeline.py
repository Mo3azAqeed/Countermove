"""One teardown run: resolve each brand, collect every platform, snapshot, analyse."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .adapters import google, meta, tiktok
from .analyze import Profile, profile
from .models import Ad, Brand, Creator
from .store import Store
from .verticals import get as get_vertical


@dataclass
class RunResult:
    today: date
    profiles: list[Profile]
    category_top: list[Ad] = field(default_factory=list)
    changes: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    vertical: str = "ecommerce"
    cost_usd: float = 0.0
    calls: int = 0


def run(client, brands: list[Brand], store: Store | None = None, today: date | None = None,
        category_keyword: str | None = None, meta_pages: int = 1, customer: str = "dev",
        vertical: str = "ecommerce") -> RunResult:
    today = today or date.today()
    pack = get_vertical(vertical)
    res = RunResult(today=today, profiles=[], vertical=vertical)
    for b in brands:
        if not b.meta_page_id:
            best, ranked = meta.resolve_page(client, b, query=b.meta_page_name)
            if best:
                b.meta_page_id, b.meta_page_name = best["page_id"], best["name"]
            else:
                res.notes.append(f"{b.name}: no confident Meta page match; pass --meta-page to fix")
        ads: list[Ad] = []
        creators: list[Creator] = []
        meta_total = google_total = None
        if b.meta_page_id:
            m, meta_total = meta.fetch_ads(client, b, pages=meta_pages)
            ads += m
            creators += meta.creators_from_ads(m)
        g, google_total = google.fetch_ads(client, b)
        ads += g
        t, tc = tiktok.fetch_company(client, b)
        ads += t
        creators += tc
        if store:
            store.save_brand(b)
            for plat in ("meta", "google", "tiktok"):
                res.changes[(b.name, plat)] = store.snapshot(b.name, plat, [a for a in ads if a.platform == plat], today)
            store.save_creators(creators, today)
        res.profiles.append(profile(b.name, ads, creators, today, meta_total, google_total, b.is_own, pack))
    if category_keyword:
        res.category_top = tiktok.fetch_top_ads(client, category_keyword)
    res.cost_usd, res.calls = client.ledger.total_usd, len(client.ledger.calls)
    if store:
        store.log_calls(customer, client.ledger.calls)
    return res
