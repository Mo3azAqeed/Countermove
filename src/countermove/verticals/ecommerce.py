"""E-commerce / DTC vertical pack: what counts as an offer, how much an ad likely spends,
and the rules behind "What to test Monday". Nothing e-commerce-specific lives in the core."""
from __future__ import annotations

from datetime import date

from ..analyze import Profile, tier
from . import Vertical


def _clip(s, n=140):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


OFFER_PATTERNS = {
    "percent off": r"\b\d{1,2}\s?% off\b|\bsave \d{1,2}\s?%",
    "subscribe & save": r"subscri",
    "free shipping": r"free shipping",
    "bundle / variety pack": r"bundle|variety pack|build your own|build-your-own",
    "first-order discount": r"first order",
    "limited edition / new flavor": r"limited[- ]edition|new flavou?r|limited time",
    "free gift": r"free gift|free merch|free sample",
    "sugar-free claim": r"sugar[- ]free|zero sugar|0 sugar|no sugar",
    "science / clinical claim": r"clinically|science|scientifically|doctor|dietitian|\bmd\b",
}

# INFERRED daily spend bands per active Meta ad, by tier (USD). Deliberately wide; they are
# assumptions for a typical DTC brand and every report prints them next to the result.
DAILY_BAND = {"winner": (40, 250), "proven": (25, 150), "rising": (20, 120), "testing": (5, 40)}

def recommend(own: Profile | None, comps: list[Profile], today: date) -> list[str]:
    """Rules first, so every suggestion traces back to evidence. An LLM pass can rewrite the
    wording later, but not invent the evidence."""
    recs = []
    if not comps:
        return recs
    base = own or Profile(brand="you")
    # 1. Creator partnership ads
    lead = max(comps, key=lambda p: p.partnership_ads)
    if lead.partnership_ads >= 3 and lead.partnership_ads > base.partnership_ads * 2:
        names = sorted({c.name or c.handle for c in lead.creators if c.platform == "meta"})[:5]
        recs.append(
            f"**Run creator partnership ads.** {lead.brand} runs {lead.partnership_ads} Meta ads from "
            f"creators' own identities (SEEN: {', '.join(names)}); {base.brand} runs {base.partnership_ads}. "
            "Test 3 creators in the same niches (dietitian, doctor, lifestyle) as partnership ads.")
    # 2. Discount-code creator program
    coded = [(p, [c for c in p.creators if c.discount_code]) for p in comps]
    coded = [(p, cs) for p, cs in coded if cs]
    if coded:
        p, cs = max(coded, key=lambda x: len(x[1]))
        ex = ", ".join(f"@{c.handle} ({c.discount_code})" for c in cs[:4])
        recs.append(
            f"**Start a code-tracked creator program on TikTok.** {p.brand} gives creators personal codes "
            f"(SEEN: {ex}). Codes make creator ROI measurable; mirror it with 10 creators at 15-25% off.")
    # 3. Steal the evergreen angle
    for p in comps:
        win = [(s, a) for s, a in p.top if a.platform == "meta" and tier(a, today) == "winner"]
        if win:
            s, a = win[0]
            recs.append(
                f"**Test {p.brand}'s longest-running angle.** Their top survivor (score {s}, "
                f"{a.days_active(today)} days live, {a.format}) says: \"{_clip(a.body or a.headline, 110)}\". "
                "Long survival means it pays back. Write your own version of the angle, not a copy.")
            break
    # 4. Offer gaps
    mine = set(base.offers)
    for offer in ("subscribe & save", "first-order discount", "bundle / variety pack", "free shipping"):
        users = [p.brand for p in comps if p.offers.get(offer)]
        if users and offer not in mine:
            recs.append(f"**Test a {offer} offer.** {', '.join(users)} {'uses' if len(users) == 1 else 'use'} it in live ads; you don't (SEEN).")
            break
    # 5. Creative velocity
    fast = max(comps, key=lambda p: p.new14)
    if fast.new14 >= 10 and fast.new14 > base.new14 * 2:
        recs.append(
            f"**Raise testing cadence.** {fast.brand} launched {fast.new14} of its top {fast.meta_sampled} Meta "
            f"ads in the last 14 days; {base.brand} launched {base.new14}. Aim for 5-10 new creatives a week.")
    # 6. Format gap
    vid = {p.brand: p.formats.get("VIDEO", 0) / max(p.meta_sampled, 1) for p in comps}
    own_vid = base.formats.get("VIDEO", 0) / max(base.meta_sampled, 1)
    b, v = max(vid.items(), key=lambda x: x[1]) if vid else (None, 0)
    if b and v - own_vid >= 0.3:
        recs.append(f"**Add video.** {int(v*100)}% of {b}'s top Meta ads are video vs {int(own_vid*100)}% of yours.")
    return recs



PACK = Vertical(name="ecommerce", offer_patterns=OFFER_PATTERNS, daily_band=DAILY_BAND, recommend=recommend)
