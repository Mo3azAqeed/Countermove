"""Meta Ad Library via ScrapeCreators (through treg). Covers US commercial ads, which the
official API does not."""
from __future__ import annotations

import math
import re

from ..models import Ad, Brand, Creator
from ..util import from_epoch, norm, find_code

SEARCH = "scrapecreators.x.v1-facebook-adlibrary-search-companies"
ADS = "scrapecreators.x.v1-facebook-adlibrary-company-ads"

COUNTRY_WORDS = ("uk", "canada", "india", "italia", "mexico", "méxico", "ecuador", "costa rica",
                 "ireland", "australia", "germany", "deutschland", "france", "espana", "españa")


def score_page(c: dict, brand: Brand) -> float:
    """How likely a search result is the brand's main page. Name search alone picks wrong
    pages (the test run got 'Liquid IV UK' and an unrelated app), so weigh several signals."""
    name, ig = c.get("name") or "", c.get("ig_username") or ""
    want = norm(brand.name)
    dom = norm((brand.domain or "").split(".")[0])
    s = 0.0
    if norm(name) == want or norm(ig) == want:
        s += 3
    elif want and (want in norm(name) or want in norm(ig)):
        s += 1.5
    if dom and (dom == norm(ig) or dom == norm(name)):
        s += 3  # drinklmnt.com -> @drinklmnt
    if c.get("verification") in ("BLUE_VERIFIED", "VERIFIED"):
        s += 2
    s += math.log10((c.get("ig_followers") or 0) + 1) * 0.8
    s += math.log10((c.get("likes") or 0) + 1) * 0.4
    low = name.lower()
    if any(re.search(rf"\b{w}\b", low) for w in COUNTRY_WORDS) or re.search(r"\.(uk|it|in|ae|ca)$", ig):
        s -= 3  # a regional page, not the main one
    if c.get("page_is_deleted"):
        s -= 10
    return s


def resolve_page(client, brand: Brand, query: str | None = None) -> tuple[dict | None, list[dict]]:
    res = client.call(SEARCH, {"query": query or brand.name})
    cands = (res.body or {}).get("searchResults") or [] if res.ok else []
    ranked = sorted(cands, key=lambda c: score_page(c, brand), reverse=True)
    return (ranked[0] if ranked and score_page(ranked[0], brand) >= 3 else None), ranked


def _creative(snap: dict) -> tuple[str | None, str | None, list[str], str | None]:
    body = (snap.get("body") or {}).get("text") if isinstance(snap.get("body"), dict) else snap.get("body")
    title = snap.get("title")
    media, thumb = [], None
    for v in snap.get("videos") or []:
        media.append(v.get("video_hd_url") or v.get("video_sd_url"))
        thumb = thumb or v.get("video_preview_image_url")
    for i in snap.get("images") or []:
        media.append(i.get("original_image_url") or i.get("resized_image_url"))
    for c in snap.get("cards") or []:
        body = body if (body and "{{" not in body) else c.get("body") or body
        title = title if (title and "{{" not in title) else c.get("title") or title
        u = c.get("video_hd_url") or c.get("original_image_url") or c.get("resized_image_url")
        if u:
            media.append(u)
        thumb = thumb or c.get("video_preview_image_url") or c.get("resized_image_url")
    return title, body, [m for m in media if m], thumb


def to_ads(body: dict, brand: Brand) -> list[Ad]:
    ads = []
    for i, r in enumerate((body or {}).get("results") or []):
        snap = r.get("snapshot") or {}
        title, text, media, thumb = _creative(snap)
        cards = snap.get("cards") or []
        bc = snap.get("branded_content") or {}
        page_name = snap.get("page_name") or r.get("page_name")
        # Partnership ad: shown under the creator's name, paid for by the brand. The snapshot
        # carries the creator as page_name and the brand under branded_content.
        partner = None
        if isinstance(bc, dict) and bc.get("page_name") and norm(page_name) != norm(bc.get("page_name")):
            partner = page_name
        elif brand.meta_page_name and page_name and norm(page_name) != norm(brand.meta_page_name):
            partner = page_name
        fmt = snap.get("display_format")
        if snap.get("videos") or any(c.get("video_hd_url") for c in cards):
            fmt = fmt if fmt in ("DCO", "DPA") else "VIDEO"
        ads.append(Ad(
            platform="meta", ad_id=str(r.get("ad_archive_id")), brand=brand.name,
            advertiser_name=(bc.get("page_name") if partner and isinstance(bc, dict) else page_name),
            started=from_epoch(r.get("start_date")), last_seen=from_epoch(r.get("end_date")),
            is_active=bool(r.get("is_active", True)), format=fmt,
            headline=title, body=text, cta=snap.get("cta_text"),
            landing_url=snap.get("link_url") or (cards[0].get("link_url") if cards else None),
            media_urls=media, thumbnail_url=thumb,
            placements=[p.lower() for p in r.get("publisher_platform") or []],
            countries=r.get("targeted_or_reached_countries") or [],
            duplicates=r.get("collation_count"), variants=len(cards) or None, rank=i + 1,
            creator_name=partner, discount_code=find_code(text),
            source=ADS, url=r.get("url"),
        ))
    return ads


def fetch_ads(client, brand: Brand, pages: int = 1, status: str = "ACTIVE") -> tuple[list[Ad], int | None]:
    """Pull a page's ads. The first page is ordered by impressions, so rank is a reach signal."""
    ads, cursor, total = [], None, None
    for _ in range(pages):
        params = {"pageId": brand.meta_page_id, "status": status}
        if cursor:
            params["cursor"] = cursor
        res = client.call(ADS, params)
        if not res.ok:
            break
        batch = to_ads(res.body, brand)
        for a in batch:
            a.rank = (a.rank or 0) + len(ads)
        ads += batch
        total = res.body.get("searchResultsCount", total)
        cursor = res.body.get("cursor")
        if not cursor:
            break
    return ads, total


def creators_from_ads(ads: list[Ad]) -> list[Creator]:
    out: dict[str, Creator] = {}
    for a in ads:
        if a.platform != "meta" or not a.creator_name:
            continue
        key = norm(a.creator_name)
        c = out.get(key) or Creator(platform="meta", handle=a.creator_name, name=a.creator_name,
                                    brand=a.brand, trust="paid_disclosed", source=a.source,
                                    sample_url=a.url, sample_text=(a.body or "")[:200])
        c.discount_code = c.discount_code or a.discount_code
        out[key] = c
    return list(out.values())
