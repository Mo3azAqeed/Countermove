"""The contract: one shape for an ad, a creator and a brand, whatever the platform or provider.

Every adapter translates a provider's raw answer into these types. Everything downstream
(storage, scoring, reports) only ever sees these, so a provider can be swapped without
touching the rest. Modeled on treg's contract/adapter split.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from typing import Literal

Platform = Literal["meta", "google", "tiktok"]
# SEEN = read straight from a public source. INFERRED = our estimate; always show the assumption.
Evidence = Literal["SEEN", "INFERRED"]


@dataclass
class Brand:
    name: str
    domain: str | None = None
    meta_page_id: str | None = None
    meta_page_name: str | None = None
    google_advertiser: str | None = None  # legal entity, e.g. "The Liv Group Inc."
    tiktok_handle: str | None = None
    is_own: bool = False  # the customer's brand rather than a competitor


@dataclass
class Ad:
    platform: Platform
    ad_id: str
    brand: str
    advertiser_name: str | None = None  # page or legal entity running it
    started: date | None = None  # TikTok: the post date
    last_seen: date | None = None
    is_active: bool = True
    format: str | None = None  # VIDEO, IMAGE, DCO, DPA, CAROUSEL, Text...
    headline: str | None = None
    body: str | None = None
    cta: str | None = None
    landing_url: str | None = None
    media_urls: list[str] = field(default_factory=list)
    thumbnail_url: str | None = None
    placements: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    # Signals of a winner
    duplicates: int | None = None  # Meta collation_count: copies of the same creative
    variants: int | None = None
    rank: int | None = None  # position in the source's default order (Meta: by impressions)
    # Engagement, where the platform publishes it (TikTok)
    plays: int | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    ctr_rank: float | None = None  # TikTok Creative Center relative CTR
    # Who appears in it
    creator_handle: str | None = None  # partnership / spark / paid-partnership identity
    creator_name: str | None = None
    discount_code: str | None = None
    source: str = ""  # provider endpoint id
    url: str | None = None  # public library link

    def days_active(self, today: date) -> int | None:
        if not self.started or self.platform == "tiktok":
            return None  # TikTok dates are post dates, not ad run dates
        end = self.last_seen if (self.last_seen and not self.is_active) else today
        return max(0, (end - self.started).days)

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("started", "last_seen"):
            if d[k]:
                d[k] = d[k].isoformat()
        return d


@dataclass
class Creator:
    platform: Platform
    handle: str
    name: str | None = None
    brand: str = ""
    followers: int | None = None
    # paid_disclosed (platform partnership label), paid_self_disclosed (#ad / #brandpartner),
    # code (discount code only), mention (organic mention)
    trust: str = "mention"
    evidence: Evidence = "SEEN"
    discount_code: str | None = None
    sample_url: str | None = None
    sample_text: str | None = None
    plays: int | None = None
    contact_hint: str | None = None  # e.g. email in a public bio
    source: str = ""
