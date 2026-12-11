"""Google Ads Transparency Center via Adyntel (through treg). Looked up by domain, which also
reveals the legal entity paying for the ads."""
from __future__ import annotations

from ..models import Ad, Brand
from ..util import from_iso

TRANSPARENCY = "adyntel.google.ads.transparency"


def to_ads(body: dict, brand: Brand) -> list[Ad]:
    out = []
    for i, r in enumerate((body or {}).get("ads") or []):
        variants = r.get("variants") or []
        out.append(Ad(
            platform="google", ad_id=str(r.get("creative_id")), brand=brand.name,
            advertiser_name=r.get("advertiser_name"),
            started=from_iso(r.get("start")), last_seen=from_iso(r.get("last_seen")),
            format=r.get("format"), variants=len(variants) or None, rank=i + 1,
            media_urls=[v.get("content") for v in variants if v.get("content")],
            source=TRANSPARENCY, url=r.get("original_url"),
        ))
    return out


def fetch_ads(client, brand: Brand) -> tuple[list[Ad], int | None]:
    if not brand.domain:
        return [], None
    res = client.call(TRANSPARENCY, {"company_domain": brand.domain})
    if not res.ok:
        return [], None
    ads = to_ads(res.body, brand)
    if ads and not brand.google_advertiser:
        brand.google_advertiser = ads[0].advertiser_name
    return ads, res.body.get("total_ad_count")
