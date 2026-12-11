"""TikTok, US included. TikTok's own ad library covers only the EU, so for the US we combine:
1. Adyntel company lookup: the brand's posts that ran as ads (is_ad, region) plus creators found
   through partnership hashtags (influencer_ads=true).
2. Creative Center Top Ads via TikHub: category-wide winners with CTR rank and likes.
"""
from __future__ import annotations

from ..models import Ad, Brand, Creator
from ..util import from_epoch, find_code

COMPANY = "adyntel.tiktok-ads.library.search.company"
TOP_ADS = "tikhub.x.tiktok-ads-search-ads"


def _post_to_ad(p: dict, brand: Brand, creator: str | None = None) -> Ad:
    st = p.get("stats") or {}
    return Ad(
        platform="tiktok", ad_id=str(p.get("aweme_id")), brand=brand.name,
        advertiser_name=creator or brand.tiktok_handle, started=from_epoch(p.get("posted_at")),
        format="VIDEO", body=p.get("desc"), thumbnail_url=p.get("thumbnail_url"),
        countries=[p["region"]] if p.get("region") else [],
        plays=st.get("play_count"), likes=st.get("digg_count"),
        comments=st.get("comment_count"), shares=st.get("share_count"),
        landing_url=p.get("shop_product_url"), creator_handle=creator,
        discount_code=find_code(p.get("desc")), source=COMPANY, url=p.get("url"),
    )


def fetch_company(client, brand: Brand) -> tuple[list[Ad], list[Creator]]:
    if not brand.domain:
        return [], []
    res = client.call(COMPANY, {"company_domain": brand.domain, "influencer_ads": True})
    if not res.ok:
        return [], []
    b = res.body
    brand.tiktok_handle = brand.tiktok_handle or b.get("handle")
    ads = [_post_to_ad(p, brand) for p in b.get("brand_ads") or [] if p.get("is_ad", True)]
    creators = []
    for inf in b.get("influencers") or []:
        s = inf.get("sample_ad") or {}
        code = find_code(s.get("desc"))
        creators.append(Creator(
            platform="tiktok", handle=inf.get("handle"), name=inf.get("nickname"), brand=brand.name,
            followers=inf.get("follower_count") or None, trust=inf.get("trust_tier") or "mention",
            discount_code=code, sample_url=s.get("url"), sample_text=(s.get("desc") or "")[:200],
            plays=(s.get("stats") or {}).get("play_count"),
            contact_hint="email in bio" if "@" in (inf.get("bio") or "") else None,
            source=f"{COMPANY} {inf.get('discovered_via') or ''}".strip(),
        ))
        if s:
            ads.append(_post_to_ad(s, brand, creator=inf.get("handle")))
    return ads, creators


def fetch_top_ads(client, keyword: str, country: str = "US", period: int = 180, limit: int = 20) -> list[Ad]:
    """Category winners from TikTok Creative Center. Note: the country filter is loose; we keep
    the country the provider reports on each ad rather than trusting the filter."""
    res = client.call(TOP_ADS, {"keyword": keyword, "country_code": country, "period": period,
                                "limit": limit, "order_by": "likes"})
    if not res.ok:
        return []
    mats = (((res.body or {}).get("data") or {}).get("data") or {}).get("materials") or []
    out = []
    for i, m in enumerate(mats):
        v = m.get("video_info") or {}
        out.append(Ad(
            platform="tiktok", ad_id=str(m.get("id")), brand=m.get("brand_name") or "?",
            advertiser_name=m.get("brand_name"), format="VIDEO", body=m.get("ad_title"),
            likes=m.get("like"), ctr_rank=m.get("ctr"), rank=i + 1,
            thumbnail_url=v.get("cover"), media_urls=[u for u in [(v.get("video_url") or {}).get("720p")] if u],
            source=TOP_ADS, url=f"https://ads.tiktok.com/business/creativecenter/topads/{m.get('id')}/",
        ))
    return out
